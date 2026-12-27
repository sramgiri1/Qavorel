"""Security helpers for localhost dashboard actions."""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
from datetime import datetime, timezone
from typing import Any

from .dashboard_action_types import ALLOWED_ACTIONS, LOCKED_ACTIONS
from .dashboard_config import DASHBOARD_ACTION_SESSION_JSON


TOKEN_BYTES = 32
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
SECRET_KEY_RE = re.compile(r"(token|secret|password|accountidkey|oauth|verifier)", re.IGNORECASE)
SECRET_VALUE_RE = re.compile(r"(oauth[_-]?token|consumer[_-]?secret|accountIdKey|-----BEGIN [A-Z ]+PRIVATE KEY-----)", re.IGNORECASE)


def generate_session_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def read_persisted_action_token() -> str:
    try:
        payload = json.loads(DASHBOARD_ACTION_SESSION_JSON.read_text(encoding="utf-8"))
        token = str(payload.get("dashboard_action_token") or "")
        return token if token else ""
    except Exception:
        return ""


def write_persisted_action_token(token: str) -> str:
    token = str(token or "")
    if not token:
        return ""
    DASHBOARD_ACTION_SESSION_JSON.parent.mkdir(parents=True, exist_ok=True)
    DASHBOARD_ACTION_SESSION_JSON.write_text(
        json.dumps(
            {
                "dashboard_action_token": token,
                "updated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        os.chmod(DASHBOARD_ACTION_SESSION_JSON, 0o600)
    except OSError:
        pass
    return token


def get_or_create_persisted_action_token() -> str:
    token = read_persisted_action_token()
    if token:
        return token
    return write_persisted_action_token(generate_session_token())


def validate_action_token(provided: str | None, expected: str | None) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(str(provided), str(expected))


def sanitize_ticker(value: Any) -> str:
    ticker = str(value or "").strip().upper().replace("/", ".")
    if not TICKER_RE.match(ticker):
        raise ValueError("Ticker must be 1-10 uppercase letters/numbers/dot/hyphen.")
    return ticker


def sanitize_ticker_list(value: Any, *, max_count: int = 25) -> list[str]:
    if isinstance(value, str):
        raw = [part for part in re.split(r"[\s,]+", value) if part]
    elif isinstance(value, list):
        raw = value
    else:
        raw = []
    tickers = []
    seen = set()
    for item in raw[:max_count]:
        ticker = sanitize_ticker(item)
        if ticker not in seen:
            tickers.append(ticker)
            seen.add(ticker)
    if not tickers:
        raise ValueError("At least one ticker is required.")
    return tickers


def bounded_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    if value is None or value == "":
        return default
    try:
        number = int(value)
    except Exception as exc:
        raise ValueError(f"Expected integer between {minimum} and {maximum}.") from exc
    if number < minimum or number > maximum:
        raise ValueError(f"Expected integer between {minimum} and {maximum}.")
    return number


def bounded_float(value: Any, *, default: float | None, minimum: float, maximum: float) -> float | None:
    if value is None or value == "":
        return default
    try:
        number = float(value)
    except Exception as exc:
        raise ValueError(f"Expected number between {minimum} and {maximum}.") from exc
    if number < minimum or number > maximum:
        raise ValueError(f"Expected number between {minimum} and {maximum}.")
    return number


def validate_action_type(action_type: str) -> tuple[bool, str]:
    if action_type not in ALLOWED_ACTIONS:
        return False, f"Unknown dashboard action: {action_type}"
    if action_type in LOCKED_ACTIONS:
        return False, f"{action_type} is locked or forbidden in this build."
    return True, "ok"


def redact_value(key: str, value: Any) -> Any:
    if SECRET_KEY_RE.search(str(key)):
        return "[REDACTED]"
    if isinstance(value, str) and SECRET_VALUE_RE.search(value):
        return "[REDACTED]"
    if isinstance(value, dict):
        return redact_payload(value)
    if isinstance(value, list):
        return [redact_value(key, item) for item in value]
    return value


def redact_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    for key, value in (payload or {}).items():
        if key == "token":
            safe[key] = "[REDACTED]"
        else:
            safe[key] = redact_value(key, value)
    return safe


def redact_args(args: list[str]) -> list[str]:
    redacted: list[str] = []
    redact_next = False
    for item in args:
        if redact_next:
            redacted.append("[REDACTED]")
            redact_next = False
            continue
        lower = item.lower()
        if any(token in lower for token in ["token", "secret", "account-id", "accountidkey", "verifier", "password"]):
            redacted.append(item)
            redact_next = True
        elif SECRET_VALUE_RE.search(item):
            redacted.append("[REDACTED]")
        else:
            redacted.append(item)
    return redacted
