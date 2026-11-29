"""Watchlist triage engine."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .bucket_renderer import write_bucket_outputs
from .bucket_rules import BUCKET_ORDER, apply_bucket_rules
from .dropped_tracker import detect_dropped_candidates, write_dropped
from .priority_scoring import priority_score, review_action
from .review_queue import build_review_queue
from .triage_config import load_triage_config
from .triage_report import append_triage_summary_to_report, build_summary, write_triage_outputs
from .watchlist_memory import load_memory, reset_memory, update_memory, write_memory


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class TriageEngine:
    def __init__(self, config_path: str | Path | None = None, *, reset_memory_requested: bool = False) -> None:
        self.config = load_triage_config(config_path)
        self.reset_memory_requested = reset_memory_requested
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def run(self) -> dict[str, Any]:
        generated_at = utc_now()
        inputs = self.config.get("input_files", {})
        candidates_raw = _read_json(inputs.get("brain_v2_top_25_json"), None, self.warnings)
        if not candidates_raw:
            candidates_raw = _read_json(inputs.get("top_25_json"), [], self.warnings)
        diagnostics = _by_ticker(_read_json(inputs.get("candidate_diagnostics_json"), [], self.warnings))
        watchlist_state = _watchlist_state(_read_json(inputs.get("watchlist_state_json"), {}, self.warnings))
        outcome_records = _read_json(inputs.get("candidate_outcomes_json"), [], self.warnings)
        outcomes_by_ticker = _outcomes_by_ticker(outcome_records)
        catalysts_by_ticker = _catalysts_by_ticker(_read_json(inputs.get("latest_catalysts_json"), {}, self.warnings))
        current_candidates = [self._candidate(candidate, index, diagnostics, watchlist_state, outcomes_by_ticker, catalysts_by_ticker) for index, candidate in enumerate(candidates_raw or [], start=1)]
        existing_memory = load_memory(self.config["output"]["watchlist_memory_json"])
        reset_backups = reset_memory(self.config["output"]["watchlist_memory_json"]) if self.reset_memory_requested else []
        if reset_backups:
            self.warnings.append(f"reset triage memory backups: {reset_backups}")
            existing_memory = []
        buckets = {bucket: [] for bucket in BUCKET_ORDER}
        bucket_names_by_ticker: dict[str, list[str]] = {}
        for candidate in current_candidates:
            matches = apply_bucket_rules(candidate, self.config)
            bucket_names_by_ticker[candidate["ticker"]] = list(matches)
            for bucket_name, reason in matches.items():
                item = self._bucket_item(candidate, bucket_name, reason)
                buckets[bucket_name].append(item)
        memory = update_memory(existing_memory, current_candidates, bucket_names_by_ticker, generated_at)
        dropped = detect_dropped_candidates(memory, current_candidates, outcomes_by_ticker)
        for dropped_item in dropped:
            item = self._dropped_bucket_item(dropped_item)
            buckets["dropped_from_top_25"].append(item)
        for bucket_name, items in buckets.items():
            items.sort(key=lambda item: item["priority_score"], reverse=True)
            for rank, item in enumerate(items, start=1):
                item["rank_in_bucket"] = rank
        review_queue = build_review_queue(buckets)
        summary = build_summary(generated_at, self.config.get("triage_name", "alphahunter_m7_watchlist_triage"), current_candidates, buckets, review_queue, self.warnings, self.errors)
        output_paths = {}
        bucket_dir = resolve_path(self.config["output"]["triage_dir"]) / "buckets"
        output_paths.update(write_bucket_outputs(bucket_dir, buckets))
        write_memory(self.config["output"]["watchlist_memory_json"], memory)
        write_dropped(self.config["output"]["dropped_candidates_json"], dropped)
        payload = {
            "generated_at": generated_at,
            "triage_name": self.config.get("triage_name", "alphahunter_m7_watchlist_triage"),
            "candidates": current_candidates,
            "buckets": buckets,
            "review_queue": review_queue,
            "summary": summary,
            "watchlist_memory": memory,
            "dropped_candidates": dropped,
            "warnings": self.warnings,
            "errors": self.errors,
            "output_paths": {},
        }
        output_paths.update(write_triage_outputs(payload, self.config))
        payload["output_paths"] = output_paths
        append_triage_summary_to_report(inputs.get("latest_report_json", ""), summary, output_paths["latest_triage_report_md"])
        return payload

    def _candidate(self, candidate: dict[str, Any], index: int, diagnostics: dict[str, dict[str, Any]], watchlist_state: dict[str, dict[str, Any]], outcomes_by_ticker: dict[str, dict[str, Any]], catalysts_by_ticker: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
        ticker = candidate.get("ticker", "")
        brain = candidate.get("brain_v2") or {}
        signals = candidate.get("signals") or {}
        diagnostic = diagnostics.get(ticker, {})
        watch = watchlist_state.get(ticker, {})
        outcome = outcomes_by_ticker.get(ticker, {})
        return {
            "ticker": ticker,
            "company_name": candidate.get("company_name") or ticker,
            "current_rank": brain.get("brain_v2_rank") or index,
            "previous_rank": brain.get("previous_rank") or watch.get("latest_rank"),
            "brain_v2_score": _number(brain.get("brain_v2_score")),
            "previous_brain_v2_score": _previous_score(brain, watch),
            "brain_score_change": _number(brain.get("brain_score_change", brain.get("score_change"))),
            "base_score": _number(candidate.get("score")),
            "confidence": _number(candidate.get("confidence")),
            "confidence_change": _number(brain.get("confidence_change")) or 0,
            "rank_change": _number(brain.get("rank_change")) or 0,
            "data_quality": _number(diagnostic.get("data_quality") or signals.get("provider_quality_score")),
            "quality_status": diagnostic.get("quality_status") or "unknown",
            "sector": signals.get("sector") or diagnostic.get("sector"),
            "industry": signals.get("industry") or diagnostic.get("industry"),
            "tailwind_category": (candidate.get("tailwind") or {}).get("category", "none_or_unknown"),
            "flags": brain.get("flags", {}),
            "relative_volume_30d": signals.get("relative_volume_30d"),
            "risk_flags": list(candidate.get("risk_flags") or diagnostic.get("main_risk_flags") or []),
            "missing_data": list(candidate.get("missing_data") or diagnostic.get("missing_data") or []),
            "provider_conflicts": list(signals.get("provider_conflicts") or []),
            "positive_drivers": list(brain.get("positive_drivers") or diagnostic.get("main_positive_drivers") or []),
            "negative_drivers": list(brain.get("negative_drivers") or []),
            "outcome_context": outcome,
            "catalysts": catalysts_by_ticker.get(ticker, []),
            "days_in_watchlist": int(brain.get("days_in_watchlist") or 0),
            "times_in_top_25": int(watch.get("times_in_top_25") or 0),
            "first_seen_date": brain.get("first_seen_date") or watch.get("first_seen_date"),
            "last_seen_date": watch.get("last_seen_date"),
            "upcoming_earnings_date": (brain.get("flags", {}).get("earnings", {}) or {}).get("upcoming_earnings_date"),
            "days_until_earnings": (brain.get("flags", {}).get("earnings", {}) or {}).get("days_until_earnings"),
            "provider_quality_band": signals.get("provider_quality_band"),
            "is_new_entrant": bool(brain.get("new_entrant")),
            "dropped_from_top_25": bool(brain.get("dropped_from_previous_top_25")),
            "watchlist_status": watch.get("status"),
        }

    def _bucket_item(self, candidate: dict[str, Any], bucket_name: str, reason: str) -> dict[str, Any]:
        return {
            "ticker": candidate["ticker"],
            "company_name": candidate["company_name"],
            "bucket_name": bucket_name,
            "priority_score": priority_score(candidate, bucket_name, self.config),
            "rank_in_bucket": 0,
            "reason": reason,
            "supporting_fields": {
                "brain_v2_score": candidate.get("brain_v2_score"),
                "brain_score_change": candidate.get("brain_score_change"),
                "rank_change": candidate.get("rank_change"),
                "confidence": candidate.get("confidence"),
                "data_quality": candidate.get("data_quality"),
                "catalyst_categories": sorted({item.get("category") for item in candidate.get("catalysts", []) if item.get("category")}),
            },
            "risk_flags": candidate.get("risk_flags", []),
            "missing_data": candidate.get("missing_data", []),
            "outcome_context": candidate.get("outcome_context", {}),
            "catalysts": candidate.get("catalysts", []),
            "recommended_review_action": review_action(bucket_name),
            "source_paths": self.config.get("input_files", {}),
        }

    def _dropped_bucket_item(self, dropped: dict[str, Any]) -> dict[str, Any]:
        return {
            "ticker": dropped["ticker"],
            "company_name": dropped["company_name"],
            "bucket_name": "dropped_from_top_25",
            "priority_score": 45,
            "rank_in_bucket": 0,
            "reason": "Candidate dropped from the Brain v2 Top 25.",
            "supporting_fields": {"reason_inferred": dropped.get("reason_inferred"), "last_rank": dropped.get("last_rank")},
            "risk_flags": dropped.get("risk_flags", []),
            "missing_data": [],
            "outcome_context": dropped.get("outcome_context", {}),
            "recommended_review_action": "remove_from_manual_watchlist_candidate",
            "source_paths": self.config.get("input_files", {}),
        }


def _read_json(path_value: str | Path | None, default: Any, warnings: list[str]) -> Any:
    if not path_value:
        return default
    path = resolve_path(path_value)
    if not path.exists():
        warnings.append(f"missing optional triage input: {path}")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        warnings.append(f"invalid triage input json: {path}")
        return default


def _by_ticker(rows: Any) -> dict[str, dict[str, Any]]:
    return {item.get("ticker"): item for item in rows if isinstance(item, dict) and item.get("ticker")} if isinstance(rows, list) else {}


def _watchlist_state(payload: Any) -> dict[str, dict[str, Any]]:
    rows = payload.get("watchlist", []) if isinstance(payload, dict) else payload if isinstance(payload, list) else []
    return _by_ticker(rows)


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


def _previous_score(brain: dict[str, Any], watch: dict[str, Any]) -> float | None:
    score = brain.get("previous_brain_v2_score")
    if isinstance(score, (int, float)):
        return float(score)
    current = brain.get("brain_v2_score")
    change = brain.get("brain_score_change", brain.get("score_change"))
    if isinstance(current, (int, float)) and isinstance(change, (int, float)):
        return float(current - change)
    return _number(watch.get("latest_brain_v2_score"))
