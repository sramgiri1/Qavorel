"""Integration helpers for using the polished digest in automation runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .digest_builder import DigestBuilder
from .digest_config import is_digest_enabled
from .digest_types import DigestBuildResult


def resolve_digest_config_path(automation_config: dict[str, Any], override: str | Path | None = None) -> str | Path | None:
    if override:
        return override
    return automation_config.get("email_digest", {}).get("config_file")


def build_email_digest(
    automation_config: dict[str, Any],
    *,
    digest_config_path: str | Path | None = None,
    preview: bool = False,
    test_subject: bool = False,
    scanner_failed: bool = False,
    directional_signals_enabled: bool = False,
    include_directional_signals: bool = False,
    core_watchlist_enabled: bool = False,
    sp500_top5_enabled: bool = False,
    sp500_nightly_enabled: bool = False,
    sp500_top_n: int = 5,
    sp500_top_movers: int = 5,
    sp500_top_picks: int = 5,
    emerging_leaders_enabled: bool = False,
    emerging_top_n: int = 5,
    sp500_ready_count: int | None = None,
    emerging_ready_count: int | None = None,
    require_ready_counts: bool = False,
    allow_partial_ready_email: bool = False,
    email_verbosity: str = "compact",
    include_not_ready_full_cards: bool = False,
    interactive_report: bool = True,
) -> DigestBuildResult | None:
    path = resolve_digest_config_path(automation_config, digest_config_path)
    builder = DigestBuilder(path)
    builder.config["_directional_signals_enabled"] = bool(directional_signals_enabled)
    builder.config["_include_directional_signals_in_email"] = bool(directional_signals_enabled and include_directional_signals)
    builder.config["_core_watchlist_enabled"] = bool(core_watchlist_enabled)
    builder.config["_sp500_top5_enabled"] = bool(sp500_top5_enabled)
    builder.config["_sp500_nightly_enabled"] = bool(sp500_nightly_enabled)
    builder.config["_sp500_top_n"] = int(sp500_top_n or 5)
    builder.config["_sp500_top_movers"] = int(sp500_top_movers or 5)
    builder.config["_sp500_top_picks"] = int(sp500_top_picks or sp500_top_n or 5)
    builder.config["_emerging_leaders_enabled"] = bool(emerging_leaders_enabled)
    builder.config["_emerging_top_n"] = int(emerging_top_n or 5)
    builder.config["_sp500_ready_count"] = int(sp500_ready_count or sp500_top_picks or sp500_top_n or 5)
    builder.config["_emerging_ready_count"] = int(emerging_ready_count or emerging_top_n or 5)
    builder.config["_allow_partial_ready_email"] = bool(allow_partial_ready_email)
    builder.config["_progress"] = bool(automation_config.get("_progress", False))
    builder.config["disable_digest_price_refresh"] = bool(automation_config.get("disable_digest_price_refresh", False))
    builder.config["_provider_mode"] = automation_config.get("_provider_mode")
    builder.config["_selection_mode"] = automation_config.get("_selection_mode") or automation_config.get("selection_mode")
    builder.config["_require_live_selection_sources"] = bool(automation_config.get("_require_live_selection_sources", False))
    builder.config["_market_sentiment"] = bool(automation_config.get("_market_sentiment", True))
    builder.config["_sector_sentiment"] = bool(automation_config.get("_sector_sentiment", True))
    builder.config["_sentiment_risk_mode"] = automation_config.get("_sentiment_risk_mode") or "normal"
    if isinstance(automation_config.get("sentiment"), dict):
        builder.config["sentiment"] = dict(automation_config["sentiment"])
    builder.config["_allow_repeat_picks"] = bool(automation_config.get("_allow_repeat_picks", False))
    builder.config["_no_repeat_picks"] = bool(automation_config.get("_no_repeat_picks", False))
    if automation_config.get("_repeat_cooldown_days") is not None:
        builder.config["_repeat_cooldown_days"] = automation_config.get("_repeat_cooldown_days")
    if automation_config.get("_repeat_penalty") is not None:
        builder.config["_repeat_penalty"] = automation_config.get("_repeat_penalty")
    if isinstance(automation_config.get("selection_rotation"), dict):
        builder.config["selection_rotation"] = dict(automation_config["selection_rotation"])
    if isinstance(automation_config.get("selection_quality"), dict):
        builder.config["selection_quality"] = dict(automation_config["selection_quality"])
    builder.config["_continue_until_filled"] = bool(automation_config.get("_continue_until_filled", False))
    builder.config["_disable_fill_requested_counts"] = bool(automation_config.get("_disable_fill_requested_counts", False))
    builder.config["_fill_hard_timeout_minutes"] = int(automation_config.get("_fill_hard_timeout_minutes") or 60)
    builder.config["_fill_max_total_candidates"] = int(automation_config.get("_fill_max_total_candidates") or 1500)
    builder.config["_fill_max_provider_calls"] = int(automation_config.get("_fill_max_provider_calls") or 200)
    builder.config["_fill_mode"] = str(automation_config.get("_fill_mode") or "research")
    builder.config["_require_news_for_analysis"] = bool(automation_config.get("_require_news_for_analysis", False))
    builder.config["_require_news_for_sandbox"] = bool(automation_config.get("_require_news_for_sandbox", False))
    builder.config["_news_catalyst_check_enabled"] = bool(automation_config.get("_news_catalyst_check_enabled", False))
    builder.config["_news_provider"] = automation_config.get("_news_provider")
    builder.config["_news_lookback_hours"] = automation_config.get("_news_lookback_hours")
    builder.config["_max_runtime_minutes"] = automation_config.get("_max_runtime_minutes")
    builder.config["requested_count_fill"] = {
        "enabled": bool(require_ready_counts),
        "required_for_email_send": bool(require_ready_counts),
        "allow_partial_email": bool(allow_partial_ready_email),
        "continue_until_filled": bool(automation_config.get("_continue_until_filled", False)),
        "fill_hard_timeout_minutes": int(automation_config.get("_fill_hard_timeout_minutes") or 60),
        "fill_max_total_candidates": int(automation_config.get("_fill_max_total_candidates") or 1500),
        "fill_max_provider_calls": int(automation_config.get("_fill_max_provider_calls") or 200),
        "fill_mode": str(automation_config.get("_fill_mode") or "research"),
        "selection_mode": automation_config.get("_selection_mode") or automation_config.get("selection_mode"),
        "require_news_for_analysis": bool(automation_config.get("_require_news_for_analysis", False)),
        "require_news_for_sandbox": bool(automation_config.get("_require_news_for_sandbox", False)),
        "mover_count": int(sp500_top_movers or 5),
        "sp500_setup_count": int(sp500_ready_count or sp500_top_picks or sp500_top_n or 5),
        "emerging_count": int(emerging_ready_count or emerging_top_n or 5),
        "research_email": {
            "require_analysis_eligible": True,
            "require_sandbox_eligible": False,
            "require_news_for_analysis": bool(automation_config.get("_require_news_for_analysis", False)),
            "requested_sp500_movers": int(sp500_top_movers or 5),
            "requested_sp500_setups": int(sp500_ready_count or sp500_top_picks or sp500_top_n or 5),
            "requested_emerging_leaders": int(emerging_ready_count or emerging_top_n or 5),
        },
        "sandbox_orders": {
            "require_sandbox_eligible": True,
            "require_news_for_sandbox": bool(automation_config.get("_require_news_for_sandbox", False)),
            "allow_news_unavailable": bool(automation_config.get("allow_sandbox_with_news_unavailable", False)),
        },
    }
    if require_ready_counts:
        builder.config["actionable_email"] = {
            "enabled": True,
            "strict_requested_count": True,
            "block_email_if_count_not_met": True,
            "hide_not_actionable_candidates": True,
            "hide_rejection_counts": True,
            "hide_gate_diagnostics_in_email": True,
            "write_gate_diagnostics_locally": True,
            "sections": {
                "sp500_movers": {
                    "enabled": bool(sp500_nightly_enabled),
                    "requested_count": int(sp500_top_movers or 5),
                    "required": bool(sp500_nightly_enabled),
                },
                "sp500_setups": {
                    "enabled": True,
                    "requested_count": int(sp500_ready_count or sp500_top_picks or sp500_top_n or 5),
                    "required": True,
                },
                "emerging_leaders": {
                    "enabled": bool(emerging_leaders_enabled),
                    "requested_count": int(emerging_ready_count or emerging_top_n or 5),
                    "required": bool(emerging_leaders_enabled),
                },
            },
        }
        builder.config["investment_ready_email"] = {
            "enabled": True,
            "strict_requested_count": True,
            "block_email_if_count_not_met": True,
            "hide_not_ready_candidates": True,
            "hide_rejection_counts": True,
            "hide_gate_diagnostics_in_email": True,
            "write_gate_diagnostics_locally": True,
            "send_health_alert_if_blocked": False,
            "sections": {
                "sp500_movers": {
                    "enabled": bool(sp500_nightly_enabled),
                    "requested_count": int(sp500_top_movers or 5),
                    "required": bool(sp500_nightly_enabled),
                },
                "sp500_setups": {
                    "enabled": bool(sp500_top5_enabled),
                    "requested_count": int(sp500_ready_count or sp500_top_picks or sp500_top_n or 5),
                    "required": bool(sp500_top5_enabled),
                },
                "emerging_leaders": {
                    "enabled": bool(emerging_leaders_enabled),
                    "requested_count": int(emerging_ready_count or emerging_top_n or 5),
                    "required": bool(emerging_leaders_enabled),
                },
                "market_setups": {"enabled": False, "requested_count": 5, "required": False},
            },
        }
    builder.config["_email_verbosity"] = email_verbosity or "compact"
    builder.config["_include_not_ready_full_cards"] = bool(include_not_ready_full_cards)
    builder.config.setdefault("email_research_cards", {})["mode"] = email_verbosity or "compact"
    builder.config.setdefault("sections", {})["directional_signals"] = bool(directional_signals_enabled and include_directional_signals)
    if not is_digest_enabled(automation_config, builder.config):
        return None
    return builder.build(preview=preview, test_subject=test_subject, scanner_failed=scanner_failed, interactive_report=interactive_report)


def digest_log_fields(result: DigestBuildResult | None, *, enabled: bool, html_sent: bool = False, plain_text_fallback: bool = False) -> dict[str, Any]:
    if result is None:
        build_status = "not_run" if enabled else "disabled"
    else:
        build_status = "success" if result.success else "failed"
    fill_summary = _fill_log_summary(result)
    return {
        "digest_enabled": enabled,
        "digest_html_path": result.html_path if result else None,
        "digest_text_path": result.text_path if result else None,
        "digest_interactive_report_path": result.interactive_report_path if result else None,
        "digest_preview_path": result.preview_path if result else None,
        "digest_build_status": build_status,
        "digest_safety_status": result.safety_status if result else None,
        "email_html_sent": bool(html_sent),
        "plain_text_fallback_included": bool(plain_text_fallback),
        "provider_calls_allowed": False,
        "provider_calls_made": 0,
        "fmp_calls_avoided_due_to_local_mode": True,
        "cache_only_mode": True,
        **fill_summary,
    }


def _fill_log_summary(result: DigestBuildResult | None) -> dict[str, Any]:
    if not result or not result.json_path:
        return {
            "requested_count_fill_status": None,
            "requested_count_fill_requested_counts": {},
            "requested_count_fill_filled_counts": {},
            "requested_count_fill_selected_tickers": {},
            "requested_count_fill_candidates_scanned": {},
        }
    try:
        payload = json.loads(Path(result.json_path).read_text(encoding="utf-8"))
    except Exception:
        return {
            "requested_count_fill_status": None,
            "requested_count_fill_requested_counts": {},
            "requested_count_fill_filled_counts": {},
            "requested_count_fill_selected_tickers": {},
            "requested_count_fill_candidates_scanned": {},
        }
    fill = payload.get("requested_count_fill") if isinstance(payload.get("requested_count_fill"), dict) else {}
    sections = fill.get("sections") if isinstance(fill.get("sections"), dict) else {}
    return {
        "requested_count_fill_status": fill.get("status"),
        "requested_count_fill_requested_counts": {key: data.get("requested_count") for key, data in sections.items() if isinstance(data, dict)},
        "requested_count_fill_filled_counts": {key: data.get("filled_count") for key, data in sections.items() if isinstance(data, dict)},
        "requested_count_fill_selected_tickers": {key: data.get("selected_tickers", []) for key, data in sections.items() if isinstance(data, dict)},
        "requested_count_fill_candidates_scanned": {key: data.get("candidates_scanned") for key, data in sections.items() if isinstance(data, dict)},
        "requested_count_fill_output_paths": fill.get("output_paths") if isinstance(fill.get("output_paths"), dict) else {},
        "requested_count_fill_heartbeat_path": fill.get("heartbeat_path"),
    }
