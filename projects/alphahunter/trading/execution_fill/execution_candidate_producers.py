"""Candidate producers for deep execution-fill search."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_BATCH_SIZE = 25


@dataclass
class ExecutionCandidateSeed:
    ticker: str
    company_name: str = ""
    source_pool: str = "unknown"
    source_type: str = "unknown"
    source_rank: int | None = None
    source_score: float | None = None
    source_reason: str | None = None
    source_batch_id: str | None = None
    source_batch_index: int | None = None
    universe_name: str | None = None
    requires_setup_rebuild: bool = False
    requires_news_check: bool = True
    requires_quote_refresh: bool = True
    seed_metadata: dict[str, Any] = field(default_factory=dict)
    row: dict[str, Any] = field(default_factory=dict)

    def to_candidate(self, *, producer_name: str, source_section: str) -> dict[str, Any]:
        row = dict(self.row)
        if self.ticker and not row.get("ticker"):
            row["ticker"] = self.ticker
        if self.company_name and not row.get("company_name"):
            row["company_name"] = self.company_name
        return {
            "producer_name": producer_name,
            "source_section": source_section,
            "source_pool": self.source_pool,
            "source_type": self.source_type,
            "source_rank": self.source_rank,
            "source_score": self.source_score,
            "source_reason": self.source_reason,
            "source_batch_id": self.source_batch_id,
            "source_batch_index": self.source_batch_index,
            "universe_name": self.universe_name,
            "requires_setup_rebuild": self.requires_setup_rebuild,
            "requires_news_check": self.requires_news_check,
            "requires_quote_refresh": self.requires_quote_refresh,
            "seed_metadata": dict(self.seed_metadata),
            "row": row,
        }


class ExecutionCandidateProducer:
    name: str
    source_pool: str
    source_type: str
    supports_live_first: bool = True
    supports_cache_first: bool = True
    supports_latest_only: bool = False

    def has_more(self) -> bool:
        raise NotImplementedError

    def next_batch(self, batch_size: int) -> list[dict[str, Any]]:
        raise NotImplementedError

    def mark_exhausted(self, reason: str) -> None:
        self.exhausted = True
        self.exhaustion_reason = reason

    def to_stats(self) -> dict[str, Any]:
        raise NotImplementedError


@dataclass
class ListExecutionCandidateProducer(ExecutionCandidateProducer):
    name: str
    source_pool: str
    source_type: str
    source_section: str
    rows: list[dict[str, Any]]
    supports_live_first: bool = True
    supports_cache_first: bool = True
    supports_latest_only: bool = False
    skipped: bool = False
    skip_reason: str | None = None
    exhausted: bool = False
    exhaustion_reason: str | None = None
    started: bool = False
    batches_requested: int = 0
    seeds_loaded: int = 0
    seeds_attempted: int = 0
    seeds_rejected_before_validation: int = 0
    tickets_built: int = 0
    provider_calls_used: int = 0
    quote_calls_used: int = 0
    ohlcv_calls_used: int = 0
    news_calls_used: int = 0
    _cursor: int = 0

    def has_more(self) -> bool:
        return not self.skipped and self._cursor < len(self.rows)

    def next_batch(self, batch_size: int) -> list[dict[str, Any]]:
        self.started = True
        self.batches_requested += 1
        stop = min(len(self.rows), self._cursor + max(1, int(batch_size or DEFAULT_BATCH_SIZE)))
        batch = [self._normalize(row, index) for index, row in enumerate(self.rows[self._cursor : stop], start=self._cursor + 1)]
        self._cursor = stop
        self.seeds_loaded += len(batch)
        if self._cursor >= len(self.rows):
            self.mark_exhausted("all_seed_rows_loaded")
        return batch

    def _normalize(self, row: dict[str, Any], index: int) -> dict[str, Any]:
        item = _candidate_from_row(
            row,
            source_pool=self.source_pool,
            source_type=self.source_type,
            source_rank=index,
            source_section=self.source_section,
            producer_name=self.name,
        )
        if not item.get("producer_name"):
            item["producer_name"] = self.name
        return item

    def to_stats(self) -> dict[str, Any]:
        return {
            "producer_name": self.name,
            "source_pool": self.source_pool,
            "source_type": self.source_type,
            "started": self.started,
            "exhausted": bool(self.exhausted or self._cursor >= len(self.rows)),
            "skipped": self.skipped,
            "skip_reason": self.skip_reason,
            "batches_requested": self.batches_requested,
            "seeds_available": len(self.rows),
            "seeds_loaded": self.seeds_loaded,
            "seeds_attempted": self.seeds_attempted,
            "seeds_rejected_before_validation": self.seeds_rejected_before_validation,
            "tickets_built": self.tickets_built,
            "exhaustion_reason": self.exhaustion_reason or ("all_seed_rows_loaded" if self._cursor >= len(self.rows) else None),
            "provider_calls_used": self.provider_calls_used,
            "quote_calls_used": self.quote_calls_used,
            "ohlcv_calls_used": self.ohlcv_calls_used,
            "news_calls_used": self.news_calls_used,
        }


@dataclass
class JsonExecutionCandidateProducer(ListExecutionCandidateProducer):
    path: Path | None = None
    list_keys: tuple[str, ...] = ()

    @classmethod
    def from_file(
        cls,
        *,
        name: str,
        path: str | Path,
        list_keys: tuple[str, ...],
        source_pool: str,
        source_type: str,
        source_section: str,
        supports_latest_only: bool = False,
    ) -> "JsonExecutionCandidateProducer":
        source = Path(path)
        rows = _rows_from_json(source, list_keys)
        producer = cls(
            name=name,
            path=source,
            list_keys=list_keys,
            source_pool=source_pool,
            source_type=source_type,
            source_section=source_section,
            rows=rows,
            supports_latest_only=supports_latest_only,
        )
        if not source.exists():
            producer.skipped = True
            producer.skip_reason = f"source_file_missing:{source}"
            producer.exhausted = True
            producer.exhaustion_reason = producer.skip_reason
        elif not rows:
            producer.exhausted = True
            producer.exhaustion_reason = "source_file_empty"
        return producer

    def to_stats(self) -> dict[str, Any]:
        payload = super().to_stats()
        payload["path"] = str(self.path) if self.path else None
        payload["list_keys"] = list(self.list_keys)
        return payload


def build_default_candidate_producers(
    static_candidates: list[dict[str, Any]],
    *,
    selection_mode: str = "live-first",
    selected_sections: set[str] | list[str] | str | None = None,
    allow_unscored_fallback_pools: bool = False,
) -> list[ExecutionCandidateProducer]:
    """Return producer order for the current selection mode."""

    if selection_mode == "latest-only":
        producers = _latest_only_producers(static_candidates)
        allow_unscored_fallback_pools = True
    elif selection_mode == "cache-first":
        producers = _cache_first_producers(static_candidates)
    else:
        producers = _live_first_producers(static_candidates)
    return _filter_producers(producers, selected_sections=selected_sections, allow_unscored_fallback_pools=allow_unscored_fallback_pools)


def _live_first_producers(static_candidates: list[dict[str, Any]]) -> list[ExecutionCandidateProducer]:
    return [
        _static_producer(static_candidates, name="artifact_ready_now_candidates", source_pool="artifact_ready_now_candidates", source_type="artifact_ready_now_candidates"),
        _json("fresh_quote_refreshed_setup", "projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks.json", ("top5", "ranked_candidates"), "fresh_quote_refreshed_setup", "live_quote_refreshed_setup", "S&P 500 Ready Setup"),
        _json("fresh_emerging_ranked", "projects/alphahunter/output/nightly/emerging_leaders/latest_emerging_leaders.json", ("emerging_leaders", "ranked_candidates"), "fresh_emerging_ranked", "fresh_emerging_ranked", "Emerging Ready Entry"),
        _json("full_sp500_quote_refreshed_setup_expanded", "projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks.json", ("ranked_candidates", "gate_diagnostics", "pending_candidates"), "full_sp500_quote_refreshed_setup_expanded", "live_quote_refreshed_setup_expanded", "Expanded S&P 500 Setup"),
        _json("live_ohlcv_rebuilt_setup", "projects/alphahunter/output/nightly/research_plans/latest_research_plans.json", ("cards",), "live_ohlcv_rebuilt_setup", "live_ohlcv_rebuilt_setup", "OHLCV Rebuilt Setup"),
        _json("repaired_research_plan", "projects/alphahunter/output/nightly/research_plans/latest_research_plans.json", ("cards",), "repaired_research_plan", "repaired_research_plan", "Market Ready Setup"),
        _json("fresh_technical_composite", "projects/alphahunter/output/nightly/technical_indicators/latest_technical_signals.json", ("composites", "signals"), "fresh_technical_composite", "fresh_technical_composite", "Technical Composite"),
        _json("live_quote_computed_mover", "projects/alphahunter/output/nightly/sp500_movers/latest_sp500_movers.json", ("movers",), "live_quote_computed_mover", "live_quote_computed_mover", "S&P 500 Mover"),
        _json("full_sp500_quote_computed_mover_expanded", "projects/alphahunter/output/nightly/universe/enriched_candidates.json", ("candidates", "records", "universe", "enriched_candidates"), "full_sp500_quote_computed_mover_expanded", "live_quote_computed_mover_expanded", "Expanded S&P 500 Mover"),
        _json("full_sp500_ohlcv_rebuilt_setup_expanded", "projects/alphahunter/output/nightly/requested_count_fill/latest_fill_diagnostics.json", ("diagnostics",), "full_sp500_ohlcv_rebuilt_setup_expanded", "live_ohlcv_rebuilt_setup_expanded", "Expanded OHLCV Setup"),
        _json("research_plan_repair_expanded", "projects/alphahunter/output/nightly/requested_count_fill/latest_fill_diagnostics.json", ("diagnostics",), "research_plan_repair_expanded", "research_plan_repair_expanded", "Expanded Research Plan Repair"),
        _json("technical_composite_expanded", "projects/alphahunter/output/nightly/requested_count_fill/latest_fill_diagnostics.json", ("diagnostics",), "technical_composite_expanded", "technical_composite_expanded", "Expanded Technical Composite"),
        _json("live_market_gainers_json", "projects/alphahunter/output/nightly/live_gainers/latest_market_gainers.json", ("market_gainers", "gainers", "ranked"), "live_market_gainers_json", "live_market_gainers", "Live Market Gainer"),
        _json("broad_market_gainers_expanded", "projects/alphahunter/output/nightly/live_gainers/etrade_computed_market_gainers.json", ("market_gainers", "gainers", "ranked"), "broad_market_gainers_expanded", "broad_market_gainers", "Expanded Market Gainer"),
        _json("emerging_diagnostics_expanded", "projects/alphahunter/output/nightly/emerging_leaders/emerging_leader_diagnostics.json", ("diagnostics",), "emerging_diagnostics_expanded", "emerging_diagnostics_expanded", "Expanded Emerging Diagnostic"),
        _json("core_watchlist", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json", ("selected",), "core_watchlist", "core_watchlist", "Core Watchlist"),
        _json("core_watchlist_expanded", "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json", ("records",), "core_watchlist_expanded", "core_watchlist_expanded", "Expanded Core Watchlist"),
        _json("latest_artifact_only", "projects/alphahunter/output/nightly/top_25.json", ("",), "latest_artifact_only", "latest_artifact_only", "Latest Artifact"),
        _static_producer(_current_email_candidates(static_candidates), name="current_email_section_last_resort", source_pool="current_email_section", source_type="current_email_section", source_section="Previous Email Fallback"),
    ]


def _cache_first_producers(static_candidates: list[dict[str, Any]]) -> list[ExecutionCandidateProducer]:
    producers = _live_first_producers(static_candidates)
    order = {
        "artifact_ready_now_candidates": 0,
        "fresh_quote_refreshed_setup": 1,
        "fresh_emerging_ranked": 2,
        "repaired_research_plan": 3,
        "live_quote_computed_mover": 4,
        "core_watchlist": 5,
        "latest_artifact_only": 6,
        "current_email_section_last_resort": 99,
    }
    return sorted(producers, key=lambda item: order.get(item.name, 50))


def _filter_producers(
    producers: list[ExecutionCandidateProducer],
    *,
    selected_sections: set[str] | list[str] | str | None,
    allow_unscored_fallback_pools: bool,
) -> list[ExecutionCandidateProducer]:
    from .execution_candidate_loader import normalize_section_groups, pool_allowed_for_sections

    section_set = None if selected_sections is None else normalize_section_groups(selected_sections)
    kept: list[ExecutionCandidateProducer] = []
    for producer in producers:
        pool = str(getattr(producer, "source_pool", "") or "")
        if pool_allowed_for_sections(pool, section_set, allow_unscored_fallback_pools=allow_unscored_fallback_pools):
            kept.append(producer)
            continue
        producer.skipped = True
        producer.skip_reason = "section_or_unscored_pool_not_requested"
        producer.exhausted = True
        producer.exhaustion_reason = producer.skip_reason
    return kept


def _latest_only_producers(static_candidates: list[dict[str, Any]]) -> list[ExecutionCandidateProducer]:
    return [
        _static_producer(static_candidates, name="artifact_ready_now_candidates", source_pool="artifact_ready_now_candidates", source_type="latest_artifact_only", supports_latest_only=True),
        _json("latest_artifact_only", "projects/alphahunter/output/nightly/top_25.json", ("",), "latest_artifact_only", "latest_artifact_only", "Latest Artifact", supports_latest_only=True),
        _static_producer(_current_email_candidates(static_candidates), name="current_email_section_last_resort", source_pool="current_email_section", source_type="current_email_section", source_section="Previous Email Fallback", supports_latest_only=True),
    ]


def producer_order_names(producers: list[ExecutionCandidateProducer]) -> list[str]:
    return [producer.name for producer in producers]


def _static_producer(
    static_candidates: list[dict[str, Any]],
    *,
    name: str,
    source_pool: str,
    source_type: str,
    source_section: str = "Artifact Ready Now",
    supports_latest_only: bool = False,
) -> ListExecutionCandidateProducer:
    rows: list[dict[str, Any]] = []
    for index, candidate in enumerate(static_candidates, start=1):
        row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
        if not row:
            continue
        rows.append(
            {
                **row,
                "_source_section": candidate.get("source_section") or source_section,
                "_source_pool": candidate.get("source_pool") or source_pool,
                "_source_type": candidate.get("source_type") or source_type,
                "_source_rank": candidate.get("source_rank") or index,
                "_producer_name": name,
            }
        )
    return ListExecutionCandidateProducer(
        name=name,
        source_pool=source_pool,
        source_type=source_type,
        source_section=source_section,
        rows=rows,
        supports_latest_only=supports_latest_only,
    )


def _current_email_candidates(static_candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        candidate
        for candidate in static_candidates
        if str(candidate.get("source_pool") or "") in {"current_email_section", "previous_email_fallback"}
    ]


def _json(
    name: str,
    path: str,
    list_keys: tuple[str, ...],
    source_pool: str,
    source_type: str,
    source_section: str,
    *,
    supports_latest_only: bool = False,
) -> JsonExecutionCandidateProducer:
    return JsonExecutionCandidateProducer.from_file(
        name=name,
        path=path,
        list_keys=list_keys,
        source_pool=source_pool,
        source_type=source_type,
        source_section=source_section,
        supports_latest_only=supports_latest_only,
    )


def _rows_from_json(path: Path, list_keys: tuple[str, ...]) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(payload, list):
        return [dict(item) for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    rows: list[dict[str, Any]] = []
    for key in list_keys:
        if key == "":
            value = payload
        else:
            value = payload.get(key)
        if isinstance(value, list):
            rows.extend(dict(item) for item in value if isinstance(item, dict))
        elif isinstance(value, dict):
            rows.extend(dict(item) for item in value.values() if isinstance(item, dict))
    return rows


def _candidate_from_row(
    row: dict[str, Any],
    *,
    source_pool: str,
    source_type: str,
    source_rank: int,
    source_section: str,
    producer_name: str,
) -> dict[str, Any]:
    item = dict(row)
    item.pop("_producer_name", None)
    ticker = str(item.get("ticker") or item.get("symbol") or "").upper().strip()
    if not ticker and isinstance(item.get("candidate"), dict):
        ticker = str(item["candidate"].get("ticker") or item["candidate"].get("symbol") or "").upper().strip()
        merged = dict(item["candidate"])
        merged.update({key: value for key, value in item.items() if key != "candidate"})
        item = merged
    if item.get("latest_price") is not None and item.get("current_price") is None:
        item["current_price"] = item.get("latest_price")
    if item.get("price") is not None and item.get("current_price") is None:
        item["current_price"] = item.get("price")
    item["ticker"] = ticker
    seed = ExecutionCandidateSeed(
        ticker=ticker,
        company_name=str(item.get("company_name") or item.get("name") or ""),
        source_pool=str(row.get("_source_pool") or source_pool),
        source_type=str(row.get("_source_type") or source_type),
        source_rank=int(row.get("_source_rank") or source_rank),
        source_score=_number(item.get("final_selection_score") or item.get("score") or item.get("mover_score") or item.get("emerging_score") or item.get("technical_composite_score")),
        source_reason=str(item.get("selection_reason") or item.get("source_reason") or item.get("rejected_reason") or ""),
        source_batch_id=producer_name,
        source_batch_index=source_rank,
        universe_name=str(item.get("universe_name") or item.get("source_universe") or ""),
        requires_setup_rebuild=source_type.endswith("expanded") or "rebuild" in source_type,
        requires_news_check=True,
        requires_quote_refresh=True,
        seed_metadata={"raw_source_path": str(row.get("_source_path") or "")},
        row=item,
    )
    return seed.to_candidate(producer_name=producer_name, source_section=str(row.get("_source_section") or source_section))


def _number(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None

