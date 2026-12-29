"""Safe-by-default E*TRADE configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_migration import get_env
from projects.alphahunter.broker.broker_config import env_bool, load_json_config
from projects.alphahunter.broker.broker_redaction import redact

EXAMPLE_CONFIG_PATH = Path("projects/alphahunter/broker/etrade/etrade_config.example.json")
LOCAL_CONFIG_PATH = Path("projects/alphahunter/broker/etrade/etrade_config.json")
DEFAULT_CONFIG_PATH = LOCAL_CONFIG_PATH


class MissingBrokerConfigError(FileNotFoundError):
    """Raised when broker/trading runtime cannot find an explicit local config."""

DEFAULT_ETRADE_CONFIG: dict[str, Any] = {
    "schema_version": "1.0.0",
    "broker_name": "etrade",
    "enabled": False,
    "environment": "sandbox",
    "mode": "disabled",
    "native_client": True,
    "external_wrapper_dependency_allowed": False,
    "allow_read_only": False,
    "allow_sandbox_preview": False,
    "allow_sandbox_place": False,
    "allow_production_preview": False,
    "allow_live_place": False,
    "allow_market_orders": False,
    "allow_options": False,
    "allow_short_selling": False,
    "require_manual_confirmation": True,
    "kill_switch_enabled": True,
    "urls": {
        "sandbox_base_url": "https://apisb.etrade.com",
        "production_base_url": "https://api.etrade.com",
        "authorization_url": "https://us.etrade.com/e/t/etws/authorize",
    },
    "oauth": {
        "version": "1.0a",
        "signature_method": "HMAC-SHA1",
        "request_token_path": "/oauth/request_token",
        "access_token_path": "/oauth/access_token",
        "renew_token_path": "/oauth/renew_access_token",
        "revoke_token_path": "/oauth/revoke_access_token",
        "callback": "oob",
        "do_not_log_tokens": True,
        "do_not_log_secrets": True,
    },
    "token_storage": {
        "method": "local_secure_file",
        "path": "projects/alphahunter/output/broker/etrade/auth/etrade_tokens.secure.json",
        "redact_in_reports": True,
    },
    "order_defaults": {
        "security_type": "EQ",
        "order_action": "BUY",
        "price_type": "LIMIT",
        "market_session": "REGULAR",
        "order_term": "GOOD_FOR_DAY",
        "routing_destination": "AUTO",
    },
    "limits": {
        "max_single_order_notional": 500,
        "max_daily_order_notional": 1000,
        "max_new_positions_per_day": 1,
        "sandbox_max_new_positions_per_day": 5,
        "max_open_alphahunter_positions": 5,
        "max_open_qavorel_positions": 5,
        "max_symbol_position_notional": 1000,
        "max_sector_exposure_increase": 0.15,
        "max_daily_loss_notional": 200,
        "max_drawdown_pct": 0.10,
        "max_quote_age_seconds": 30,
        "risk_per_trade_pct": 0.01,
        "account_equity_fallback": 50000,
        "max_symbol_concentration_pct": 0.20,
        "max_sector_concentration_pct": 0.40,
    },
    "same_day_exit": {
        "allowed": False,
        "emergency_exit_allowed": True,
        "manual_confirmation_required": True,
        "allowed_emergency_reasons": [
            "duplicate_order",
            "wrong_symbol",
            "position_limit_breach",
            "severe_invalidation_breach",
            "data_error_after_entry",
            "manual_emergency_override",
        ],
    },
    "trade_quality_gate": {
        "allowed_universe": "sp500_top_picks",
        "require_complete_research_plan": True,
        "minimum_setup_quality_score": 80,
        "allowed_signals": ["STRONG_BUY", "BUY"],
        "allow_watch_only_if_exceptional": True,
        "watch_exceptional_min_setup_quality": 90,
        "require_atr_realistic": True,
        "allowed_volume_confirmation": ["Positive", "Strong"],
        "allowed_relative_strength": ["Outperforming", "Leader"],
        "allow_relative_strength_unavailable": False,
        "minimum_reward_risk_from_current": 1.5,
        "require_fresh_price": True,
        "block_event_risk_within_days": 3,
        "exclude_data_blocked": True,
        "exclude_avoid": True,
        "exclude_invalid_plan_geometry": True,
        "exclude_stale_critical_data": True,
    },
}


def resolve_etrade_config_path(path: str | Path | None = None) -> Path:
    if path:
        resolved = Path(path)
        if not resolved.exists():
            raise MissingBrokerConfigError(
                f"E*TRADE config not found at {resolved}. Copy {EXAMPLE_CONFIG_PATH} to {LOCAL_CONFIG_PATH} "
                "or set QAVOREL_ETRADE_CONFIG to an explicit local config path."
            )
        return resolved
    env_path = get_env("ALPHAHUNTER_ETRADE_CONFIG")
    if env_path:
        resolved = Path(env_path)
        if not resolved.exists():
            raise MissingBrokerConfigError(
                f"QAVOREL_ETRADE_CONFIG/ALPHAHUNTER_ETRADE_CONFIG points to missing file {resolved}. "
                f"Copy {EXAMPLE_CONFIG_PATH} to that path or update the environment variable."
            )
        return resolved
    if LOCAL_CONFIG_PATH.exists():
        return LOCAL_CONFIG_PATH
    raise MissingBrokerConfigError(
        f"E*TRADE runtime requires an explicit local config. Copy {EXAMPLE_CONFIG_PATH} to {LOCAL_CONFIG_PATH} "
        "or set QAVOREL_ETRADE_CONFIG. Example JSON files are templates only and are not loaded as runtime defaults."
    )


def load_etrade_config(path: str | Path | None = None) -> dict[str, Any]:
    config = load_json_config(resolve_etrade_config_path(path), DEFAULT_ETRADE_CONFIG)
    config["enabled"] = env_bool("ALPHAHUNTER_ETRADE_ENABLED", bool(config.get("enabled")))
    config["mode"] = get_env("ALPHAHUNTER_ETRADE_MODE", str(config.get("mode", "disabled")))
    config["environment"] = get_env("ALPHAHUNTER_ETRADE_ENV", str(config.get("environment", "sandbox")))
    config["allow_read_only"] = env_bool("ALPHAHUNTER_ETRADE_ENABLE_READ_ONLY", bool(config.get("allow_read_only")))
    config["allow_sandbox_preview"] = env_bool("ALPHAHUNTER_ETRADE_ENABLE_SANDBOX_PREVIEW", bool(config.get("allow_sandbox_preview")))
    config["allow_sandbox_place"] = env_bool("ALPHAHUNTER_ETRADE_ENABLE_SANDBOX_PLACE", bool(config.get("allow_sandbox_place")))
    config["allow_production_preview"] = env_bool("ALPHAHUNTER_ETRADE_ENABLE_PRODUCTION_PREVIEW", bool(config.get("allow_production_preview")))
    config["allow_live_place"] = env_bool("ALPHAHUNTER_ETRADE_ENABLE_LIVE_PLACE", bool(config.get("allow_live_place")))
    config["kill_switch_enabled"] = env_bool("ALPHAHUNTER_ETRADE_KILL_SWITCH", bool(config.get("kill_switch_enabled", True)))
    return config


def credentials_from_env(environment: str | None = None) -> dict[str, str | None]:
    env = str(environment or "").lower()
    consumer_key = get_env("ALPHAHUNTER_ETRADE_CONSUMER_KEY")
    consumer_secret = get_env("ALPHAHUNTER_ETRADE_CONSUMER_SECRET")
    account_id_key = get_env("ALPHAHUNTER_ETRADE_ACCOUNT_ID_KEY")
    if env == "production":
        consumer_key = (
            get_env("ALPHAHUNTER_ETRADE_PRODUCTION_CONSUMER_KEY")
            or consumer_key
        )
        consumer_secret = (
            get_env("ALPHAHUNTER_ETRADE_PRODUCTION_CONSUMER_SECRET")
            or consumer_secret
        )
        account_id_key = get_env("ALPHAHUNTER_ETRADE_PRODUCTION_ACCOUNT_ID_KEY")
    elif env == "sandbox":
        account_id_key = get_env("ALPHAHUNTER_ETRADE_SANDBOX_ACCOUNT_ID_KEY") or account_id_key
    return {
        "consumer_key": consumer_key,
        "consumer_secret": consumer_secret,
        "account_id_key": account_id_key,
    }


def base_url(config: dict[str, Any]) -> str:
    urls = config.get("urls", {})
    if config.get("environment") == "production":
        return str(urls.get("production_base_url", "https://api.etrade.com")).rstrip("/")
    return str(urls.get("sandbox_base_url", "https://apisb.etrade.com")).rstrip("/")


def safe_config_report(config: dict[str, Any]) -> dict[str, Any]:
    return redact(config)
