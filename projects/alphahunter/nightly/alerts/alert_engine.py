"""Smart Alert engine."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .alert_config import load_alert_config
from .alert_dedup import apply_deduplication
from .alert_history import load_history, reset_history, update_history
from .alert_priority import sort_alerts
from .alert_renderer import append_alert_summary_to_report, build_summary, write_alert_outputs
from .alert_rules import run_alert_rules


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class AlertEngine:
    def __init__(self, config_path: str | Path | None = None, *, reset_history_requested: bool = False) -> None:
        self.config = load_alert_config(config_path)
        self.reset_history_requested = reset_history_requested
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def run(self) -> dict[str, Any]:
        generated_at = utc_now()
        inputs = self.config.get("input_files", {})
        brain_candidates = _read_json(inputs.get("brain_v2_top_25_json"), [], self.warnings)
        if not brain_candidates:
            brain_candidates = _read_json(inputs.get("top_25_json"), [], self.warnings)
        diagnostics = _by_ticker(_read_json(inputs.get("candidate_diagnostics_json"), [], self.warnings))
        triage_report = _read_json(inputs.get("triage_report_json"), {}, self.warnings)
        triage_buckets = triage_report.get("buckets", {}) if isinstance(triage_report, dict) else {}
        bucket_names_by_ticker = _bucket_names_by_ticker(triage_buckets)
        review_queue = _read_json(inputs.get("review_queue_json"), [], self.warnings)
        review_by_ticker = _by_ticker(review_queue)
        outcomes_by_ticker = _outcomes_by_ticker(_read_json(inputs.get("candidate_outcomes_json"), [], self.warnings))
        watch_memory = _by_ticker(_read_json(inputs.get("watchlist_memory_json"), [], self.warnings))
        dropped = _read_json(inputs.get("dropped_candidates_json"), [], self.warnings)
        catalysts_by_ticker = _catalysts_by_ticker(_read_json(inputs.get("latest_catalysts_json"), {}, self.warnings))

        contexts = [
            self._candidate_context(candidate, index, bucket_names_by_ticker, diagnostics, review_by_ticker, outcomes_by_ticker, watch_memory, catalysts_by_ticker)
            for index, candidate in enumerate(brain_candidates or [], start=1)
        ]
        seen = {context["ticker"] for context in contexts}
        for dropped_candidate in dropped if isinstance(dropped, list) else []:
            ticker = dropped_candidate.get("ticker")
            if ticker and ticker not in seen:
                contexts.append(self._dropped_context(dropped_candidate, outcomes_by_ticker))

        history_path = self.config["output"]["alert_history_json"]
        history = load_history(history_path)
        reset_backups = reset_history(history_path) if self.reset_history_requested else []
        if reset_backups:
            self.warnings.append(f"reset alert history backups: {reset_backups}")
            history = []

        raw_alerts = run_alert_rules(contexts, self.config, generated_at)
        raw_alerts = self._filter_and_limit(raw_alerts)
        alerts, suppressed_alerts = apply_deduplication(raw_alerts, history, self.config, generated_at)
        history = update_history(history, alerts, suppressed_alerts, generated_at)
        summary = build_summary(
            generated_at,
            self.config.get("alert_name", "alphahunter_m8_smart_alerts"),
            alerts,
            suppressed_alerts,
            self.warnings,
            self.errors,
            int(self.config.get("report", {}).get("max_alerts_email", 10)),
        )
        payload = {
            "generated_at": generated_at,
            "alert_name": self.config.get("alert_name", "alphahunter_m8_smart_alerts"),
            "alerts": alerts,
            "suppressed_alerts": suppressed_alerts,
            "summary": summary,
            "source_files": inputs,
            "disclaimer": "This alert report is for research workflow prioritization only. It is not investment advice and does not recommend buying, selling, or holding any security.",
            "warnings": self.warnings,
            "errors": self.errors,
            "output_paths": {},
        }
        output_paths = write_alert_outputs(payload, self.config, history)
        payload["output_paths"] = output_paths
        append_alert_summary_to_report(inputs.get("latest_report_json", ""), summary, output_paths["latest_alerts_md"])
        return payload

    def _candidate_context(
        self,
        candidate: dict[str, Any],
        index: int,
        bucket_names_by_ticker: dict[str, list[str]],
        diagnostics: dict[str, dict[str, Any]],
        review_by_ticker: dict[str, dict[str, Any]],
        outcomes_by_ticker: dict[str, dict[str, Any]],
        watch_memory: dict[str, dict[str, Any]],
        catalysts_by_ticker: dict[str, list[dict[str, Any]]],
    ) -> dict[str, Any]:
        ticker = candidate.get("ticker", "")
        brain = candidate.get("brain_v2") or {}
        signals = candidate.get("signals") or {}
        diagnostic = diagnostics.get(ticker, {})
        review = review_by_ticker.get(ticker, {})
        outcome = outcomes_by_ticker.get(ticker, {})
        memory = watch_memory.get(ticker, {})
        flags = brain.get("flags") or {}
        earnings = flags.get("earnings") or {}
        bucket_names = bucket_names_by_ticker.get(ticker, [])
        return {
            "ticker": ticker,
            "company_name": candidate.get("company_name") or ticker,
            "current_rank": brain.get("brain_v2_rank") or index,
            "previous_rank": brain.get("previous_rank") or memory.get("latest_rank"),
            "brain_v2_score": _number(brain.get("brain_v2_score")),
            "previous_brain_v2_score": _previous_score(brain, memory),
            "score_change": _number(brain.get("brain_score_change", brain.get("score_change"))),
            "rank_change": _number(brain.get("rank_change")),
            "confidence": _number(candidate.get("confidence")),
            "confidence_change": _number(brain.get("confidence_change")) or 0,
            "data_quality": _number(diagnostic.get("data_quality") or signals.get("provider_quality_score")),
            "data_quality_change": _number(brain.get("data_quality_change")) or 0,
            "risk_flags": list(candidate.get("risk_flags") or diagnostic.get("main_risk_flags") or []),
            "missing_data": list(candidate.get("missing_data") or diagnostic.get("missing_data") or []),
            "provider_conflicts": list(signals.get("provider_conflicts") or []),
            "bucket_names": bucket_names,
            "flags": flags,
            "relative_volume_30d": _number(signals.get("relative_volume_30d")),
            "days_until_earnings": earnings.get("days_until_earnings"),
            "outcome_context": outcome,
            "catalysts": catalysts_by_ticker.get(ticker, []),
            "review_queue_priority": review.get("priority_score"),
            "in_review_queue": bool(review),
            "source_paths": self.config.get("input_files", {}),
        }

    def _dropped_context(self, dropped: dict[str, Any], outcomes_by_ticker: dict[str, dict[str, Any]]) -> dict[str, Any]:
        ticker = dropped.get("ticker", "")
        return {
            "ticker": ticker,
            "company_name": dropped.get("company_name") or ticker,
            "current_rank": dropped.get("current_rank"),
            "previous_rank": dropped.get("last_rank"),
            "brain_v2_score": dropped.get("current_brain_v2_score"),
            "previous_brain_v2_score": dropped.get("last_brain_v2_score"),
            "score_change": dropped.get("score_change"),
            "rank_change": None,
            "confidence": None,
            "data_quality": None,
            "risk_flags": list(dropped.get("risk_flags") or []),
            "missing_data": [],
            "provider_conflicts": [],
            "bucket_names": ["dropped_from_top_25"],
            "flags": {},
            "relative_volume_30d": None,
            "days_until_earnings": None,
            "outcome_context": dropped.get("outcome_context") or outcomes_by_ticker.get(ticker, {}),
            "dropped_from_top_25": True,
            "dropped_reason": dropped.get("reason_inferred"),
            "source_paths": self.config.get("input_files", {}),
        }

    def _filter_and_limit(self, alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        report_config = self.config.get("report", {})
        include_info = bool(report_config.get("include_info_alerts", False))
        if not include_info:
            alerts = [alert for alert in alerts if alert.get("severity") != "info"]
        per_type_limit = int(report_config.get("max_alerts_per_type", 5))
        counts: dict[str, int] = {}
        limited: list[dict[str, Any]] = []
        for alert in sort_alerts(alerts):
            alert_type = alert.get("alert_type")
            counts[alert_type] = counts.get(alert_type, 0) + 1
            if counts[alert_type] <= per_type_limit:
                limited.append(alert)
        return limited[: int(report_config.get("max_alerts_total", 30))]


def _read_json(path_value: str | Path | None, default: Any, warnings: list[str]) -> Any:
    if not path_value:
        return default
    path = resolve_path(path_value)
    if not path.exists():
        warnings.append(f"missing optional alert input: {path}")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        warnings.append(f"invalid alert input json: {path}")
        return default


def _by_ticker(rows: Any) -> dict[str, dict[str, Any]]:
    return {item.get("ticker"): item for item in rows if isinstance(item, dict) and item.get("ticker")} if isinstance(rows, list) else {}


def _bucket_names_by_ticker(buckets: Any) -> dict[str, list[str]]:
    output: dict[str, list[str]] = {}
    if not isinstance(buckets, dict):
        return output
    for bucket_name, items in buckets.items():
        if not isinstance(items, list):
            continue
        for item in items:
            ticker = item.get("ticker") if isinstance(item, dict) else None
            if ticker:
                output.setdefault(ticker, []).append(bucket_name)
    return output


def _outcomes_by_ticker(rows: Any) -> dict[str, dict[str, Any]]:
    output = {}
    if not isinstance(rows, list):
        return output
    for record in rows:
        outcome = record.get("outcome") or {}
        ticker = outcome.get("ticker") or (record.get("selection") or {}).get("ticker")
        if ticker:
            output[ticker] = outcome
    return output


def _catalysts_by_ticker(payload: Any) -> dict[str, list[dict[str, Any]]]:
    rows = payload.get("catalysts", []) if isinstance(payload, dict) else payload if isinstance(payload, list) else []
    output: dict[str, list[dict[str, Any]]] = {}
    for record in rows:
        if isinstance(record, dict) and record.get("ticker"):
            output.setdefault(str(record["ticker"]).upper(), []).append(record)
    return output


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _previous_score(brain: dict[str, Any], memory: dict[str, Any]) -> float | None:
    score = brain.get("previous_brain_v2_score")
    if isinstance(score, (int, float)):
        return float(score)
    current = brain.get("brain_v2_score")
    change = brain.get("brain_score_change", brain.get("score_change"))
    if isinstance(current, (int, float)) and isinstance(change, (int, float)):
        return float(current - change)
    return _number(memory.get("latest_brain_v2_score"))
