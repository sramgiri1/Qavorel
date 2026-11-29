"""Runtime config for the global sentiment layer."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class SentimentConfig:
    enabled_for_research: bool = True
    enabled_for_sandbox_preview: bool = True
    enabled_for_sandbox_place: bool = True
    enabled_for_production_preview: bool = True
    enabled_for_earnings: bool = True
    enabled_for_portfolio: bool = True
    enabled_for_live_dry_run: bool = True
    sentiment_check_required_for_sandbox_ticket: bool = True
    sentiment_check_required_for_production_preview_ticket: bool = True
    sentiment_check_required_for_future_live_ticket: bool = True
    fresh_sentiment_data_required_for_research: bool = False
    fresh_sentiment_data_required_for_sandbox: bool = False
    fresh_sentiment_data_required_for_production_preview: bool = False
    fresh_sentiment_data_required_for_future_live: bool = True
    unknown_sentiment_blocks_research: bool = False
    unknown_sentiment_blocks_sandbox: bool = False
    unknown_sentiment_blocks_production_preview: bool = False
    unknown_sentiment_blocks_future_live: bool = True
    severe_risk_off_blocks_sandbox: bool = True
    severe_risk_off_blocks_production_preview: bool = True
    severe_risk_off_blocks_future_live: bool = True
    sector_severe_headwind_blocks_sandbox_conservative: bool = True
    sector_severe_headwind_blocks_production_preview_conservative: bool = True
    sector_severe_headwind_blocks_future_live: bool = True
    market_sentiment_enabled: bool = True
    sector_sentiment_enabled: bool = True
    sentiment_risk_mode: str = "normal"
    strict_sandbox_sentiment: bool = False
    allow_sandbox_in_risk_off: bool = False
    allow_sandbox_in_sector_headwind: bool = False
    allow_preview_in_risk_off: bool = False
    sentiment_provider: str = "auto"
    sentiment_max_provider_calls: int = 40
    provider_mode: str = "live"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def default_sentiment_runtime_config() -> dict[str, Any]:
    return {
        "sentiment": {
            "enabled_for_research": True,
            "enabled_for_sandbox_preview": True,
            "enabled_for_sandbox_place": True,
            "enabled_for_production_preview": True,
            "enabled_for_earnings": True,
            "enabled_for_portfolio": True,
            "enabled_for_live_dry_run": True,
            "sentiment_check_required_for_sandbox_ticket": True,
            "sentiment_check_required_for_production_preview_ticket": True,
            "sentiment_check_required_for_future_live_ticket": True,
            "fresh_sentiment_data_required_for_research": False,
            "fresh_sentiment_data_required_for_sandbox": False,
            "fresh_sentiment_data_required_for_production_preview": False,
            "fresh_sentiment_data_required_for_future_live": True,
            "unknown_sentiment_blocks_research": False,
            "unknown_sentiment_blocks_sandbox": False,
            "unknown_sentiment_blocks_production_preview": False,
            "unknown_sentiment_blocks_future_live": True,
            "severe_risk_off_blocks_sandbox": True,
            "severe_risk_off_blocks_production_preview": True,
            "severe_risk_off_blocks_future_live": True,
            "sector_severe_headwind_blocks_sandbox_conservative": True,
            "sector_severe_headwind_blocks_production_preview_conservative": True,
            "sector_severe_headwind_blocks_future_live": True,
        }
    }


def sentiment_config_from_runtime(config: dict[str, Any] | None) -> SentimentConfig:
    source = dict(config or {})
    nested = source.get("sentiment") if isinstance(source.get("sentiment"), dict) else {}
    data = {**default_sentiment_runtime_config()["sentiment"], **nested}
    if source.get("_market_sentiment") is False or source.get("disable_market_sentiment"):
        data["market_sentiment_enabled"] = False
    else:
        data["market_sentiment_enabled"] = bool(source.get("_market_sentiment", source.get("market_sentiment", True)))
    if source.get("_sector_sentiment") is False or source.get("disable_sector_sentiment"):
        data["sector_sentiment_enabled"] = False
    else:
        data["sector_sentiment_enabled"] = bool(source.get("_sector_sentiment", source.get("sector_sentiment", True)))
    risk_mode = source.get("_sentiment_risk_mode") or source.get("sentiment_risk_mode") or data.get("sentiment_risk_mode") or "normal"
    data["sentiment_risk_mode"] = str(risk_mode)
    data["strict_sandbox_sentiment"] = bool(
        source.get("_require_fresh_sentiment_for_sandbox")
        or source.get("require_fresh_sentiment_for_sandbox")
        or source.get("_require_market_sentiment_for_sandbox")
        or source.get("_require_sector_sentiment_for_sandbox")
    )
    data["allow_sandbox_in_risk_off"] = bool(source.get("_allow_sandbox_in_risk_off") or source.get("allow_sandbox_in_risk_off"))
    data["allow_sandbox_in_sector_headwind"] = bool(source.get("_allow_sandbox_in_sector_headwind") or source.get("allow_sandbox_in_sector_headwind"))
    data["allow_preview_in_risk_off"] = bool(source.get("_allow_preview_in_risk_off") or source.get("allow_preview_in_risk_off"))
    data["sentiment_provider"] = str(source.get("_sentiment_provider") or source.get("sentiment_provider") or "auto")
    data["sentiment_max_provider_calls"] = int(source.get("_sentiment_max_provider_calls") or source.get("sentiment_max_provider_calls") or 40)
    data["provider_mode"] = str(source.get("_provider_mode") or source.get("provider_mode") or "live")
    if data["strict_sandbox_sentiment"]:
        data["fresh_sentiment_data_required_for_sandbox"] = True
        data["unknown_sentiment_blocks_sandbox"] = True
    return SentimentConfig(**{key: data[key] for key in SentimentConfig.__dataclass_fields__ if key in data})
