import json
from datetime import date

from projects.alphahunter.data.earnings_calendar_merge import build_earnings_sp500_merge
from projects.alphahunter.data.earnings_calendar_types import EarningsEvent, EarningsSourceResult
from projects.alphahunter.data import earnings_provider_verification as epv


def test_earnings_sp500_merge_buckets_and_dedupes_overlap(monkeypatch, tmp_path):
    monkeypatch.setattr("projects.alphahunter.data.earnings_calendar_merge.OUT", tmp_path)
    monkeypatch.setattr("projects.alphahunter.data.earnings_calendar_merge.MERGE_JSON", tmp_path / "latest_earnings_merge_summary.json")
    monkeypatch.setattr("projects.alphahunter.data.earnings_calendar_merge.MERGE_HTML", tmp_path / "latest_earnings_merge_summary.html")
    monkeypatch.setattr("projects.alphahunter.data.earnings_calendar_merge.OVERLAP_JSON", tmp_path / "latest_earnings_sp500_overlap.json")
    monkeypatch.setattr("projects.alphahunter.data.earnings_calendar_merge.OVERLAP_HTML", tmp_path / "latest_earnings_sp500_overlap.html")

    earnings = {
        "target_date": "2026-06-04",
        "source": "nasdaq",
        "events": [{"ticker": "AAPL"}, {"ticker": "MSFT"}],
        "candidates": [
            {"ticker": "AAPL", "company_name": "Apple Inc.", "report_date": "2026-06-04", "report_time": "afterhours", "final_action": "analysis_only"},
            {"ticker": "MSFT", "company_name": "Microsoft Corp.", "report_date": "2026-06-04", "report_time": "premarket", "final_action": "blocked_hold_through_event"},
        ],
        "warnings": [],
        "errors": [],
    }
    sp500 = {
        "movers": {"movers": [{"ticker": "AAPL", "company_name": "Apple Inc.", "mover_score": 91}]},
        "picks": {"top5": [{"ticker": "NVDA", "company_name": "NVIDIA", "top5_score": 88}]},
        "emerging_leaders": {"emerging_leaders": []},
        "warnings": [],
        "errors": [],
    }

    payload = build_earnings_sp500_merge(earnings, sp500)

    assert payload["overlap_tickers"] == ["AAPL"]
    assert payload["overlap_count"] == 1
    assert payload["earnings_only_count"] == 1
    assert payload["sp500_only_count"] == 1
    assert payload["overlap"][0]["source_labels"] == ["earnings_calendar", "sp500_movers"]
    assert "Earnings Tomorrow" in payload["overlap"][0]["source_badges"]
    assert json.loads((tmp_path / "latest_earnings_merge_summary.json").read_text())["overlap_tickers"] == ["AAPL"]


def test_provider_verification_nasdaq_uses_one_call_and_writes_raw(monkeypatch, tmp_path):
    _patch_provider_verify_paths(monkeypatch, tmp_path)
    calls = []

    def fake_http_get(url, headers, timeout):
        calls.append(url)
        return (
            200,
            json.dumps(
                {
                    "data": {
                        "rows": [
                            {
                                "symbol": "AAPL",
                                "name": "Apple Inc.",
                                "reportDate": "2026-06-04",
                                "time": "After Market Close",
                                "epsForecast": "$1.25",
                            }
                        ]
                    }
                }
            ),
            "application/json",
        )

    payload = epv.run_earnings_provider_verification(
        target_date=date(2026, 6, 4),
        source="nasdaq",
        max_calls=1,
        save_raw=True,
        http_get=fake_http_get,
    )

    assert len(calls) == 1
    assert payload["provider_calls_made"] == 1
    assert payload["fmp_calls_made"] == 0
    assert payload["normalized_event_count"] == 1
    assert payload["nasdaq_status"] == "succeeded"
    assert (tmp_path / "latest_nasdaq_raw.json").exists()


def test_provider_verification_all_uses_fmp_stable_endpoint_and_respects_budget(monkeypatch, tmp_path):
    _patch_provider_verify_paths(monkeypatch, tmp_path)
    nasdaq_calls = []

    def fake_http_get(url, headers, timeout):
        nasdaq_calls.append(url)
        return (200, json.dumps({"data": {"rows": []}}), "application/json")

    def fake_fmp(target_date, **kwargs):
        return EarningsSourceResult(
            "fmp",
            True,
            events=[EarningsEvent("FMP", "FMP Inc.", target_date, "unknown", eps_estimate=1.0, source="fmp")],
            raw_payload=[{"symbol": "FMP"}],
            source_url="https://financialmodelingprep.com/stable/earnings-calendar?from=2026-06-04&to=2026-06-04&apikey=REDACTED",
            http_status=200,
            content_type="application/json",
        )

    monkeypatch.setattr(epv, "fetch_fmp_earnings", fake_fmp)
    payload = epv.run_earnings_provider_verification(
        target_date=date(2026, 6, 4),
        source="all",
        max_calls=1,
        save_raw=True,
        http_get=fake_http_get,
    )

    assert len(nasdaq_calls) == 1
    assert payload["provider_calls_made"] == 2
    assert payload["fmp_calls_made"] == 1
    fmp_row = next(row for row in payload["providers"] if row["source"] == "fmp")
    assert "/stable/earnings-calendar?" in fmp_row["endpoint_or_url"]
    assert payload["normalized_event_count"] == 1


def test_provider_verification_zero_budget_makes_no_provider_calls(monkeypatch, tmp_path):
    _patch_provider_verify_paths(monkeypatch, tmp_path)
    payload = epv.run_earnings_provider_verification(
        target_date=date(2026, 6, 4),
        source="all",
        max_calls=0,
        save_raw=True,
        http_get=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("provider call should not occur")),
    )

    assert payload["provider_calls_made"] == 0
    assert payload["sources_attempted"] == []
    assert payload["parser_status"] == "no_events"


def _patch_provider_verify_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(epv, "OUT", tmp_path)
    monkeypatch.setattr(epv, "VERIFY_JSON", tmp_path / "latest_earnings_provider_verification.json")
    monkeypatch.setattr(epv, "VERIFY_HTML", tmp_path / "latest_earnings_provider_verification.html")
