from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_quality import run_dashboard_quality
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard_mockup
from projects.alphahunter.dashboard.dashboard_state_builder import build_dashboard_state
from projects.alphahunter.dashboard.dashboard_artifact_loader import load_mock_data


def test_research_candidate_view_normalizes_sources_and_actions() -> None:
    payload = _state_with_research_rows(
        [
            {
                "ticker": "MSFT",
                "source_pool": "fresh_quote_refreshed_setup",
                "execution_eligibility": "rejected",
                "rejection_reason": "news_gate_stale",
                "quote_status": "fresh",
                "news_gate_status": "stale",
                "ohlcv_status": "fresh",
            }
        ]
    )

    row = payload["research"]["candidates"][0]
    assert row["source_display"] == "Quote-refreshed setup"
    assert row["company_name"] == "Company unavailable"
    assert row["research_action"] != "rejected"
    assert row["execution_readiness"] == "Sandbox Blocked"
    assert row["next_step"] == "Refresh news"


def test_research_candidate_view_merges_duplicate_tickers_and_preserves_evidence() -> None:
    payload = _state_with_research_rows(
        [
            {"ticker": "MSFT", "source_pool": "live_quote_computed_mover", "execution_eligibility": "rejected"},
            {"ticker": "MSFT", "source_pool": "fresh_quote_refreshed_setup", "execution_eligibility": "eligible", "quote_status": "fresh", "news_gate_status": "passed", "ohlcv_status": "fresh"},
            {"ticker": "AAPL", "source_pool": "latest_artifact_only", "execution_eligibility": "rejected"},
        ]
    )

    rows = payload["research"]["candidates"]
    tickers = [row["ticker"] for row in rows]
    assert tickers.count("MSFT") == 1
    msft = next(row for row in rows if row["ticker"] == "MSFT")
    assert msft["execution_readiness"] == "Sandbox Review Possible"
    assert "live_quote_computed_mover" in msft["source_pools"]
    assert "fresh_quote_refreshed_setup" in msft["source_pools"]
    assert len(msft["raw_evidence"]) == 2
    assert payload["research"]["summaryCards"]["duplicatesMerged"] == 1


def test_research_summary_cards_compute_counts() -> None:
    payload = _state_with_research_rows(
        [
            {"ticker": "READY", "execution_eligibility": "eligible", "quote_status": "fresh", "news_gate_status": "passed", "ohlcv_status": "fresh"},
            {"ticker": "BLOCK", "execution_eligibility": "rejected", "rejection_reason": "existing_holding_excluded", "quote_status": "fresh"},
            {"ticker": "CACHE", "source_pool": "latest_artifact_only", "execution_eligibility": "rejected"},
        ]
    )

    summary = payload["research"]["summaryCards"]
    assert summary["researchIdeas"] == 3
    assert summary["entryReady"] == 1
    assert summary["sandboxReviewPossible"] == 1
    assert summary["sandboxBlocked"] >= 1
    assert summary["cacheFallback"] == 1


def test_research_page_contract_and_action_wiring(tmp_path: Path) -> None:
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    js_text = Path(outputs["js"]).read_text(encoding="utf-8")
    html_text = Path(outputs["html"]).read_text(encoding="utf-8")

    assert "Research candidates are ideas, not execution tickets" not in js_text
    assert "Many candidates have incomplete freshness data" not in js_text
    assert "data-research-filter" not in js_text
    assert "researchEvidenceDrawer" in js_text
    assert "Advanced raw evidence" in js_text
    assert "Action server disabled" in js_text
    assert 'data-action-type="run_research"' in js_text
    assert "Place Sandbox" not in _research_screen_source(js_text)
    assert "ag-grid-community" in html_text


def test_dashboard_quality_fails_raw_research_rows(tmp_path: Path) -> None:
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    data_path = Path(outputs["data"])
    data = json.loads(data_path.read_text(encoding="utf-8"))
    data["research"]["candidates"] = [
        {
            "ticker": "MSFT",
            "source_display": "fresh_quote_refreshed_setup",
            "research_action": "rejected",
            "execution_readiness": "Research Only",
            "trend_view": "Entry Zone Active",
            "next_step": "",
        },
        {
            "ticker": "MSFT",
            "source_display": "live_quote_computed_mover",
            "research_action": "rejected",
            "execution_readiness": "Research Only",
            "trend_view": "Entry Zone Active",
            "next_step": "",
        },
    ]
    data_path.write_text(json.dumps(data), encoding="utf-8")

    quality = run_dashboard_quality(html_path=outputs["html"], js_path=outputs["js"], data_path=data_path, write=False)
    failed = {item["name"] for item in quality["failures"]}

    assert quality["status"] == "failed"
    assert "research_default_table_clean" in failed
    assert "research_duplicate_tickers_merged" in failed
    assert "research_next_step_present" in failed


def _state_with_research_rows(rows: list[dict]) -> dict:
    mock = load_mock_data()
    mock["research"] = {"candidates": rows}
    return build_dashboard_state(data_mode="mock_data", mock_data=mock).to_dict()


def _research_screen_source(js_text: str) -> str:
    section = js_text.split("SCREENS.research", 1)[1]
    return section.split("/* ---- EXECUTION", 1)[0]
