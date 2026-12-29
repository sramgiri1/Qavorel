"""Sector balancing for Core 50 selection."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .core_watchlist_types import CoreWatchlistRecord, SectorBalanceResult


def balance_sectors(records: list[CoreWatchlistRecord], config: dict[str, Any]) -> SectorBalanceResult:
    settings = config.get("sector_balancing", {}) if isinstance(config.get("sector_balancing"), dict) else {}
    target = int(config.get("target_count", 50))
    max_per_sector = int(settings.get("max_per_sector", 8))
    min_per_sector = int(settings.get("min_per_sector", 2))
    from projects.alphahunter.nightly.ranking import score_rank_key

    sorted_records = sorted(records, key=lambda row: score_rank_key(row.core_watchlist_score, row.ticker))
    selected: list[CoreWatchlistRecord] = []
    rejected: list[str] = []
    counts: Counter[str] = Counter()
    sectors = list(dict.fromkeys(row.sector for row in sorted_records if row.sector))
    for sector in sectors:
        sector_rows = [row for row in sorted_records if row.sector == sector]
        for row in sector_rows[:min_per_sector]:
            if row not in selected and len(selected) < target:
                selected.append(row)
                counts[row.sector] += 1
    for row in sorted_records:
        if row in selected:
            continue
        if len(selected) >= target:
            break
        if counts[row.sector] >= max_per_sector:
            rejected.append(row.ticker)
            continue
        selected.append(row)
        counts[row.sector] += 1
    gaps = {sector: max(0, min_per_sector - counts.get(sector, 0)) for sector in sectors if counts.get(sector, 0) < min_per_sector}
    return SectorBalanceResult(selected_tickers=[row.ticker for row in selected], sector_counts=dict(counts), rejected_due_to_sector_cap=rejected, sector_gaps=gaps)
