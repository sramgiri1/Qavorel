"""Run existing Qavorel setup machinery for earnings-calendar candidates."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import brand_metadata
from projects.alphahunter.nightly.earnings_setup_refresh.earnings_setup_builder import finalize_earnings_setup_row
from projects.alphahunter.nightly.earnings_setup_refresh.earnings_setup_integration import finalize_earnings_setup_outputs, prepare_earnings_setup_inputs
from projects.alphahunter.nightly.config import resolve_path
from projects.alphahunter.nightly.research_plans.research_plan_builder import _build_card

from .earnings_setup_config import DEFAULT_OUTPUT_DIR, load_earnings_setup_config
from .earnings_setup_quality import build_earnings_setup_quality
from .earnings_setup_renderer import render_earnings_setup_html

REQUIRED_FULL_FIELDS = [
    "current_price",
    "ideal_entry_low",
    "ideal_entry_high",
    "target_1",
    "target_2",
    "invalidation_level",
    "reward_risk_target_2",
    "time_horizon",
    "atr_check_label",
    "volume_confirmation_label",
    "relative_strength_label",
]


def run_earnings_setup_pipeline(
    candidates: list[dict[str, Any]],
    *,
    config_path: str | Path | None = None,
    no_hold_through_event: bool = True,
    risk_mode: str = "conservative",
    allow_sandbox_paper: bool = False,
    provider_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Attach full setup-engine results to earnings candidates when possible."""

    generated_at = _now()
    config = load_earnings_setup_config(config_path)
    config.setdefault("price_levels", {})["require_fresh_price"] = False
    prepared_candidates, ohlcv_payload, technical_payload = prepare_earnings_setup_inputs(
        candidates,
        plan_config=config,
        provider_config=provider_config,
    )
    technical_by_ticker = _technical_by_ticker(_load_json(resolve_path(config.get("input_files", {}).get("technical_signals_json", ""))))
    freshness_by_ticker = _freshness_by_ticker(_load_json(resolve_path(config.get("input_files", {}).get("freshness_json", ""))))
    enriched: list[dict[str, Any]] = []
    setup_results: list[dict[str, Any]] = []
    for candidate in prepared_candidates:
        row = dict(candidate)
        if row.get("eligible_for_setup_engine") is False:
            row = _mark_unavailable(row, "blocked_before_setup_engine")
            enriched.append(row)
            setup_results.append(_result(row).copy())
            continue
        if row.get("setup_refresh_blocked"):
            row = _mark_unavailable(row, str(row.get("setup_unavailable_reason") or "setup refresh blocked"))
            enriched.append(row)
            setup_results.append(_result(row).copy())
            continue
        row.setdefault("final_quote_price", row.get("current_price"))
        signal = _signal_from_candidate(row)
        technical = row.get("earnings_technical_context") if isinstance(row.get("earnings_technical_context"), dict) else technical_by_ticker.get(row.get("ticker"), {})
        sector = {"sector": row.get("sector"), "industry": row.get("industry")}
        catalyst = {"category": "earnings_calendar", "report_date": row.get("report_date"), "report_time": row.get("report_time")}
        freshness = freshness_by_ticker.get(row.get("ticker"), {"price_freshness": row.get("price_freshness")})
        if row.get("ohlcv_freshness_status") == "fresh":
            freshness = {**freshness, "stale_critical_data": False, "price_stale": False, "price_freshness": "fresh"}
        try:
            card = _build_card(generated_at, signal, technical, sector, catalyst, freshness, config)
        except Exception as exc:
            row = _mark_unavailable(row, f"{type(exc).__name__}: {exc}")
            enriched.append(row)
            setup_results.append(_result(row).copy())
            continue
        card = _complete_card_from_earnings_refresh(card, row)
        row = _merge_full_card(row, card, no_hold_through_event=no_hold_through_event, risk_mode=risk_mode, allow_sandbox_paper=allow_sandbox_paper)
        row = finalize_earnings_setup_row(row, no_hold_through_event=no_hold_through_event, risk_mode=risk_mode)
        enriched.append(row)
        setup_results.append(_result(row, card).copy())
    setup_refresh_diagnostics = finalize_earnings_setup_outputs(enriched, ohlcv_payload=ohlcv_payload, technical_payload=technical_payload)
    payload = {
        **brand_metadata(),
        "generated_at": generated_at,
        "mode": "earnings_setup_pipeline",
        "candidate_count": len(prepared_candidates),
        "full_count": sum(1 for item in enriched if item.get("setup_engine_status") == "full"),
        "partial_count": sum(1 for item in enriched if item.get("setup_engine_status") == "partial"),
        "unavailable_count": sum(1 for item in enriched if item.get("setup_engine_status") == "unavailable"),
        "setup_plan_available_count": sum(1 for item in enriched if item.get("setup_plan_available")),
        "setup_refresh": setup_refresh_diagnostics,
        "candidates": enriched,
        "setup_results": setup_results,
        "quality": build_earnings_setup_quality(enriched),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
    }
    output_paths = write_earnings_setup_outputs(payload, config)
    output_paths.update(setup_refresh_diagnostics.get("output_paths", {}))
    output_paths.update((ohlcv_payload or {}).get("output_paths", {}))
    payload["output_paths"] = output_paths
    return payload


