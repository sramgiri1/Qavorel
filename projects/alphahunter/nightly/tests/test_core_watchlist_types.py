from projects.alphahunter.nightly.core_watchlist.core_watchlist_types import CoreWatchlistRecord


def test_core_watchlist_record_serializes():
    record = CoreWatchlistRecord("AAA", "AAA Corp", "Information Technology", "Software", True, "cache", 1, 2, 3, 4, 5, 80, 70, 60, 50, 90, 72)
    payload = record.to_dict()
    assert payload["ticker"] == "AAA"
    assert payload["sp500_member"] is True
