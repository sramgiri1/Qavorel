"""Integration layer for directional signal calibration v2."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .calibration_config import calibration_config_path_from_signal_config, calibration_v2_enabled, load_signal_calibration_config
from .calibration_report import write_calibration_outputs
from .data_reliability import score_data_reliability
from .evidence_scoring import score_evidence
from .risk_severity import classify_risk_severity
from .signal_decision_model import decide_signal
from .signal_distribution import analyze_distribution
from .outcome_lag import freeze_backtest_summary, lag_outcome_context
from .threshold_optimizer import suggest_threshold_adjustments


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def maybe_calibrate_signal_records(
    records: list[dict[str, Any]],
    signal_config: dict[str, Any],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    calibration_config = load_signal_calibration_config(calibration_config_path_from_signal_config(signal_config))
    if not calibration_v2_enabled(signal_config, calibration_config):
        return {"enabled": False, "records": records, "summary": {}, "warnings": [], "errors": [], "output_paths": {}}
    return calibrate_signal_records(records, calibration_config, generated_at=generated_at)


def calibrate_signal_records(records: list[dict[str, Any]], config: dict[str, Any], *, generated_at: str | None = None) -> dict[str, Any]:
    generated_at = generated_at or utc_now()
    as_of = str(config.get("calibration_as_of") or generated_at)[:10]
    lagged_records = []
    for record in records:
        updated = dict(record)
        updated["outcome_context"] = lag_outcome_context(updated.get("outcome_context") if isinstance(updated.get("outcome_context"), dict) else {}, as_of=as_of)
        updated["backtest_context"] = freeze_backtest_summary(
            updated.get("backtest_context") if isinstance(updated.get("backtest_context"), dict) else {},
            ticker=str(updated.get("ticker") or ""),
            as_of=as_of,
            vintage=str(updated.get("vintage") or updated.get("selection_date") or as_of),
        )
        lagged_records.append(updated)
    enriched_records = _attach_local_context(lagged_records, config)
    calibrated_records: list[dict[str, Any]] = []
    directional_records: list[dict[str, Any]] = []
    warnings: list[str] = []
    errors: list[str] = []
    replace_output = bool(config.get("integration", {}).get("replace_directional_signal_output", True))

    for record in enriched_records:
        risk = classify_risk_severity(record, config)
        reliability = score_data_reliability(record, config)
        evidence = score_evidence(record, config, risk, reliability)
        decision = decide_signal(
            original_signal=str(record.get("signal") or "WATCH"),
            evidence=evidence,
            risk=risk,
            reliability=reliability,
            config=config,
            raw_score=_number(record.get("brain_v2_score")),
            raw_confidence=_number(record.get("confidence")),
        )
        calibrated = _calibrated_record(record, evidence, risk, reliability, decision)
        confidence_explanation = _confidence_explanation(record, evidence, risk, reliability)
        updated = dict(record)
        updated.update({
            "original_signal": calibrated["original_signal"],
            "calibrated_signal": calibrated["calibrated_signal"],
            "signal_changed": calibrated["signal_changed"],
            "signal_change_reason": calibrated["signal_change_reason"],
            "positive_evidence_score": calibrated["positive_evidence_score"],
            "negative_evidence_score": calibrated["negative_evidence_score"],
            "data_reliability_score": calibrated["data_reliability_score"],
            "trend_confirmation_score": calibrated["trend_confirmation_score"],
            "catalyst_score": calibrated["catalyst_score"],
            "outcome_score": calibrated["outcome_score"],
            "backtest_score": calibrated["backtest_score"],
            "blocker_severity_score": calibrated["blocker_severity_score"],
            "final_signal_confidence": calibrated["final_signal_confidence"],
            "severe_blockers": calibrated["severe_blockers"],
            "moderate_risks": calibrated["moderate_risks"],
            "signal_subtype": calibrated["signal_subtype"],
            "signal_grade": calibrated["signal_grade"],
            "signal_explanation": calibrated["signal_explanation"],
            "confidence_explanation": confidence_explanation,
            "calibration_v2_enabled": True,
        })
        supporting = updated.get("supporting_fields") if isinstance(updated.get("supporting_fields"), dict) else {}
        supporting.update({
            "positive_evidence_score": calibrated["positive_evidence_score"],
            "negative_evidence_score": calibrated["negative_evidence_score"],
            "data_reliability_score": calibrated["data_reliability_score"],
            "trend_confirmation_score": calibrated["trend_confirmation_score"],
            "catalyst_score": calibrated["catalyst_score"],
            "outcome_score": calibrated["outcome_score"],
            "backtest_score": calibrated["backtest_score"],
            "blocker_severity_score": calibrated["blocker_severity_score"],
            "missing_critical_fields": reliability.missing_critical_fields,
            "missing_noncritical_fields": reliability.missing_noncritical_fields,
            "signal_subtype": calibrated["signal_subtype"],
            "signal_grade": calibrated["signal_grade"],
            "confidence_explanation": confidence_explanation,
        })
        updated["supporting_fields"] = supporting
        if replace_output:
            updated["signal"] = decision.calibrated_signal
            updated["signal_strength"] = decision.signal_strength
            updated["signal_reason"] = decision.signal_change_reason
            updated["manual_checks_required"] = decision.manual_checks_required
            updated["blocking_issues"] = decision.blocking_issues
        calibrated_records.append(calibrated)
        directional_records.append(updated)

    distribution = analyze_distribution(calibrated_records, config).to_dict()
    if distribution.get("warning_flags"):
        warnings.extend(distribution["warning_flags"])
    threshold_suggestions = suggest_threshold_adjustments(calibrated_records, distribution, config)
    distribution_diagnostics = _distribution_diagnostics(calibrated_records, distribution)
    before_counts = count_signals(records)
    after_counts = count_signals(directional_records)
    summary = {
        "generated_at": generated_at,
        "calibration_name": config.get("calibration_name", "alphahunter_m17_directional_signal_calibration_v2"),
        "enabled": True,
        "candidate_count": len(calibrated_records),
        "signal_changed_count": sum(1 for record in calibrated_records if record.get("signal_changed")),
        "before_signal_counts": before_counts,
        "after_signal_counts": after_counts,
        "signal_counts": after_counts,
        "distribution": distribution,
        "distribution_diagnostics": distribution_diagnostics,
        "threshold_suggestion_count": threshold_suggestions.get("suggestion_count", 0),
        "provider_calls_allowed": False,
        "provider_calls_made": 0,
        "fmp_calls_avoided_due_to_local_mode": True,
        "warnings": warnings,
        "errors": errors,
        "output_paths": {},
    }
    payload = {
        "generated_at": generated_at,
        "calibration_name": config.get("calibration_name", "alphahunter_m17_directional_signal_calibration_v2"),
        "enabled": True,
        "mode": config.get("mode", "local_outputs_only"),
        "provider_calls_allowed": False,
        "provider_calls_made": 0,
        "calibrated_records": calibrated_records,
        "summary": summary,
        "threshold_suggestions": threshold_suggestions,
        "distribution_diagnostics": distribution_diagnostics,
        "warnings": warnings,
        "errors": errors,
        "output_paths": {},
    }
    output_paths = write_calibration_outputs(payload, config)
    payload["output_paths"] = output_paths
    payload["summary"]["output_paths"] = output_paths
    return {
        "enabled": True,
        "records": directional_records,
        "calibrated_records": calibrated_records,
        "summary": payload["summary"],
        "threshold_suggestions": threshold_suggestions,
        "warnings": warnings,
        "errors": errors,
        "output_paths": output_paths,
    }


def _attach_local_context(records: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    freshness = _read_json(config.get("input_files", {}).get("freshness_json"), {})
    freshness_by_ticker = {}
    if isinstance(freshness, dict):
        for item in freshness.get("candidate_freshness", []):
            if isinstance(item, dict) and item.get("ticker"):
                freshness_by_ticker[str(item["ticker"]).upper()] = item
    output = []
    for record in records:
        updated = dict(record)
        ticker = str(updated.get("ticker") or "").upper()
        if ticker and ticker in freshness_by_ticker:
            updated["freshness_context"] = freshness_by_ticker[ticker]
        output.append(updated)
    return output


SIGNAL_ORDER = [
    "DATA_BLOCKED",
    "AVOID",
    "SELL",
    "SELL_REVIEW",
    "NEEDS_REVIEW",
    "STRONG_BUY",
    "BUY",
    "HOLD",
    "WATCH",
]


def count_signals(records: list[dict[str, Any]]) -> dict[str, int]:
    counts = {signal: 0 for signal in SIGNAL_ORDER}
    for record in records:
        signal = record.get("signal")
        if signal in counts:
            counts[signal] += 1
    return counts


def _calibrated_record(record: dict[str, Any], evidence: Any, risk: Any, reliability: Any, decision: Any) -> dict[str, Any]:
    original = str(record.get("signal") or "WATCH")
    calibrated = decision.calibrated_signal
    return {
        "ticker": record.get("ticker"),
        "company_name": record.get("company_name", ""),
        "original_signal": original,
        "calibrated_signal": calibrated,
        "signal_changed": original != calibrated,
        "signal_change_reason": decision.signal_change_reason,
        "positive_evidence_score": evidence.positive_evidence_score,
        "negative_evidence_score": evidence.negative_evidence_score,
        "data_reliability_score": reliability.data_reliability_score,
        "trend_confirmation_score": evidence.trend_confirmation_score,
        "catalyst_score": evidence.catalyst_score,
        "outcome_score": evidence.outcome_score,
        "backtest_score": evidence.backtest_score,
        "blocker_severity_score": risk.blocker_severity_score,
        "final_signal_confidence": decision.final_signal_confidence,
        "severe_blockers": risk.severe_blockers,
        "moderate_risks": risk.moderate_risks,
        "positive_drivers": evidence.drivers,
        "manual_checks_required": decision.manual_checks_required,
        "supporting_fields": record.get("supporting_fields", {}),
        "source_paths": record.get("source_paths", {}),
        "signal_subtype": decision.signal_subtype,
        "signal_grade": decision.signal_grade,
        "signal_explanation": decision.signal_explanation,
    }


def _read_json(path_value: str | Path | None, default: Any) -> Any:
    if not path_value:
        return default
    path = resolve_path(path_value)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def _confidence_explanation(record: dict[str, Any], evidence: Any, risk: Any, reliability: Any) -> dict[str, Any]:
    confidence = _number(record.get("confidence"))
    confidence_pct = confidence * 100 if confidence is not None and confidence <= 1 else confidence
    band = "unknown"
    if confidence_pct is not None:
        if confidence_pct >= 80:
            band = "High"
        elif confidence_pct >= 65:
            band = "Medium"
        elif confidence_pct >= 45:
            band = "Low"
        else:
            band = "Very Low"
    reasons: list[str] = []
    if "partial_data_fetch_warning" in risk.moderate_risks:
        reasons.append("partial data warning")
    if not _has_completed_outcomes(record):
        reasons.append("no completed outcome windows")
    if reliability.stale_critical_fields:
        reasons.append("critical stale-data warning")
    elif not reliability.stale_noncritical_fields:
        reasons.append("provider data fresh")
    if not _has_catalysts(record):
        reasons.append("no high-confidence catalyst available")
    return {
        "base_confidence": confidence,
        "confidence_percent": round(confidence_pct, 2) if confidence_pct is not None else None,
        "confidence_band": band,
        "data_quality_contribution": f"data reliability {reliability.data_reliability_score}",
        "provider_freshness_contribution": "provider data fresh" if not reliability.stale_critical_fields else "provider freshness needs review",
        "missing_data_penalty": reliability.missing_noncritical_fields + reliability.missing_critical_fields,
        "partial_data_warning_penalty": "partial_data_fetch_warning" in risk.moderate_risks,
        "catalyst_availability_penalty": "no high-confidence catalyst available" if not _has_catalysts(record) else "",
        "outcome_backtest_maturity_penalty": "no completed outcome windows" if not _has_completed_outcomes(record) else "",
        "summary": ", ".join(reasons) or "confidence supported by available local data",
    }


def _has_catalysts(record: dict[str, Any]) -> bool:
    context = record.get("news_catalyst_context") if isinstance(record.get("news_catalyst_context"), dict) else {}
    catalysts = context.get("catalysts", [])
    return isinstance(catalysts, list) and bool(catalysts)


def _has_completed_outcomes(record: dict[str, Any]) -> bool:
    outcome = record.get("outcome_context") if isinstance(record.get("outcome_context"), dict) else {}
    windows = outcome.get("outcome_windows") if isinstance(outcome.get("outcome_windows"), dict) else {}
    return any(isinstance(item, dict) and item.get("status") == "complete" for item in windows.values())


def _distribution_diagnostics(records: list[dict[str, Any]], distribution: dict[str, Any]) -> dict[str, Any]:
    subtype_counts: dict[str, int] = {}
    grade_counts: dict[str, int] = {}
    near_buy = []
    for record in records:
        subtype = str(record.get("signal_subtype") or "unspecified")
        grade = str(record.get("signal_grade") or "ungraded")
        subtype_counts[subtype] = subtype_counts.get(subtype, 0) + 1
        grade_counts[grade] = grade_counts.get(grade, 0) + 1
        if record.get("signal_subtype") == "near_buy":
            near_buy.append(record.get("ticker"))
    return {
        "counts": distribution.get("counts", {}),
        "ratios": distribution.get("ratios", {}),
        "subtype_counts": subtype_counts,
        "grade_counts": grade_counts,
        "near_buy_tickers": [ticker for ticker in near_buy if ticker],
        "notes": distribution.get("distribution_notes", []),
    }


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
