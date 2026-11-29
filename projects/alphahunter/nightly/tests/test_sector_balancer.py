from projects.alphahunter.nightly.core_watchlist.core_watchlist_types import CoreWatchlistRecord
from projects.alphahunter.nightly.core_watchlist.sector_balancer import balance_sectors


def _record(ticker, sector, score):
    return CoreWatchlistRecord(ticker, ticker, sector, "", True, "test", None, None, None, None, None, score, score, score, score, score, score)


def test_sector_balancer_enforces_max_and_fills_slots():
    records = [_record(f"T{i}", "Tech", 100 - i) for i in range(5)] + [_record("H1", "Health Care", 70)]
    result = balance_sectors(records, {"target_count": 4, "sector_balancing": {"min_per_sector": 1, "max_per_sector": 2}})
    assert result.sector_counts["Tech"] <= 2
    assert "H1" in result.selected_tickers
