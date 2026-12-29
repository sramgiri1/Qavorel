"""Apply Finnhub quotes to paper-trading candidates."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from projects.alphahunter.trading.finnhub_paper_config import load_finnhub_paper_config
from projects.alphahunter.trading.finnhub_quote_client import fetch_finnhub_quotes, quote_blockers
from projects.alphahunter.trading.sandbox_paper_pipeline import (
    _recompute_readiness_after_refresh,
    _repair_plan_after_quote_refresh,
)

QuoteFetcher = Callable[[list[str]], dict[str, dict[str, Any]]]


def apply_finnhub_quote_validation(
    candidates: list[dict[str, Any]],
    config: dict[str, Any] | None = None,
    *,
    quote_fetcher: QuoteFetcher | None = None,
    now: datetime | None = None,
) -> None:
    paper = load_finnhub_paper_config(config or {})
    max_age = float(paper.get("max_quote_age_seconds") or 60)
    rows = [item.get("row") for item in candidates if isinstance(item.get("row"), dict)]
    symbols = [str(row.get("ticker") or "").upper() for row in rows if row.get("ticker")]
    fetcher = quote_fetcher or (lambda symbols: fetch_finnhub_quotes(symbols, now=now, max_age_seconds=max_age))
    snapshots = fetcher(symbols)
    for row in rows:
        ticker = str(row.get("ticker") or "").upper()
        row["quote_validation_required"] = True
        row["require_realtime_quotes"] = False
        row["readiness_before_refresh"] = row.get("readiness_badge") or row.get("plan_status")
        row.setdefault("plan_source", row.get("plan_source") or "saved")
        quote = snapshots.get(ticker) or {}
        if "blockers" in quote:
            blockers = list(quote.get("blockers") or [])
        else:
            blockers = quote_blockers(quote, now=now, max_age_seconds=max_age)
        last_price = quote.get("last_price")
        row.update(
            {
                "quote_provider": "finnhub",
                "quote_realtime_status": "finnhub",
                "quote_fetched_at": quote.get("fetched_at"),
                "quote_timestamp": quote.get("quote_timestamp"),
                "final_quote_price": last_price,
                "final_quote_provider": "finnhub",
                "final_quote_status": "finnhub",
                "final_quote_fetched_at": quote.get("fetched_at"),
                "final_quote_timestamp": quote.get("quote_timestamp"),
                "quote_age_seconds": quote.get("quote_age_seconds"),
                "max_quote_age_seconds": max_age,
                "quote_bid": None,
                "quote_ask": None,
            }
        )
        if last_price not in {None, ""}:
            row["current_price"] = last_price
        if blockers:
            status = "unavailable"
            if "stale_quote" in blockers:
                status = "stale"
            elif "zero_or_negative_quote" in blockers or "missing_quote" in blockers:
                status = "unavailable"
            row["quote_validation_status"] = status
            row["quote_freshness_status"] = "stale" if "stale_quote" in blockers else "unknown"
            row["quote_blockers"] = blockers
            continue
        row["quote_validation_status"] = "passed"
        row["quote_freshness_status"] = "fresh"
        row["quote_blockers"] = []
        _recompute_readiness_after_refresh(row)
        _repair_plan_after_quote_refresh(row, config or {})
