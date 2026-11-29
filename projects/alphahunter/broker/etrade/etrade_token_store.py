"""Local secure token storage for E*TRADE OAuth tokens."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_redaction import redact

from .etrade_config import load_etrade_config
from .etrade_types import OAuthToken

AUTH_OUT = Path("projects/alphahunter/output/broker/etrade/auth")
PRODUCTION_TOKEN_PATH = AUTH_OUT / "production_tokens.secure.json"


def default_token_path(config: dict[str, Any] | None = None) -> Path:
    cfg = config or load_etrade_config()
    if str(cfg.get("environment") or "sandbox").lower() == "production":
        return Path(cfg.get("token_storage", {}).get("production_path", str(PRODUCTION_TOKEN_PATH)))
    return Path(cfg.get("token_storage", {}).get("path", "projects/alphahunter/output/broker/etrade/auth/etrade_tokens.secure.json"))


def save_token(token: OAuthToken, path: str | Path | None = None, *, config: dict[str, Any] | None = None) -> Path:
    token_path = Path(path) if path else default_token_path(config or {"environment": token.environment})
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(json.dumps(token.to_dict(), indent=2, sort_keys=True), encoding="utf-8")
    try:
        os.chmod(token_path, 0o600)
    except OSError:
        pass
    return token_path


def load_token(path: str | Path | None = None, *, config: dict[str, Any] | None = None, environment: str | None = None) -> OAuthToken | None:
    token_path = Path(path) if path else default_token_path(config or ({"environment": environment} if environment else None))
    if not token_path.exists():
        return None
    payload = json.loads(token_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not payload.get("token") or not payload.get("token_secret"):
        return None
    return OAuthToken(
        token=str(payload["token"]),
        token_secret=str(payload["token_secret"]),
        issued_at=str(payload.get("issued_at") or datetime.now(timezone.utc).isoformat()),
        environment=str(payload.get("environment") or "sandbox"),
        account_id_key=payload.get("account_id_key"),
        token_type=str(payload.get("token_type") or "access_token"),
    )


def token_status_report(path: str | Path | None = None, *, config: dict[str, Any] | None = None, environment: str | None = None) -> dict[str, Any]:
    token_path = Path(path) if path else default_token_path(config or ({"environment": environment} if environment else None))
    token = load_token(token_path)
    return {
        "token_path": str(token_path),
        "token_present": token is not None,
        "token": redact(token.to_dict()) if token else None,
    }
