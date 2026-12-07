from __future__ import annotations

import re
from typing import Any

SECRET_KEYS = {
    "authorization",
    "x-api-key",
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "token",
    "secret",
    "password",
    "langfuse_secret_key",
}

AM_KEY_RE = re.compile(r"am_[A-Za-z0-9_\-]+")
NVIDIA_KEY_RE = re.compile(r"nvapi-[A-Za-z0-9_\-]+")
BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


def redact_text(value: str) -> str:
    value = BEARER_RE.sub(r"\1[REDACTED]", value)
    value = NVIDIA_KEY_RE.sub("[REDACTED_API_KEY]", value)
    return AM_KEY_RE.sub("[REDACTED_API_KEY]", value)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            if str(key).lower() in SECRET_KEYS:
                redacted[key] = "[REDACTED]"
            else:
                redacted[key] = redact(item)
        return redacted
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def preview_text(value: str | None, limit: int = 2000) -> str | None:
    if value is None:
        return None
    text = redact_text(value)
    if len(text) <= limit:
        return text
    return text[:limit] + "…[truncated]"
