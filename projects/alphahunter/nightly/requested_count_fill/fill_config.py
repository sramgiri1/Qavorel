"""Configuration helpers for requested-count fill."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.nightly.selection.selection_mode import normalize_selection_mode


def resolve_fill_config(config: dict[str, Any]) -> dict[str, Any]:
    raw = config.get("requested_count_fill") if isinstance(config.get("requested_count_fill"), dict) else {}
    sp500_nightly = bool(config.get("_sp500_nightly_enabled"))
    enabled = bool(raw.get("enabled", sp500_nightly and not config.get("_disable_fill_requested_counts")))
    provider_mode = str(config.get("_provider_mode") or config.get("provider_mode") or "")
    selection_mode = normalize_selection_mode(config.get("_selection_mode") or raw.get("selection_mode"), provider_mode=provider_mode)
    rotation = config.get("selection_rotation") if isinstance(config.get("selection_rotation"), dict) else {}
    selection_quality = config.get("selection_quality") if isinstance(config.get("selection_quality"), dict) else {}
    return {
        "enabled": enabled,
        "selection_mode": selection_mode,
        "require_live_selection_sources": bool(config.get("_require_live_selection_sources") or selection_quality.get("require_live_selection_sources", False)),
        "selection_rotation": {
            "enabled": bool(rotation.get("enabled", True)),
            "repeat_cooldown_days": int(config.get("_repeat_cooldown_days") or rotation.get("repeat_cooldown_days") or 2),
            "repeat_penalty": float(config.get("_repeat_penalty") or rotation.get("repeat_penalty") or 15),
            "repeat_hard_suppress_without_fresh_reason": bool(rotation.get("repeat_hard_suppress_without_fresh_reason", False)),
            "allow_repeat_with_fresh_catalyst": bool(rotation.get("allow_repeat_with_fresh_catalyst", True)),
            "allow_repeat_with_live_mover_status": bool(rotation.get("allow_repeat_with_live_mover_status", True)),
            "allow_repeat_if_entry_status_changed": bool(rotation.get("allow_repeat_if_entry_status_changed", True)),
            "allow_repeat_if_plan_repaired_today": bool(rotation.get("allow_repeat_if_plan_repaired_today", True)),
            "allow_repeat_if_still_in_active_entry_zone": bool(rotation.get("allow_repeat_if_still_in_active_entry_zone", True)),
            "allow_repeat_if_user_allows_repeats": not bool(config.get("_no_repeat_picks")) and bool(rotation.get("allow_repeat_if_user_allows_repeats", True)),
        },
        "selection_quality": {
            "warn_on_live_mode_local_only": bool(selection_quality.get("warn_on_live_mode_local_only", True)),
            "fail_on_live_mode_local_only_when_strict": bool(selection_quality.get("fail_on_live_mode_local_only_when_strict", True)),
            "require_fresh_quote_for_live_first": bool(selection_quality.get("require_fresh_quote_for_live_first", True)),
            "current_email_section_last_in_live_first": bool(selection_quality.get("current_email_section_last_in_live_first", True)),
        },
        "required_for_email_send": bool(raw.get("required_for_email_send", enabled)),
        "allow_partial_email": bool(raw.get("allow_partial_email", config.get("_allow_partial_ready_email", False))),
        "continue_until_filled": bool(raw.get("continue_until_filled", config.get("_continue_until_filled", False))),
        "runtime_minutes_is_warning_when_continue_until_filled": bool(raw.get("runtime_minutes_is_warning_when_continue_until_filled", True)),
        "fill_hard_timeout_minutes": int(config.get("_fill_hard_timeout_minutes") or raw.get("fill_hard_timeout_minutes") or 60),
        "fill_max_total_candidates": int(config.get("_fill_max_total_candidates") or raw.get("fill_max_total_candidates") or 1500),
        "fill_max_provider_calls": int(config.get("_fill_max_provider_calls") or raw.get("fill_max_provider_calls") or 200),
        "fill_mode": str(config.get("_fill_mode") or raw.get("fill_mode") or "research"),
        "require_news_for_analysis": bool(config.get("_require_news_for_analysis") or raw.get("require_news_for_analysis", False)),
        "require_news_for_sandbox": bool(config.get("_require_news_for_sandbox") or raw.get("require_news_for_sandbox", False)),
        "batch_size": int(raw.get("batch_size") or 25),
        "initial_pool_size": int(raw.get("initial_pool_size") or 50),
        "max_sp500_pool_size": int(raw.get("max_sp500_pool_size") or 500),
        "max_emerging_pool_size": int(raw.get("max_emerging_pool_size") or 500),
        "max_market_pool_size": int(raw.get("max_market_pool_size") or 1000),
        "heartbeat_seconds": int(raw.get("heartbeat_seconds") or 30),
        "requested_counts": {
            "sp500_movers": int(config.get("_sp500_mover_count") or config.get("_sp500_top_movers") or raw.get("mover_count") or 5),
            "sp500_setups": int(config.get("_sp500_setup_count") or config.get("_sp500_ready_count") or config.get("_sp500_top_picks") or raw.get("sp500_setup_count") or 5),
            "emerging_leaders": int(config.get("_emerging_count") or config.get("_emerging_ready_count") or config.get("_emerging_top_n") or raw.get("emerging_count") or 5),
        },
    }
