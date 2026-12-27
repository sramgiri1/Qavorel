from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from projects.alphahunter.contracts.research_contracts import (
    normalize_score_record,
    validate_backtest_summary,
    validate_score_record,
    validate_signal_record,
    validate_universe_record,
)
from projects.alphahunter.nightly.config import load_config
from projects.alphahunter.nightly.freshness.freshness_checker import check_freshness
from projects.alphahunter.nightly.scoring import score_candidate


def test_price_max_age_hours_and_candidate_quote_timestamps(tmp_path: Path):
    report = tmp_path / "report.json"
    provider = tmp_path / "provider.json"
    signals = tmp_path / "signals.json"
    stale_quote = (datetime.now(timezone.utc) - timedelta(hours=30)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    fresh_quote = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    report.write_text(json.dumps({"candidates": [{"ticker": "AAPL", "quote_timestamp": stale_quote}, {"ticker": "MSFT", "quote_fetched_at": fresh_quote}]}), encoding="utf-8")
    provider.write_text("{}", encoding="utf-8")
    signals.write_text(json.dumps({"signals": [{"ticker": "AAPL"}, {"ticker": "MSFT", "quote_timestamp": fresh_quote}]}), encoding="utf-8")
    payload = check_freshness(
        {
            "input_files": {
                "latest_report_json": str(report),
                "latest_provider_validation_json": str(provider),
                "latest_directional_signals_json": str(signals),
            },
            "thresholds": {"price_max_age_hours": 24, "provider_validation_max_age_hours": 24, "reports_max_age_hours": 24},
        }
    )
    by_ticker = {row["ticker"]: row for row in payload["candidate_freshness"]}
    assert by_ticker["AAPL"]["price_stale"] is True
    assert by_ticker["AAPL"]["quote_timestamp"] == stale_quote
    assert "candidate_quote_stale" in by_ticker["AAPL"]["critical_stale_flags"]
    assert by_ticker["MSFT"]["price_stale"] is False
    assert payload["summary"]["price_max_age_hours"] == 24
    assert payload["summary"]["stale_price_count"] == 1


def test_shared_research_contracts_cover_operational_and_phase_records():
    nightly = score_candidate({}, {"score": 0}, 0, 0.7, load_config())
    nightly["ticker"] = "AAPL"
    assert validate_score_record(nightly) == []
    phase = normalize_score_record({"ticker": "MSFT", "final_score": 81, "confidence": 0.8}, source="phase_scoring")
    assert phase["contract_version"] == nightly["contract_version"]
    assert validate_signal_record({"ticker": "AAPL", "signal": "WATCH"}) == []
    assert validate_universe_record({"ticker": "AAPL", "investable": True}) == []
    assert validate_backtest_summary({"backtest_name": "nightly", "engine": "nightly_lightweight"}) == []
    assert validate_backtest_summary({"strategy_name": "phase10", "engine": "phase10_portfolio"}) == []