def write_earnings_setup_outputs(payload: dict[str, Any], config: dict[str, Any] | None = None) -> dict[str, str]:
    output_dir = Path((config or {}).get("earnings_setup", {}).get("output_dir", DEFAULT_OUTPUT_DIR))
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "latest_earnings_setup.json"
    html_path = output_dir / "latest_earnings_setup.html"
    quality_json = output_dir / "latest_earnings_setup_quality.json"
    quality_html = output_dir / "latest_earnings_setup_quality.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_earnings_setup_html(payload), encoding="utf-8")
    quality_json.write_text(json.dumps(payload.get("quality", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    quality_html.write_text(render_earnings_setup_html({"candidates": [], "quality": payload.get("quality", {}), "mode": "earnings_setup_quality"}), encoding="utf-8")
    return {
        "earnings_setup_json": str(json_path),
        "earnings_setup_html": str(html_path),
        "earnings_setup_quality_json": str(quality_json),
        "earnings_setup_quality_html": str(quality_html),
    }


def _merge_full_card(
    row: dict[str, Any],
    card: dict[str, Any],
    *,
    no_hold_through_event: bool,
    risk_mode: str,
    allow_sandbox_paper: bool,
) -> dict[str, Any]:
    missing = _missing_full_fields(card)
    plan_status = str(card.get("plan_status") or "")
    status = "full" if plan_status == "generated" and not missing else "partial" if plan_status else "unavailable"
    merged = dict(row)
    if status == "full":
        for key, value in card.items():
            if value not in (None, "", []):
                merged[key] = value
        merged["reward_risk"] = card.get("reward_risk_target_2")
        merged["rr_from_current_price_to_target_2"] = card.get("reward_risk_target_2")
        merged["setup_score"] = card.get("setup_quality_score") or merged.get("setup_score")
        merged["atr_check"] = card.get("atr_check_label")
        merged["volume_confirmation"] = card.get("volume_confirmation_label")
        merged["relative_strength"] = card.get("relative_strength_label")
        if merged.get("ideal_entry_low") and merged.get("ideal_entry_high") and not merged.get("entry_zone"):
            merged["entry_zone"] = f"${float(merged['ideal_entry_low']):.2f} - ${float(merged['ideal_entry_high']):.2f}"
        if merged.get("invalidation_level") and not merged.get("invalidation"):
            merged["invalidation"] = merged.get("invalidation_level")
        merged["readiness_badge"] = card.get("plan_status_detail") or card.get("plan_actionability_label") or merged.get("readiness_badge")
        existing_action = str(merged.get("final_action") or "")
        if existing_action.startswith("blocked_"):
            merged["final_action"] = existing_action
            merged["ready_to_enter"] = False
        elif allow_sandbox_paper and _earnings_event_risk_permits_sandbox(merged, no_hold_through_event=no_hold_through_event, risk_mode=risk_mode):
            merged["final_action"] = "sandbox_place_eligible"
            merged["ready_to_enter"] = True
        else:
            merged["final_action"] = "setup_review" if not no_hold_through_event else "analysis_only"
            merged["ready_to_enter"] = False
    else:
        merged["final_action"] = "analysis_only" if status == "partial" else "blocked_invalid_plan"
        merged["ready_to_enter"] = False
    merged["setup_engine_status"] = status
    merged["setup_engine_missing_fields"] = missing
    merged["setup_engine_fallback_used"] = status != "full"
    merged["setup_engine_fallback_reason"] = None if status == "full" else f"research plan status={plan_status or 'missing'}; missing={','.join(missing) or 'unknown'}"
    merged["full_setup_engine_card"] = card if status == "full" else {}
    return merged


def _complete_card_from_earnings_refresh(card: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    completed = dict(card)
    technical = row.get("earnings_technical_context") if isinstance(row.get("earnings_technical_context"), dict) else {}
    if _missing_label(completed.get("volume_confirmation_label")):
        completed["volume_confirmation_label"] = _volume_confirmation_label(technical)
    if _missing_label(completed.get("relative_strength_label")):
        completed["relative_strength_label"] = _relative_strength_label(technical)
    if not completed.get("activation_trigger"):
        completed["activation_trigger"] = "Recheck after earnings; use only with fresh quote inside entry zone or confirmed breakout/retest."
    return completed


def _missing_label(value: Any) -> bool:
    return value in (None, "", [], "Unknown")


def _volume_confirmation_label(technical: dict[str, Any]) -> str:
    relative_volume = _number(technical.get("relative_volume"))
    volume_score = _number(technical.get("volume_confirmation_score"))
    if relative_volume is not None:
        if relative_volume >= 1.1:
            return "Volume confirmation positive"
        if relative_volume >= 0.8:
            return "Volume confirmation neutral"
        return "Volume confirmation weak"
    if volume_score is not None:
        if volume_score >= 60:
            return "Volume confirmation positive"
        if volume_score >= 45:
            return "Volume confirmation neutral"
    return "Volume confirmation unavailable"


def _relative_strength_label(technical: dict[str, Any]) -> str:
    trend_score = _number(technical.get("trend_score"))
    positives = technical.get("top_positive_technical_factors") if isinstance(technical.get("top_positive_technical_factors"), list) else []
    negatives = technical.get("top_negative_technical_factors") if isinstance(technical.get("top_negative_technical_factors"), list) else []
    if trend_score is not None:
        if trend_score >= 70 and not negatives:
            return "Relative strength supportive"
        if trend_score >= 55 or positives:
            return "Relative strength mixed/supportive"
        return "Relative strength weak"
    return "Relative strength fallback unavailable"


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _mark_unavailable(row: dict[str, Any], reason: str) -> dict[str, Any]:
    row = dict(row)
    row["setup_engine_status"] = "unavailable"
    row["setup_engine_missing_fields"] = REQUIRED_FULL_FIELDS
    row["setup_engine_fallback_used"] = True
    row["setup_engine_fallback_reason"] = reason
    row["ready_to_enter"] = False
    if not str(row.get("final_action") or "").startswith("blocked_"):
        row["final_action"] = "blocked_invalid_plan"
    row.setdefault("warnings", []).append(reason)
    return row


def _signal_from_candidate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "ticker": row.get("ticker"),
        "company_name": row.get("company_name") or row.get("ticker"),
        "signal": "WATCH",
        "signal_display": "Watch",
        "brain_v2_score": row.get("setup_score") or 70,
        "confidence": 0.65,
        "risk_flags": ["earnings_event_risk"],
        "upcoming_earnings_date": row.get("report_date"),
        "source": "earnings_calendar",
    }


def _missing_full_fields(card: dict[str, Any]) -> list[str]:
    missing = []
    for field in REQUIRED_FULL_FIELDS:
        value = card.get(field)
        if value in (None, "", [], "Unknown"):
            missing.append(field)
    return missing


def _earnings_event_risk_permits_sandbox(row: dict[str, Any], *, no_hold_through_event: bool, risk_mode: str) -> bool:
    if not no_hold_through_event:
        return True
    if risk_mode == "aggressive":
        return True
    if risk_mode == "normal" and row.get("report_time") == "afterhours":
        return True
    return False


def _result(row: dict[str, Any], card: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "ticker": row.get("ticker"),
        "setup_engine_status": row.get("setup_engine_status"),
        "setup_engine_missing_fields": row.get("setup_engine_missing_fields", []),
        "setup_engine_fallback_used": bool(row.get("setup_engine_fallback_used")),
        "setup_engine_fallback_reason": row.get("setup_engine_fallback_reason"),
        "card": card or {},
        "warnings": row.get("warnings", []),
        "errors": row.get("errors", []),
    }


def _load_json(path: Path) -> Any:
    if not path or not str(path):
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _technical_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    rows = payload.get("composites", []) if isinstance(payload, dict) else []
    return {str(row.get("ticker") or "").upper(): row for row in rows if isinstance(row, dict) and row.get("ticker")}


def _freshness_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(payload, dict):
        return {}
    rows = payload.get("tickers", payload.get("freshness", []))
    if isinstance(rows, dict):
        return {str(key).upper(): value for key, value in rows.items() if isinstance(value, dict)}
    if isinstance(rows, list):
        return {str(row.get("ticker") or "").upper(): row for row in rows if isinstance(row, dict) and row.get("ticker")}
    return {}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
