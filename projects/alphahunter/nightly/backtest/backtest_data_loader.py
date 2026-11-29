"""Load local AlphaHunter history for lightweight backtests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .backtest_types import BacktestCandidate


def load_backtest_candidates(config: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    candidates: list[BacktestCandidate] = []
    review_priorities = _load_review_priorities(config)
    outcome_records = _read_json(config.get("input_files", {}).get("candidate_outcomes_json"), [])
    if isinstance(outcome_records, list):
        for record in outcome_records:
            candidate = _candidate_from_outcome_record(record, review_priorities, config)
            if candidate:
                candidates.append(candidate)
    history_candidates = _load_history_candidates(config, review_priorities)
    existing = {(candidate.ticker, candidate.selection_date): candidate for candidate in candidates}
    for candidate in history_candidates:
        key = (candidate.ticker, candidate.selection_date)
        if key not in existing:
            candidates.append(candidate)
            existing[key] = candidate
        else:
            _merge_selection_context(existing[key], candidate)
    if not candidates:
        warnings.append("limited_history:no_backtest_candidates_loaded")
    return [_candidate.to_dict() for _candidate in _dedupe(candidates)], warnings


def _candidate_from_outcome_record(record: dict[str, Any], review_priorities: dict[str, float], config: dict[str, Any]) -> BacktestCandidate | None:
    selection = record.get("selection") or record
    outcome = record.get("outcome") or {}
    ticker = selection.get("ticker")
    selection_date = selection.get("selection_date")
    if not ticker or not selection_date:
        return None
    return BacktestCandidate(
        ticker=ticker,
        company_name=selection.get("company_name") or ticker,
        selection_date=selection_date,
        selection_rank=int(selection.get("selection_rank") or 9999),
        brain_v2_score=_number(selection.get("brain_v2_score")),
        base_score=_number(selection.get("base_score")),
        confidence=_number(selection.get("confidence")),
        data_quality=_quality_score(selection.get("provider_quality_band")),
        quality_status=selection.get("quality_status") or outcome.get("original_quality_status") or "unknown",
        sector=selection.get("sector"),
        industry=selection.get("industry"),
        tailwind_category=selection.get("tailwind_category") or "none_or_unknown",
        risk_flags=list(selection.get("risk_flags") or []),
        missing_data=list(selection.get("missing_data") or []),
        price_above_200dma=_bool(selection.get("price_above_200dma")),
        breakout_flag=_flag(selection, "breakout"),
        volume_surge_flag=_flag(selection, "volume_surge"),
        new_entrant_flag=_flag(selection, "new_entrant"),
        review_queue_priority=review_priorities.get(ticker),
        selection_price=_number(selection.get("selection_price")),
        selection_price_date=selection.get("selection_price_date") or selection_date,
        source_paths={"candidate_outcomes_json": config.get("input_files", {}).get("candidate_outcomes_json", "")},
        outcome_context=outcome,
    )


def _load_history_candidates(config: dict[str, Any], review_priorities: dict[str, float]) -> list[BacktestCandidate]:
    history_dir_value = config.get("input_files", {}).get("scanner_history_dir")
    if not history_dir_value:
        return []
    history_dir = resolve_path(history_dir_value)
    if not history_dir.exists():
        return []
    candidates: list[BacktestCandidate] = []
    for path in sorted(history_dir.glob("*_scanner_results.json")):
        payload = _read_json(path, {})
        generated_at = payload.get("generated_at") if isinstance(payload, dict) else None
        selection_date = str(generated_at or path.name[:10])[:10]
        rows = payload.get("candidates", []) if isinstance(payload, dict) else []
        for index, row in enumerate(rows, start=1):
            candidate = _candidate_from_scanner_row(row, selection_date, index, path, review_priorities)
            if candidate:
                candidates.append(candidate)
    return candidates


def _candidate_from_scanner_row(row: dict[str, Any], selection_date: str, fallback_rank: int, path: Path, review_priorities: dict[str, float]) -> BacktestCandidate | None:
    ticker = row.get("ticker")
    if not ticker:
        return None
    brain = row.get("brain_v2") or {}
    signals = row.get("signals") or {}
    flags = brain.get("flags") or {}
    return BacktestCandidate(
        ticker=ticker,
        company_name=row.get("company_name") or ticker,
        selection_date=selection_date,
        selection_rank=int(brain.get("brain_v2_rank") or brain.get("current_rank") or fallback_rank),
        brain_v2_score=_number(brain.get("brain_v2_score") or row.get("score")),
        base_score=_number(row.get("score")),
        confidence=_number(row.get("confidence") or brain.get("confidence")),
        data_quality=_number(signals.get("provider_quality_score")),
        quality_status=row.get("quality_status") or "unknown",
        sector=signals.get("sector"),
        industry=signals.get("industry"),
        tailwind_category=(row.get("tailwind") or {}).get("category", "none_or_unknown"),
        risk_flags=list(row.get("risk_flags") or []),
        missing_data=list(row.get("missing_data") or []),
        price_above_200dma=_bool(signals.get("price_above_200dma")),
        breakout_flag=bool((flags.get("breakout") or {}).get("fresh_breakout_candidate") or (flags.get("breakout") or {}).get("strong_breakout_candidate")),
        volume_surge_flag=bool((flags.get("volume") or {}).get("relative_volume_high") or (flags.get("volume") or {}).get("relative_volume_extreme")),
        new_entrant_flag=bool(brain.get("new_entrant")),
        review_queue_priority=review_priorities.get(ticker),
        selection_price=_number(signals.get("latest_price")),
        selection_price_date=signals.get("latest_price_date") or selection_date,
        source_paths={"scanner_history": str(path)},
        outcome_context={},
    )


def _load_review_priorities(config: dict[str, Any]) -> dict[str, float]:
    rows = _read_json(config.get("input_files", {}).get("triage_review_queue_json"), [])
    if not isinstance(rows, list):
        return {}
    return {row.get("ticker"): _number(row.get("priority_score")) or 0.0 for row in rows if row.get("ticker")}


def _dedupe(candidates: list[BacktestCandidate]) -> list[BacktestCandidate]:
    seen: set[tuple[str, str]] = set()
    output: list[BacktestCandidate] = []
    for candidate in sorted(candidates, key=lambda item: (item.selection_date, item.selection_rank, item.ticker)):
        key = (candidate.ticker, candidate.selection_date)
        if key in seen:
            continue
        seen.add(key)
        output.append(candidate)
    return output


def _merge_selection_context(target: BacktestCandidate, source: BacktestCandidate) -> None:
    if target.price_above_200dma is None:
        target.price_above_200dma = source.price_above_200dma
    target.breakout_flag = target.breakout_flag or source.breakout_flag
    target.volume_surge_flag = target.volume_surge_flag or source.volume_surge_flag
    target.new_entrant_flag = target.new_entrant_flag or source.new_entrant_flag
    if target.data_quality is None:
        target.data_quality = source.data_quality
    if target.sector is None:
        target.sector = source.sector
    if target.industry is None:
        target.industry = source.industry
    target.source_paths.update(source.source_paths)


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


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _flag(payload: dict[str, Any], name: str) -> bool:
    if bool(payload.get(f"{name}_flag")) or bool(payload.get(f"{name}_candidate")):
        return True
    return bool(payload.get(name))


def _quality_score(band: str | None) -> float | None:
    return {"high": 0.9, "medium": 0.7, "low": 0.45, "very_low": 0.2}.get(str(band or "").lower())
