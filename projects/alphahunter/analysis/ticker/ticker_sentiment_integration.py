"""Market and sector sentiment for ticker analysis."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.nightly.sentiment.sentiment_integration import SentimentRuntime


def attach_ticker_sentiment(row: dict[str, Any], *, run_id: str, config: dict[str, Any]) -> dict[str, Any]:
    runtime = SentimentRuntime(run_id=run_id, config=config)
    evidence = runtime.attach(row, execution_mode="research")
    paths = runtime.write_outputs([row])
    return {
        "evidence": evidence.to_dict(),
        "market_sentiment": runtime.market().to_dict(),
        "sector_sentiment": runtime.sector_snapshots.get(str(row.get("sector_name") or row.get("sector") or "Unknown"), None).to_dict()
        if runtime.sector_snapshots.get(str(row.get("sector_name") or row.get("sector") or "Unknown"), None)
        else {},
        "output_paths": paths,
    }

