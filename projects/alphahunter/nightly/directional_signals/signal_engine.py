"""M15 professional directional signal engine."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from ..production_hygiene import filter_fixture_records, write_hygiene_warnings
from ..signal_calibration.calibration_integration import maybe_calibrate_signal_records
from ..signal_calibration.outcome_lag import freeze_backtest_summary, lag_outcome_context
from .signal_config import directional_signals_enabled, env_opt_in, load_signal_config
from .signal_priority import PRIORITY_ORDER
from .signal_renderer import build_summary, write_signal_outputs
from .signal_rules import evaluate_candidate
from .signal_safety import SIGNAL_DISCLAIMER, run_signal_safety_checks
from .signal_types import DirectionalSignalCandidate, DirectionalSignalRecord, DirectionalSignalRunResult


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


SCORE_ALIASES = ["brain_v2_score", "score", "final_score", "total_score", "brain_score", "base_score"]
CONFIDENCE_ALIASES = ["confidence", "confidence_score", "signal_confidence", "candidate_confidence"]
DATA_QUALITY_ALIASES = ["data_quality", "data_quality_score", "provider_quality_score", "provider_data_quality", "quality_score"]
RANK_ALIASES = ["rank", "current_rank", "brain_v2_rank", "selection_rank"]
COMPANY_ALIASES = ["company_name", "name", "company", "name_optional"]
RISK_ALIASES = ["risk_flags", "main_risk_flags", "risks", "flags", "warning_flags"]
MISSING_ALIASES = ["missing_data", "missing_fields", "missing_data_notes"]
PRIMARY_SOURCES = {"brain_v2_top_25", "top_25", "latest_report"}
LOCAL_ONLY_MODE = True


class DirectionalSignalEngine:
    def __init__(self, config_path: str | Path | None = None) -> None:
        self.config = load_signal_config(config_path)
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.input_diagnostics: list[dict[str, Any]] = []
        self.hygiene_warnings: list[dict[str, Any]] = []

    def run(
        self,
        *,
        nightly_config: dict[str, Any] | None = None,
        explicit_cli_opt_in: bool = False,
        disabled: bool = False,
        write_disabled: bool = False,
    ) -> dict[str, Any]:
        generated_at = utc_now()
        nightly_config = nightly_config or {}
        enabled = directional_signals_enabled(
            nightly_config,
            self.config,
            explicit_cli_opt_in=explicit_cli_opt_in,
            disabled=disabled,
        )
        explicit_opt_in_detected = bool(explicit_cli_opt_in or env_opt_in(self.config))

        if not enabled:
            self.warnings.append("directional signals disabled; explicit opt-in was not detected")
            summary = build_summary(generated_at, self.config, False, explicit_opt_in_detected, [], self.warnings, self.errors)
            payload = self._payload(generated_at, False, [], summary)
            if write_disabled:
                payload["output_paths"] = write_signal_outputs(payload, self.config)
                payload["summary"]["output_paths"] = payload["output_paths"]
            return DirectionalSignalRunResult(
                generated_at=generated_at,
                signal_system_name=self.config.get("signal_system_name", "alphahunter_m15_directional_signal_engine"),
                enabled=False,
                signals=[],
                summary=payload["summary"],
                warnings=self.warnings,
                errors=self.errors,
                output_paths=payload.get("output_paths", {}),
            ).to_dict()

        records = self._build_signal_records(generated_at)
        calibration_result = maybe_calibrate_signal_records(records, self.config, generated_at=generated_at)
        if calibration_result.get("enabled"):
            records = calibration_result.get("records", records)
            self.warnings.extend(calibration_result.get("warnings", []))
            self.errors.extend(calibration_result.get("errors", []))
        records.sort(key=lambda item: (PRIORITY_ORDER.index(item["signal"]) if item["signal"] in PRIORITY_ORDER else 99, item.get("rank") or 999))
        summary = build_summary(generated_at, self.config, True, explicit_opt_in_detected, records, self.warnings, self.errors)
        if calibration_result.get("enabled"):
            summary["calibration_v2"] = calibration_result.get("summary", {})
        payload = self._payload(generated_at, True, records, summary)
        payload["input_diagnostics"] = self.input_diagnostics
        payload["provider_calls_allowed"] = False
        payload["provider_calls_made"] = 0
        payload["fmp_calls_avoided_due_to_local_mode"] = True
        payload["cache_only_mode"] = True
        safety = run_signal_safety_checks(payload)
        if not safety["passed"]:
            self.errors.extend(safety["errors"])
            self.warnings.extend(safety.get("warnings", []))
            summary = build_summary(generated_at, self.config, True, explicit_opt_in_detected, records, self.warnings, self.errors)
            if calibration_result.get("enabled"):
                summary["calibration_v2"] = calibration_result.get("summary", {})
            payload = self._payload(generated_at, True, records, summary)
            payload["input_diagnostics"] = self.input_diagnostics
            payload["provider_calls_allowed"] = False
            payload["provider_calls_made"] = 0
            payload["fmp_calls_avoided_due_to_local_mode"] = True
            payload["cache_only_mode"] = True
        output_paths = write_signal_outputs(payload, self.config)
        if self.hygiene_warnings:
            hygiene_path = write_hygiene_warnings(self.hygiene_warnings)
            output_paths["production_hygiene_warnings"] = str(hygiene_path)
        if calibration_result.get("enabled"):
            output_paths.update({f"signal_calibration_{key}": value for key, value in calibration_result.get("output_paths", {}).items()})
        payload["output_paths"] = output_paths
        payload["summary"]["output_paths"] = output_paths
        return DirectionalSignalRunResult(
            generated_at=generated_at,
            signal_system_name=self.config.get("signal_system_name", "alphahunter_m15_directional_signal_engine"),
            enabled=True,
            signals=records,
            summary=payload["summary"],
            warnings=self.warnings,
            errors=self.errors,
            output_paths=output_paths,
        ).to_dict()

    def _payload(self, generated_at: str, enabled: bool, records: list[dict[str, Any]], summary: dict[str, Any]) -> dict[str, Any]:
        return {
            "generated_at": generated_at,
            "signal_system_name": self.config.get("signal_system_name", "alphahunter_m15_directional_signal_engine"),
            "enabled": enabled,
            "directional_signal_mode": "Enabled" if enabled else "Disabled",
            "signals": records,
            "summary": summary,
            "source_files": self.config.get("input_files", {}),
            "disclaimer": SIGNAL_DISCLAIMER,
            "warnings": self.warnings,
            "errors": self.errors,
            "output_paths": {},
            "provider_calls_allowed": False,
            "provider_calls_made": 0,
            "fmp_calls_avoided_due_to_local_mode": True,
            "cache_only_mode": True,
        }

    def _build_signal_records(self, generated_at: str) -> list[dict[str, Any]]:
        context = self._load_context()
        candidates = self._build_candidates(context)
        records = []
        for candidate in candidates:
            resolved = evaluate_candidate(candidate, self.config)
            record = self._record_from_resolution(candidate, resolved, generated_at).to_dict()
            records.append(record)
            self.input_diagnostics.append(_diagnostic_for_candidate(candidate, record, context))
        return records

    def _load_context(self) -> dict[str, Any]:
        inputs = self.config.get("input_files", {})
        latest_report = _read_json(inputs.get("latest_report_json"), {}, self.warnings, "latest report")
        brain_candidates = _read_json(inputs.get("brain_v2_top_25_json"), [], self.warnings, "Brain v2 Top 25")
        top25_candidates = _read_json(inputs.get("top_25_json"), [], self.warnings, "Top 25")
        analysis_universe = _read_json(inputs.get("analysis_universe_json"), {}, self.warnings, "analysis universe") if inputs.get("analysis_universe_json") else {}
        core_watchlist = _read_json(inputs.get("core_watchlist_json"), {}, self.warnings, "core watchlist") if inputs.get("core_watchlist_json") else {}
        analysis_rows = []
        if isinstance(analysis_universe, dict):
            analysis_rows = analysis_universe.get("candidates") or analysis_universe.get("top_25") or []
        core_rows = []
        if isinstance(core_watchlist, dict):
            core_rows = core_watchlist.get("selected") or core_watchlist.get("records") or []
        if analysis_rows:
            top25_candidates = list(analysis_rows) + [row for row in (top25_candidates or []) if isinstance(row, dict)]
        elif not top25_candidates:
            top25_candidates = core_rows
        if not brain_candidates:
            brain_candidates = latest_report.get("top_25", []) if isinstance(latest_report, dict) else []
        if not top25_candidates:
            top25_candidates = latest_report.get("top_25", []) if isinstance(latest_report, dict) else []
        diagnostics_payload = _read_json(inputs.get("candidate_diagnostics_json"), [], self.warnings, "candidate diagnostics")
        diagnostics = _diagnostics_by_ticker(diagnostics_payload)
        triage_report = _read_json(inputs.get("triage_report_json"), {}, self.warnings, "triage report")
        triage_buckets = triage_report.get("buckets", {}) if isinstance(triage_report, dict) else {}
        bucket_names_by_ticker = _bucket_names_by_ticker(triage_buckets)
        review_queue = _read_json(inputs.get("review_queue_json"), [], self.warnings, "review queue")
        alerts_payload = _read_json(inputs.get("alerts_json"), {}, self.warnings, "alerts")
        outcomes_payload = _read_json(inputs.get("candidate_outcomes_json"), [], self.warnings, "candidate outcomes")
        provider_validation = _read_json(inputs.get("provider_validation_json"), {}, self.warnings, "provider validation")
        backtest_summary = _read_json(inputs.get("backtest_summary_json"), {}, self.warnings, "backtest summary")
        catalysts_payload = _read_json(inputs.get("news_catalysts_json"), {}, self.warnings, "news catalysts")
        news_summary = _read_json(inputs.get("news_summary_json"), {}, self.warnings, "news summary")
        latest_report_candidates = _latest_report_candidates(latest_report)
        review_by_ticker = _by_ticker(review_queue)
        alerts_by_ticker = _alerts_by_ticker(alerts_payload)
        outcomes_by_ticker = _outcomes_by_ticker(outcomes_payload)
        catalysts_by_ticker = _catalysts_by_ticker(catalysts_payload)
        candidate_index, sparse_diagnostics = _build_canonical_candidate_index(
            source_rows=[
                ("brain_v2_top_25", brain_candidates, inputs.get("brain_v2_top_25_json")),
                ("top_25", top25_candidates, inputs.get("top_25_json")),
                ("analysis_universe", analysis_rows, inputs.get("analysis_universe_json")),
                ("core_watchlist", core_rows, inputs.get("core_watchlist_json")),
                ("latest_report", latest_report_candidates, inputs.get("latest_report_json")),
                ("review_queue", review_queue, inputs.get("review_queue_json")),
                ("candidate_diagnostics", _diagnostic_rows(diagnostics_payload), inputs.get("candidate_diagnostics_json")),
                ("alerts", _flatten_mapping(alerts_by_ticker), inputs.get("alerts_json")),
                ("outcomes", list(outcomes_by_ticker.values()), inputs.get("candidate_outcomes_json")),
                ("news_catalysts", _flatten_mapping(catalysts_by_ticker), inputs.get("news_catalysts_json")),
            ],
            source_paths=inputs,
        )
        self.input_diagnostics.extend(sparse_diagnostics)
        return {
            "latest_report": latest_report,
            "brain_candidates": brain_candidates if isinstance(brain_candidates, list) else [],
            "top25_candidates": top25_candidates if isinstance(top25_candidates, list) else [],
            "candidate_index": candidate_index,
            "diagnostics": diagnostics,
            "bucket_names_by_ticker": bucket_names_by_ticker,
            "bucket_items_by_ticker": _bucket_items_by_ticker(triage_buckets),
            "review_by_ticker": review_by_ticker,
            "alerts_by_ticker": alerts_by_ticker,
            "outcomes_by_ticker": outcomes_by_ticker,
            "provider_validation": provider_validation if isinstance(provider_validation, dict) else {},
            "backtest_summary": backtest_summary if isinstance(backtest_summary, dict) else {},
            "catalysts_by_ticker": catalysts_by_ticker,
            "news_summary": news_summary if isinstance(news_summary, dict) else {},
            "source_paths": inputs,
        }

    def _build_candidates(self, context: dict[str, Any]) -> list[DirectionalSignalCandidate]:
        candidates: list[DirectionalSignalCandidate] = []
        for index, (ticker, record) in enumerate(context.get("candidate_index", {}).items(), start=1):
            if not _has_usable_signal_input(record):
                self.input_diagnostics.append(_diagnostic_for_sparse_only(ticker, record, "missing score or confidence after local hydration"))
                continue
            candidates.append(self._candidate_from_record(record, index, context))
        candidates, hygiene_warnings = filter_fixture_records(
            candidates,
            config=self.config,
            context="directional_signals",
        )
        if hygiene_warnings:
            self.hygiene_warnings.extend(hygiene_warnings)
            self.warnings.append(f"{len(hygiene_warnings)} fixture ticker record(s) removed from directional signal output")
        if not candidates:
            self.warnings.append("no candidates available for directional signal generation")
        return candidates

    def _candidate_from_record(self, record: dict[str, Any], index: int, context: dict[str, Any]) -> DirectionalSignalCandidate:
        ticker = normalize_ticker(record.get("ticker"))
        brain = _dict(record.get("brain_v2"))
        flags = _dict(brain.get("flags"))
        signals = _dict(record.get("signals"))
        diagnostic = context["diagnostics"].get(ticker, {})
        review = context["review_by_ticker"].get(ticker, {})
        alerts = context["alerts_by_ticker"].get(ticker, [])
        outcomes = context["outcomes_by_ticker"].get(ticker, {})
        catalysts = context["catalysts_by_ticker"].get(ticker, [])
        bucket_names = _dedupe(
            _list(record.get("bucket_names"))
            + context["bucket_names_by_ticker"].get(ticker, [])
            + _derived_buckets(record, brain, flags)
        )
        score = extract_score(record)
        score_change = _number(brain.get("brain_score_change", brain.get("score_change", record.get("score_change"))))
        previous_score = _number(brain.get("previous_brain_v2_score") or record.get("previous_brain_v2_score"))
        if previous_score is None and score is not None and score_change is not None:
            previous_score = score - score_change
        provider_quality = _provider_quality_context(signals, context.get("provider_validation", {}))
        earnings_context = _dict(flags.get("earnings") or record.get("earnings_context"))
        return DirectionalSignalCandidate(
            ticker=ticker,
            company_name=extract_company_name(record) or str(diagnostic.get("company_name") or ticker),
            rank=extract_rank(record) or index,
            previous_rank=_int(brain.get("previous_rank") or record.get("previous_rank")),
            brain_v2_score=score,
            previous_brain_v2_score=previous_score,
            brain_score_change=score_change,
            base_score=_number(record.get("base_score") or record.get("score")),
            confidence=extract_confidence(record) or extract_confidence(diagnostic),
            data_quality=extract_data_quality(record) or extract_data_quality(diagnostic) or _number(signals.get("provider_quality_score")),
            quality_status=str(diagnostic.get("quality_status") or record.get("quality_status") or ""),
            sector=record.get("sector") or diagnostic.get("sector"),
            industry=record.get("industry") or diagnostic.get("industry"),
            tailwind_category=record.get("tailwind_category") or _dict(record.get("tailwind")).get("category"),
            risk_flags=extract_risk_flags(record) or extract_risk_flags(diagnostic),
            missing_data=extract_missing_data(record) or extract_missing_data(diagnostic),
            positive_drivers=[str(item) for item in _list(brain.get("positive_drivers") or record.get("positive_drivers") or record.get("reasons"))],
            negative_drivers=[str(item) for item in _list(brain.get("negative_drivers") or record.get("negative_drivers"))],
            bucket_names=bucket_names,
            alert_context={"alerts": alerts, "review_queue_priority": _number(review.get("priority_score")) or 0, "review_queue_item": review},
            outcome_context=_lagged_outcome(outcomes, record),
            backtest_context=_frozen_backtest(context.get("backtest_summary", {}), ticker, record),
            provider_quality_context=provider_quality,
            news_catalyst_context={"catalysts": catalysts, "news_summary": context.get("news_summary", {})},
            earnings_context=earnings_context,
            days_in_watchlist=_int(record.get("days_in_watchlist") or brain.get("days_in_watchlist")) or 0,
            times_in_top_25=_int(record.get("times_in_top_25") or brain.get("times_in_top_25") or review.get("times_in_top_25")) or 0,
            first_seen_date=record.get("first_seen_date") or brain.get("first_seen_date"),
            last_seen_date=record.get("last_seen_date") or brain.get("last_seen_date"),
            source_paths=context.get("source_paths", {}),
        )

    def _candidate_from_sparse(self, ticker: str, data: dict[str, Any], context: dict[str, Any]) -> DirectionalSignalCandidate:
        review = data.get("review_by_ticker") or context["review_by_ticker"].get(ticker, {})
        alerts = data.get("alerts_by_ticker") or context["alerts_by_ticker"].get(ticker, [])
        outcomes = data.get("outcomes_by_ticker") or context["outcomes_by_ticker"].get(ticker, {})
        catalysts = data.get("catalysts_by_ticker") or context["catalysts_by_ticker"].get(ticker, [])
        bucket_names = _dedupe(_list(review.get("bucket_names")) + context["bucket_names_by_ticker"].get(ticker, []))
        return DirectionalSignalCandidate(
            ticker=ticker,
            company_name=str(review.get("company_name") or ticker),
            rank=_int(review.get("rank") or review.get("current_rank")),
            brain_v2_score=_number(review.get("brain_v2_score") or review.get("score")),
            confidence=_number(review.get("confidence")),
            data_quality=_number(review.get("data_quality")),
            quality_status=str(review.get("quality_status") or ""),
            risk_flags=[str(item) for item in _list(review.get("risk_flags"))],
            missing_data=[str(item) for item in _list(review.get("missing_data"))],
            positive_drivers=[str(item) for item in _list(review.get("positive_drivers"))],
            negative_drivers=[str(item) for item in _list(review.get("negative_drivers"))],
            bucket_names=bucket_names,
            alert_context={"alerts": alerts, "review_queue_priority": _number(review.get("priority_score")) or 0, "review_queue_item": review},
            outcome_context=_lagged_outcome(outcomes, record),
            backtest_context=_frozen_backtest(context.get("backtest_summary", {}), ticker, record),
            provider_quality_context=_provider_quality_context({}, context.get("provider_validation", {})),
            news_catalyst_context={"catalysts": catalysts, "news_summary": context.get("news_summary", {})},
            source_paths=context.get("source_paths", {}),
        )

    def _record_from_resolution(self, candidate: DirectionalSignalCandidate, resolved: dict[str, Any], generated_at: str) -> DirectionalSignalRecord:
        return DirectionalSignalRecord(
            ticker=candidate.ticker,
            company_name=candidate.company_name,
            generated_at=generated_at,
            directional_signal_mode_enabled=True,
            signal=resolved.get("signal", "WATCH"),
            signal_strength=resolved.get("signal_strength", "low"),
            signal_reason=resolved.get("reason", ""),
            supporting_fields=resolved.get("supporting_fields", {}),
            positive_drivers=[str(item) for item in resolved.get("positive_drivers", [])],
            negative_drivers=[str(item) for item in resolved.get("negative_drivers", [])],
            manual_checks_required=[str(item) for item in resolved.get("manual_checks_required", [])],
            blocking_issues=[str(item) for item in resolved.get("blocking_issues", [])],
            brain_v2_score=candidate.brain_v2_score,
            confidence=candidate.confidence,
            data_quality=candidate.data_quality,
            rank=candidate.rank,
            risk_flags=candidate.risk_flags,
            missing_data=candidate.missing_data,
            alert_context=candidate.alert_context,
            triage_context={"bucket_names": candidate.bucket_names, "days_in_watchlist": candidate.days_in_watchlist, "times_in_top_25": candidate.times_in_top_25},
            outcome_context=candidate.outcome_context,
            news_catalyst_context=candidate.news_catalyst_context,
            provider_quality_context=candidate.provider_quality_context,
            source_paths=candidate.source_paths,
            manual_confirmation_required=True,
            no_trade_execution=True,
            no_broker_integration=True,
            disclaimer=SIGNAL_DISCLAIMER,
        )


def get_first_present(record: dict[str, Any], aliases: list[str]) -> tuple[Any, str | None]:
    brain = _dict(record.get("brain_v2"))
    signals = _dict(record.get("signals"))
    score_breakdown = _dict(record.get("score_breakdown"))
    for alias in aliases:
        if alias in record and record.get(alias) not in (None, ""):
            return record.get(alias), alias
        if alias in brain and brain.get(alias) not in (None, ""):
            return brain.get(alias), f"brain_v2.{alias}"
        if alias in signals and signals.get(alias) not in (None, ""):
            return signals.get(alias), f"signals.{alias}"
        if alias in score_breakdown and score_breakdown.get(alias) not in (None, ""):
            return score_breakdown.get(alias), f"score_breakdown.{alias}"
    return None, None


def normalize_ticker(ticker: Any) -> str:
    return str(ticker or "").strip().strip("\"'`").upper()


def extract_score(record: dict[str, Any]) -> float | None:
    value, _field = get_first_present(record, SCORE_ALIASES)
    return _number(value)


def extract_confidence(record: dict[str, Any]) -> float | None:
    value, _field = get_first_present(record, CONFIDENCE_ALIASES)
    return _number(value)


def extract_data_quality(record: dict[str, Any]) -> float | None:
    value, _field = get_first_present(record, DATA_QUALITY_ALIASES)
    return _number(value)


def extract_rank(record: dict[str, Any]) -> int | None:
    value, _field = get_first_present(record, RANK_ALIASES)
    return _int(value)


def extract_company_name(record: dict[str, Any]) -> str:
    value, _field = get_first_present(record, COMPANY_ALIASES)
    return str(value or "")


def extract_risk_flags(record: dict[str, Any]) -> list[str]:
    value, _field = get_first_present(record, RISK_ALIASES)
    return [str(item) for item in _listish(value)]


def extract_missing_data(record: dict[str, Any]) -> list[str]:
    value, _field = get_first_present(record, MISSING_ALIASES)
    return [str(item) for item in _listish(value)]


def merge_candidate_records(primary: dict[str, Any], secondary: dict[str, Any]) -> dict[str, Any]:
    merged = dict(primary)
    meta = _dict(merged.get("_signal_meta")).copy()
    secondary_meta = _dict(secondary.get("_signal_meta"))
    meta["source_found_in"] = _dedupe(_list(meta.get("source_found_in")) + _list(secondary_meta.get("source_found_in")))
    meta["sparse_sources_merged"] = _dedupe(_list(meta.get("sparse_sources_merged")) + _list(secondary_meta.get("sparse_sources_merged")))
    meta["source_paths"] = {**_dict(meta.get("source_paths")), **_dict(secondary_meta.get("source_paths"))}
    meta["field_sources"] = {**_dict(meta.get("field_sources"))}

    for key, value in secondary.items():
        if key == "_signal_meta" or value in (None, ""):
            continue
        if key not in merged or merged.get(key) in (None, "", [], {}):
            merged[key] = value
        elif isinstance(merged.get(key), list) or isinstance(value, list):
            merged[key] = _dedupe(_listish(merged.get(key)) + _listish(value))
        elif isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = _merge_dict_non_null(merged[key], value)

    _set_normalized_field(merged, "brain_v2_score", extract_score, meta, SCORE_ALIASES)
    _set_normalized_field(merged, "confidence", extract_confidence, meta, CONFIDENCE_ALIASES)
    _set_normalized_field(merged, "data_quality", extract_data_quality, meta, DATA_QUALITY_ALIASES)
    _set_normalized_field(merged, "rank", extract_rank, meta, RANK_ALIASES)
    if not merged.get("company_name"):
        company = extract_company_name(merged)
        if company:
            merged["company_name"] = company
    if not merged.get("risk_flags"):
        merged["risk_flags"] = extract_risk_flags(merged)
    if not merged.get("missing_data"):
        merged["missing_data"] = extract_missing_data(merged)

    merged["_signal_meta"] = meta
    return merged


def hydrate_sparse_candidate(ticker: str, candidate_index: dict[str, dict[str, Any]], sparse_record: dict[str, Any]) -> dict[str, Any] | None:
    normalized = normalize_ticker(ticker)
    base = candidate_index.get(normalized)
    if not base:
        return None
    return merge_candidate_records(base, sparse_record)


def _build_canonical_candidate_index(
    *,
    source_rows: list[tuple[str, Any, Any]],
    source_paths: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    index: dict[str, dict[str, Any]] = {}
    diagnostics: list[dict[str, Any]] = []
    for source_name, rows, source_path in source_rows:
        for position, item in enumerate(_rows(rows), start=1):
            ticker = normalize_ticker(item.get("ticker") or _dict(item.get("selection")).get("ticker"))
            if not ticker:
                continue
            prepared = _prepare_source_record(item, source_name, source_path, position)
            if ticker in index:
                index[ticker] = merge_candidate_records(index[ticker], prepared)
            elif source_name in PRIMARY_SOURCES or _has_usable_signal_input(prepared):
                index[ticker] = merge_candidate_records(prepared, {})
            else:
                diagnostics.append(_diagnostic_for_sparse_only(ticker, prepared, "sparse local source without usable score/confidence"))
    return index, diagnostics


def _prepare_source_record(item: dict[str, Any], source_name: str, source_path: Any, position: int) -> dict[str, Any]:
    record = dict(item)
    if not record.get("ticker"):
        record["ticker"] = _dict(record.get("selection")).get("ticker")
    record["ticker"] = normalize_ticker(record.get("ticker"))
    if not record.get("rank") and source_name in {"brain_v2_top_25", "top_25", "latest_report"}:
        record["rank"] = position
    is_sparse = source_name not in PRIMARY_SOURCES and not _has_usable_signal_input(record)
    record["_signal_meta"] = {
        "source_found_in": [source_name],
        "hydrated_from": source_name if source_name in PRIMARY_SOURCES else None,
        "sparse_sources_merged": [source_name] if is_sparse else [],
        "source_paths": {source_name: str(source_path or "")},
        "field_sources": {},
        "local_only_mode": LOCAL_ONLY_MODE,
        "provider_calls_made": 0,
    }
    _set_normalized_field(record, "brain_v2_score", extract_score, record["_signal_meta"], SCORE_ALIASES)
    _set_normalized_field(record, "confidence", extract_confidence, record["_signal_meta"], CONFIDENCE_ALIASES)
    _set_normalized_field(record, "data_quality", extract_data_quality, record["_signal_meta"], DATA_QUALITY_ALIASES)
    _set_normalized_field(record, "rank", extract_rank, record["_signal_meta"], RANK_ALIASES)
    if not record.get("company_name"):
        company = extract_company_name(record)
        if company:
            record["company_name"] = company
    risk_flags = extract_risk_flags(record)
    if risk_flags and not record.get("risk_flags"):
        record["risk_flags"] = risk_flags
    missing_data = extract_missing_data(record)
    if missing_data and not record.get("missing_data"):
        record["missing_data"] = missing_data
    return record


def _set_normalized_field(
    record: dict[str, Any],
    field_name: str,
    extractor: Any,
    meta: dict[str, Any],
    aliases: list[str],
) -> None:
    if record.get(field_name) not in (None, ""):
        return
    value = extractor(record)
    raw_value, source_field = get_first_present(record, aliases)
    if value is not None:
        record[field_name] = value
        if source_field:
            meta.setdefault("field_sources", {})[field_name] = source_field


def _has_usable_signal_input(record: dict[str, Any]) -> bool:
    return extract_score(record) is not None


def _latest_report_candidates(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    rows: list[dict[str, Any]] = []
    for key in ["brain_v2_top_25", "top_25", "candidates", "items"]:
        rows.extend([item for item in _rows(payload.get(key)) if isinstance(item, dict)])
    return rows


def _diagnostic_rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        return _rows(payload.get("candidates") or payload.get("diagnostics") or payload.get("items"))
    return _rows(payload)


def _rows(rows: Any) -> list[dict[str, Any]]:
    if isinstance(rows, list):
        return [item for item in rows if isinstance(item, dict)]
    if isinstance(rows, dict):
        nested = []
        for value in rows.values():
            if isinstance(value, list):
                nested.extend(item for item in value if isinstance(item, dict))
        return nested
    return []


def _flatten_mapping(mapping: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for value in mapping.values():
        if isinstance(value, list):
            rows.extend(item for item in value if isinstance(item, dict))
        elif isinstance(value, dict):
            rows.append(value)
    return rows


def _diagnostic_for_candidate(candidate: DirectionalSignalCandidate, record: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    supporting = _dict(record.get("supporting_fields"))
    meta = _dict(context.get("candidate_index", {}).get(candidate.ticker, {}).get("_signal_meta"))
    missing_critical = []
    if not candidate.ticker:
        missing_critical.append("ticker")
    if candidate.brain_v2_score is None:
        missing_critical.append("score")
    missing_noncritical = []
    if candidate.confidence is None:
        missing_noncritical.append("confidence")
    if candidate.data_quality is None:
        missing_noncritical.append("data_quality")
    if not candidate.news_catalyst_context.get("catalysts"):
        missing_noncritical.append("news_catalyst_context")
    if not candidate.outcome_context:
        missing_noncritical.append("outcome_context")
    return {
        "ticker": candidate.ticker,
        "normalized_ticker": candidate.ticker,
        "final_signal": record.get("signal"),
        "source_found_in": meta.get("source_found_in", []),
        "hydrated_from": meta.get("hydrated_from") or _first_primary_source(meta.get("source_found_in", [])),
        "score_found": candidate.brain_v2_score is not None,
        "score_field_used": _dict(meta.get("field_sources")).get("brain_v2_score"),
        "score_value": candidate.brain_v2_score,
        "confidence_found": candidate.confidence is not None,
        "confidence_field_used": _dict(meta.get("field_sources")).get("confidence"),
        "confidence_value": candidate.confidence,
        "data_quality_found": candidate.data_quality is not None,
        "data_quality_field_used": _dict(meta.get("field_sources")).get("data_quality"),
        "data_quality_value": candidate.data_quality,
        "missing_critical_fields": missing_critical,
        "missing_noncritical_fields": missing_noncritical,
        "sparse_sources_merged": meta.get("sparse_sources_merged", []),
        "data_blocked_reason": "; ".join(record.get("blocking_issues", [])) if record.get("signal") == "DATA_BLOCKED" else "",
        "candidate_record_complete": not missing_critical,
        "provider_calls_made": 0,
        "local_only_mode": LOCAL_ONLY_MODE,
        "notes": "hydrated from local output files; no live provider calls",
        "supporting_fields": supporting,
    }


def _diagnostic_for_sparse_only(ticker: str, record: dict[str, Any], reason: str) -> dict[str, Any]:
    meta = _dict(record.get("_signal_meta"))
    score, score_field = get_first_present(record, SCORE_ALIASES)
    confidence, confidence_field = get_first_present(record, CONFIDENCE_ALIASES)
    data_quality, data_quality_field = get_first_present(record, DATA_QUALITY_ALIASES)
    missing = []
    if not ticker:
        missing.append("ticker")
    if _number(score) is None:
        missing.append("score")
    if _number(confidence) is None:
        missing.append("confidence")
    return {
        "ticker": ticker,
        "normalized_ticker": normalize_ticker(ticker),
        "final_signal": "SPARSE_ONLY_NOT_CLASSIFIED",
        "source_found_in": meta.get("source_found_in", []),
        "hydrated_from": None,
        "score_found": _number(score) is not None,
        "score_field_used": score_field,
        "score_value": _number(score),
        "confidence_found": _number(confidence) is not None,
        "confidence_field_used": confidence_field,
        "confidence_value": _number(confidence),
        "data_quality_found": _number(data_quality) is not None,
        "data_quality_field_used": data_quality_field,
        "data_quality_value": _number(data_quality),
        "missing_critical_fields": missing,
        "missing_noncritical_fields": [],
        "sparse_sources_merged": meta.get("source_found_in", []),
        "data_blocked_reason": reason,
        "candidate_record_complete": False,
        "provider_calls_made": 0,
        "local_only_mode": LOCAL_ONLY_MODE,
        "notes": "sparse-only local record was kept in diagnostics instead of main directional table",
    }


def _first_primary_source(sources: Any) -> str | None:
    for source in _list(sources):
        if source in PRIMARY_SOURCES:
            return str(source)
    return None


def _merge_dict_non_null(primary: dict[str, Any], secondary: dict[str, Any]) -> dict[str, Any]:
    merged = dict(primary)
    for key, value in secondary.items():
        if value in (None, ""):
            continue
        if key not in merged or merged.get(key) in (None, "", [], {}):
            merged[key] = value
        elif isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = _merge_dict_non_null(merged[key], value)
        elif isinstance(merged.get(key), list) or isinstance(value, list):
            merged[key] = _dedupe(_listish(merged.get(key)) + _listish(value))
    return merged


def _read_json(path_value: str | Path | None, default: Any, warnings: list[str], label: str) -> Any:
    if not path_value:
        return default
    path = resolve_path(path_value)
    if not path.exists():
        warnings.append(f"missing optional directional signal input: {label}")
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        warnings.append(f"invalid directional signal input json: {label}")
        return default


def _diagnostics_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    rows = payload.get("candidates", payload.get("diagnostics", [])) if isinstance(payload, dict) else payload
    return _by_ticker(rows)


def _by_ticker(rows: Any) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        return output
    for item in rows:
        if isinstance(item, dict) and item.get("ticker"):
            output[normalize_ticker(item["ticker"])] = item
    return output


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
                output.setdefault(normalize_ticker(ticker), []).append(str(bucket_name))
    return output


def _bucket_items_by_ticker(buckets: Any) -> dict[str, list[dict[str, Any]]]:
    output: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(buckets, dict):
        return output
    for bucket_name, items in buckets.items():
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict) and item.get("ticker"):
                row = dict(item)
                row.setdefault("bucket_name", bucket_name)
                output.setdefault(normalize_ticker(item["ticker"]), []).append(row)
    return output


def _alerts_by_ticker(payload: Any) -> dict[str, list[dict[str, Any]]]:
    rows = payload.get("alerts", payload if isinstance(payload, list) else []) if isinstance(payload, dict) else payload
    output: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(rows, list):
        return output
    for item in rows:
        if isinstance(item, dict) and item.get("ticker"):
            output.setdefault(normalize_ticker(item["ticker"]), []).append(item)
    return output


def _outcomes_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    rows = payload.get("candidate_outcomes", payload.get("outcomes", [])) if isinstance(payload, dict) else payload
    output: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        return output
    for record in rows:
        if not isinstance(record, dict):
            continue
        outcome = record.get("outcome") if isinstance(record.get("outcome"), dict) else record
        ticker = outcome.get("ticker") or _dict(record.get("selection")).get("ticker")
        if ticker:
            output[normalize_ticker(ticker)] = outcome
    return output


def _catalysts_by_ticker(payload: Any) -> dict[str, list[dict[str, Any]]]:
    rows = payload.get("catalysts", payload if isinstance(payload, list) else []) if isinstance(payload, dict) else payload
    output: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(rows, list):
        return output
    for item in rows:
        if isinstance(item, dict) and item.get("ticker"):
            output.setdefault(normalize_ticker(item["ticker"]), []).append(item)
    return output


def _provider_quality_context(signals: dict[str, Any], provider_validation: dict[str, Any]) -> dict[str, Any]:
    conflicts = signals.get("provider_conflicts")
    conflict_count = len(conflicts) if isinstance(conflicts, list) else int(provider_validation.get("provider_conflict_count", 0) or 0)
    trimmed_signals = {
        key: signals.get(key)
        for key in [
            "latest_price",
            "provider_quality_score",
            "provider_quality_band",
            "price_above_50dma",
            "price_above_200dma",
            "relative_volume_30d",
            "market_cap",
            "primary_provider",
        ]
        if key in signals
    }
    return {
        "signals": trimmed_signals,
        "provider_validation_status": provider_validation.get("validation_status") or provider_validation.get("status"),
        "provider_conflicts": conflicts if isinstance(conflicts, list) else [],
        "provider_conflict_count": conflict_count,
        "provider_quality_score": signals.get("provider_quality_score"),
        "provider_quality_band": signals.get("provider_quality_band"),
        "missing_fundamentals_count": provider_validation.get("missing_fundamentals_count"),
        "low_quality_count": provider_validation.get("low_quality_count"),
    }


def _derived_buckets(record: dict[str, Any], brain: dict[str, Any], flags: dict[str, Any]) -> list[str]:
    buckets: list[str] = []
    if record.get("new_entrant") or brain.get("new_entrant"):
        buckets.append("new_entrants")
    if record.get("score_gainer") or brain.get("score_gainer") or _number(brain.get("brain_score_change", brain.get("score_change"))) and _number(brain.get("brain_score_change", brain.get("score_change"))) > 0:
        buckets.append("rising_candidates")
    breakout = _dict(flags.get("breakout"))
    if breakout.get("fresh_breakout_candidate") or breakout.get("strong_breakout_candidate"):
        buckets.append("breakout_watch")
    volume = _dict(flags.get("volume"))
    if volume.get("relative_volume_high") or volume.get("relative_volume_extreme"):
        buckets.append("volume_surge_watch")
    earnings = _dict(flags.get("earnings"))
    if earnings.get("upcoming_earnings_within_14d"):
        buckets.append("upcoming_earnings_watch")
    catalyst = _dict(flags.get("catalyst"))
    if catalyst.get("recent_news_available") or catalyst.get("positive_catalyst_detected"):
        buckets.append("catalyst_watch")
    return buckets


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _listish(value: Any) -> list[Any]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple) or isinstance(value, set):
        return list(value)
    return [value]


def _number(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _lagged_outcome(outcomes: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    as_of = record.get("as_of") or record.get("selection_date") or record.get("report_date") or record.get("generated_at")
    return lag_outcome_context(outcomes if isinstance(outcomes, dict) else {}, as_of=as_of)


def _frozen_backtest(summary: dict[str, Any], ticker: str, record: dict[str, Any]) -> dict[str, Any]:
    as_of = record.get("as_of") or record.get("selection_date") or record.get("report_date") or record.get("generated_at")
    vintage = record.get("vintage") or record.get("selection_date") or as_of
    return freeze_backtest_summary(summary if isinstance(summary, dict) else {}, ticker=ticker, as_of=as_of, vintage=str(vintage or ""))


def _dedupe(items: list[Any]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item)
        if text and text not in seen:
            seen.add(text)
            output.append(text)
    return output
