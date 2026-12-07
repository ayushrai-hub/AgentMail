from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AgentMail Agent Reliability Lab"
    environment: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8010

    database_url: str = "postgresql+psycopg://localhost:5432/agentmail_lab"

    agentmail_api_key: str = ""
    agentmail_mcp_url: str = "https://mcp.agentmail.to/mcp"
    agentmail_api_url: str = "https://api.agentmail.to"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model_primary: str = "gpt-4.1-mini"
    openai_model_alt: str = "gpt-4.1"

    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_model: str = "claude-sonnet-4-5"

    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = ""

    judge_provider: str = "openai"
    judge_model: str = "gpt-4.1-mini"
    enable_llm_judge: bool = False

    lab_dry_run: bool = False
    lab_allow_external_send: bool = False
    lab_api_token: str = ""
    lab_max_agent_steps: int = 12
    lab_agent_timeout_seconds: int = 120
    lab_inbound_wait_seconds: int = 45

    otel_service_name: str = "agentmail-reliability-lab"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""

    frontend_origin: str = "http://localhost:3000"
    evaluation_version: str = "1.0.0"
    prompt_version: str = "1.0.0"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def parse_cors_origins(raw: str) -> list[str]:
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    if "http://localhost:3000" not in origins:
        origins.append("http://localhost:3000")
    return origins
