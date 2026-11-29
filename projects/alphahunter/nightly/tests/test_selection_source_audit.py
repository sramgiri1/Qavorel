import json
from pathlib import Path

from projects.alphahunter.nightly.selection.selection_contract import attach_selection_evidence
from projects.alphahunter.nightly.selection.selection_quality import evaluate_section_quality
from projects.alphahunter.nightly.selection import selection_source_audit as audit_mod
from projects.alphahunter.nightly.selection.selection_source_audit import write_selection_source_audit


def test_source_evidence_attached_to_every_selected_ticker():
    selected = attach_selection_evidence(
        [
            {
                "ticker": "AAPL",
                "selected_source_pool": "live_gainers",
                "selected_source_type": "live_gainer",
                "fresh_quote_used": True,
            }
        ],
        section="sp500_movers",
        selection_mode="live-first",
    )
    assert selected[0]["selection_evidence"]["selected_source_pool"] == "live_gainers"
    assert selected[0]["selection_badge"]


def test_live_mode_local_only_mismatch_warns_and_strict_fails():
    selected = attach_selection_evidence(
        [
            {
                "ticker": "AAPL",
                "selected_source_pool": "current_email_section",
                "selected_source_type": "current_email_section",
            }
        ],
        section="sp500_movers",
        selection_mode="live-first",
    )
    quality = evaluate_section_quality(
        section="sp500_movers",
        selection_mode="live-first",
        selected=selected,
        pool_order_used=["live_gainers", "current_email_section"],
        pools_scanned=[],
        require_live_selection_sources=True,
    )
    assert quality["warnings"]
    assert quality["failures"]


def test_selection_source_audit_writes_report_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(audit_mod, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(audit_mod, "EXPLANATIONS_DIR", tmp_path / "explanations")
    monkeypatch.setattr(audit_mod, "AUDIT_JSON", tmp_path / "latest_selection_source_audit.json")
    monkeypatch.setattr(audit_mod, "AUDIT_HTML", tmp_path / "latest_selection_source_audit.html")
    payload = {
        "run_id": "test-selection-audit",
        "selection_mode": "live-first",
        "sections": {
            "sp500_movers": {
                "section": "sp500_movers",
                "selection_mode": "live-first",
                "quality_result": "live_first_confirmed",
                "pool_order_used": ["live_gainers", "current_email_section"],
                "selected_tickers": [
                    {
                        "ticker": "AAPL",
                        "selected_source_pool": "live_gainers",
                        "selected_source_type": "live_gainer",
                        "selected_reason": "Selected from live gainer.",
                    }
                ],
                "rejected_live_candidates": [],
                "warnings": [],
                "failures": [],
            }
        },
    }
    paths = write_selection_source_audit(payload)
    data = json.loads(open(paths["json"], encoding="utf-8").read())
    html = Path(paths["html"]).read_text(encoding="utf-8")
    assert data["selection_mode"] == "live-first"
    assert paths["html"].endswith("latest_selection_source_audit.html")
    assert "summary-card" in html
    assert "Live gainers" in html
