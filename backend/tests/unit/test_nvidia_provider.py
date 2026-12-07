import pytest

from app.config import get_settings
from app.redaction import redact_text
from app.runtime.providers import (
    ModelProviderError,
    NvidiaNimProvider,
    build_provider,
    classify_nvidia_error,
    probe_nvidia,
)


class FakeUsage:
    prompt_tokens = 4
    completion_tokens = 1
    total_tokens = 5


class FakeMessage:
    def __init__(self, content="pong", tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls


class FakeChoice:
    def __init__(self, content="pong"):
        self.message = FakeMessage(content=content)


class FakeResponse:
    def __init__(self, content="pong"):
        self.choices = [FakeChoice(content=content)]
        self.usage = FakeUsage()

    def model_dump(self):
        return {"id": "nim-test", "choices": [{"message": {"content": self.choices[0].message.content}}]}


class FakeCompletions:
    def __init__(self, response=None, error=None):
        self.response = response or FakeResponse()
        self.error = error
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeChat:
    def __init__(self, completions):
        self.completions = completions


class FakeOpenAI:
    instances = []

    def __init__(self, api_key, base_url):
        self.api_key = api_key
        self.base_url = base_url
        self.chat = FakeChat(FakeCompletions())
        FakeOpenAI.instances.append(self)


class StatusError(Exception):
    def __init__(self, message, status_code):
        super().__init__(message)
        self.status_code = status_code


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    FakeOpenAI.instances = []


def test_nvidia_provider_requires_key_and_model(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setenv("NVIDIA_MODEL", "")
    get_settings.cache_clear()
    with pytest.raises(ModelProviderError, match="NVIDIA_MODEL is not set"):
        build_provider("nvidia", "")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/test-model")
    get_settings.cache_clear()
    with pytest.raises(ModelProviderError, match="NVIDIA_API_KEY is not set"):
        build_provider("nvidia", "nvidia/test-model")


def test_build_provider_selects_nvidia(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-value")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/test-model")
    monkeypatch.setenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test-key")
    get_settings.cache_clear()
    monkeypatch.setattr("app.runtime.providers.AsyncOpenAI", FakeOpenAI)
    provider = build_provider("nvidia", "nvidia/test-model")
    assert isinstance(provider, NvidiaNimProvider)
    assert provider.name == "nvidia"
    assert provider.model == "nvidia/test-model"
    assert provider.base_url == "https://integrate.api.nvidia.com/v1"
    assert FakeOpenAI.instances[0].api_key == "nvapi-test-key-value"
    openai_provider = build_provider("openai", "gpt-4.1-mini")
    assert openai_provider.name == "openai"


@pytest.mark.asyncio
async def test_nvidia_complete_uses_mocked_chat_response(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-value")
    get_settings.cache_clear()
    monkeypatch.setattr("app.runtime.providers.AsyncOpenAI", FakeOpenAI)
    provider = NvidiaNimProvider(model="nvidia/test-model")
    result = await provider.complete(
        [{"role": "user", "content": "ping"}],
        [],
        temperature=0,
        max_tokens=8,
    )
    assert result.content == "pong"
    assert result.token_usage["total_tokens"] == 5
    assert result.cost_usd is None
    assert FakeOpenAI.instances[0].chat.completions.calls[0]["model"] == "nvidia/test-model"


@pytest.mark.asyncio
async def test_nvidia_complete_classifies_auth_rate_limit_and_provider_failures(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-value")
    get_settings.cache_clear()
    monkeypatch.setattr("app.runtime.providers.AsyncOpenAI", FakeOpenAI)

    provider = NvidiaNimProvider(model="nvidia/test-model")
    provider.client.chat.completions.error = StatusError("invalid nvapi-secret", 401)
    with pytest.raises(ModelProviderError, match="invalid credentials"):
        await provider.complete([{"role": "user", "content": "ping"}], [], temperature=0, max_tokens=8)

    provider.client.chat.completions.error = StatusError("too many requests", 429)
    with pytest.raises(ModelProviderError, match="rate limited"):
        await provider.complete([{"role": "user", "content": "ping"}], [], temperature=0, max_tokens=8)

    provider.client.chat.completions.error = StatusError("upstream exploded", 500)
    with pytest.raises(ModelProviderError, match="provider failure"):
        await provider.complete([{"role": "user", "content": "ping"}], [], temperature=0, max_tokens=8)


def test_classify_nvidia_error_redacts_keys():
    error = classify_nvidia_error(RuntimeError("boom nvapi-should-not-leak"))
    assert "nvapi-should-not-leak" not in str(error)
    assert "NVIDIA NIM completion failed" in str(error)


@pytest.mark.asyncio
async def test_nvidia_probe_missing_config_does_not_call_api(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setenv("NVIDIA_MODEL", "")
    get_settings.cache_clear()
    missing_key = await probe_nvidia()
    assert missing_key == {"ok": False, "configured": False, "reason": "NVIDIA_API_KEY is not set"}

    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-value")
    get_settings.cache_clear()
    missing_model = await probe_nvidia()
    assert missing_model["ok"] is False
    assert missing_model["reason"] == "NVIDIA_MODEL is not set"


@pytest.mark.asyncio
async def test_nvidia_probe_uses_mocked_model_response(client, monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key-value")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/test-model")
    get_settings.cache_clear()
    monkeypatch.setattr("app.runtime.providers.AsyncOpenAI", FakeOpenAI)

    payload = await probe_nvidia()
    assert payload["ok"] is True
    assert payload["content"] == "pong"
    assert payload["model"] == "nvidia/test-model"
    assert "nvapi-test-key-value" not in str(payload)

    health = client.get("/health").json()
    assert health["nvidia_api_key_configured"] is True
    assert health["nvidia_model_configured"] is True
    assert "nvapi-test-key-value" not in str(health)

    headers = {}
    token = get_settings().lab_api_token
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = client.post("/api/integrations/nvidia/probe", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["content"] == "pong"
    assert "NVIDIA_API_KEY" not in str(body)
    assert "nvapi-test-key-value" not in str(body)


def test_nvidia_keys_are_redacted():
    assert "nvapi-secret-value" not in redact_text("key nvapi-secret-value")


def test_existing_providers_are_preserved(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(ModelProviderError, match="OPENAI_API_KEY"):
        build_provider("openai", "gpt-4.1-mini")
    with pytest.raises(ModelProviderError, match="ANTHROPIC_API_KEY"):
        build_provider("anthropic", "claude-sonnet-4-5")
