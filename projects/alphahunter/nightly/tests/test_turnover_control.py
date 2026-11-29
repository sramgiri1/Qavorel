import json

from projects.alphahunter.nightly.core_watchlist.core_watchlist_types import CoreWatchlistRecord
from projects.alphahunter.nightly.core_watchlist.turnover_control import apply_turnover_control


def _record(ticker, score=80):
    return CoreWatchlistRecord(ticker, ticker, "Tech", "", True, "test", None, None, None, None, None, score, score, score, score, score, score)


def test_turnover_control_retains_existing_names(tmp_path):
    previous = tmp_path / "previous.json"
    previous.write_text(json.dumps({"records": [{"ticker": "AAA", "selected": True, "added_at": "2026-01-01T00:00:00Z"}]}), encoding="utf-8")
    records = [_record("AAA"), _record("BBB")]
    selected, turnover = apply_turnover_control(records, ["AAA", "BBB"], {"input_files": {"previous_core_watchlist_json": str(previous)}, "turnover_control": {"enabled": True, "max_additions_per_rebuild": 10, "max_removals_per_rebuild": 10}})
    assert "AAA" in selected
    assert next(row for row in records if row.ticker == "AAA").turnover_status == "retained"
