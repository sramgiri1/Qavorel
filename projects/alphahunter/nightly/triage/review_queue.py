"""Build the M7 review queue."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .priority_scoring import severity_for_bucket
from .triage_types import ReviewQueueItem


def build_review_queue(buckets: dict[str, list[dict[str, Any]]], max_items: int = 25) -> list[dict[str, Any]]:
    by_ticker: dict[str, dict[str, Any]] = {}
    bucket_names: dict[str, list[str]] = {}
    for bucket, items in buckets.items():
        for item in items:
            ticker = item["ticker"]
            if ticker not in by_ticker or item["priority_score"] > by_ticker[ticker]["priority_score"]:
                by_ticker[ticker] = item
            bucket_names.setdefault(ticker, []).append(bucket)
    queue = []
    created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for ticker, item in by_ticker.items():
        names = sorted(set(bucket_names[ticker]))
        queue_item = ReviewQueueItem(
            review_id=f"{ticker}_{created_at[:10]}",
            ticker=ticker,
            company_name=item.get("company_name") or ticker,
            reason=item.get("reason", "Review candidate context."),
            severity=severity_for_bucket(names),
            bucket_names=names,
            priority_score=item.get("priority_score", 0),
            risk_flags=item.get("risk_flags", []),
            missing_data=item.get("missing_data", []),
            outcome_context=item.get("outcome_context", {}),
            created_at=created_at,
        )
        queue.append(queue_item.to_dict())
    return sorted(queue, key=lambda row: row["priority_score"], reverse=True)[:max_items]
