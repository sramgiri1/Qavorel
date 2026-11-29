"""Redaction helpers for broker reports and audit logs."""

from __future__ import annotations

import re
from typing import Any

SECRET_KEY_PARTS = {
    "secret",
    "token",
    "password",
    "consumer_key",
    "consumer_secret",
    "oauth",
    "apikey",
    "api_key",
    "account",
    "accountid",
    "account_id",
    "account_id_key",
}

ACCOUNT_URL_RE = re.compile(r"(/accounts/)([^/?#\s]+)", re.IGNORECASE)
QUERY_SECRET_RE = re.compile(
    r"([?&](?:oauth_token|oauth_signature|access_token|accountIdKey|accountIDKey|account_id_key)=)([^&#\s]+)",
    re.IGNORECASE,
)


def redact_value(value: Any, *, keep: int = 4) -> Any:
    if value is None:
        return None
    text = str(value)
    if not text:
        return text
    if len(text) <= keep:
        return "***"
    return f"***{text[-keep:]}"


def redact_string(value: str) -> str:
    text = str(value)
    text = ACCOUNT_URL_RE.sub(r"\1***", text)
    text = QUERY_SECRET_RE.sub(r"\1***", text)
    return text


def should_redact_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in SECRET_KEY_PARTS)


def redact_account_id(account_id: Any) -> str:
    return str(redact_value(account_id))


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        redacted: dict[str, Any] = {}
        for key, value in obj.items():
            redacted[key] = redact_value(value) if should_redact_key(str(key)) else redact(value)
        return redacted
    if isinstance(obj, list):
        return [redact(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(redact(item) for item in obj)
    if isinstance(obj, str):
        return redact_string(obj)
    return obj
