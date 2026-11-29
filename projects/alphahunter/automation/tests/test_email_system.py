from projects.alphahunter.automation.email_system.email_cards import earnings_candidate_card
from projects.alphahunter.automation.email_system.email_contract import build_contract
from projects.alphahunter.automation.email_system.email_fixtures import generate_fixtures
from projects.alphahunter.automation.email_system.email_labels import human_label
from projects.alphahunter.automation.email_system.email_quality import check_email_html
from projects.alphahunter.automation.email_system.email_types import EmailSection
from projects.alphahunter.automation import earnings_calendar_mode as earnings_mode
from projects.alphahunter.trading.production_preview_email import render_production_preview_html
from projects.alphahunter.trading.sandbox_paper_email import render_sandbox_order_html
from projects.alphahunter.trading.sandbox_paper_sell import render_sell_html


def test_contract_includes_logo_source_confidence_and_safety():
    contract = build_contract(
        email_kind="earnings_calendar",
        subject="Qavorel Earnings Calendar Brief - Tomorrow - 2026-06-04",
        hero_title="Earnings Calendar Brief - Tomorrow",
        generated_at="2026-06-04T13:00:00Z",
        main_sections=[EmailSection("Body", "<p>Analysis only - event risk active.</p>")],
        source_confidence={"quote": {"provider": "etrade"}, "broker": {"actions": "none"}},
        safety_status={"workflow": "research only", "production_endpoint_used": False, "live_orders_placed": 0},
        report_status={"attachments_enabled": False},
    )
    assert "cid:qavorel-logo-horizontal" in contract.html_body
    assert "Source Confidence" in contract.html_body
    assert "Safety Status" in contract.html_body
    assert contract.quality_check["status"] == "passed"


def test_test_subject_gets_prefix():
    contract = build_contract(
        email_kind="earnings_calendar",
        subject="Qavorel Earnings Calendar Brief - Tomorrow - 2026-06-04",
        hero_title="Earnings Calendar Brief - Tomorrow",
        test_mode=True,
    )
    assert contract.subject.startswith("TEST - ")
    assert contract.quality_check["status"] == "passed"


def test_raw_machine_labels_are_humanized():
    assert human_label("blocked_hold_through_event") == "Blocked - no-hold-through earnings rule"
    html = earnings_candidate_card({"ticker": "AAPL", "company_name": "Apple", "final_action": "blocked_low_price"}, index=1)
    assert "blocked_low_price" not in html
    assert "Blocked - below minimum price" in html


def test_earnings_email_uses_logo_and_hides_raw_labels():
    html = earnings_mode.render_earnings_email_html(
        {
            "generated_at": "2026-06-04T13:00:00Z",
            "target_date": "2026-06-04",
            "source": "nasdaq",
            "session": "all",
            "top_n": 25,
            "success": True,
            "candidates": [
                {"ticker": "AAPL", "company_name": "Apple", "final_action": "analysis_only", "liquidity_status": "passed"},
                {"ticker": "LOWP", "company_name": "Low Price", "final_action": "blocked_low_price", "liquidity_status": "blocked_low_price"},
            ],
            "diagnostics": {"normalized_event_count": 2},
        },
        subject="Qavorel Earnings Calendar Brief - Tomorrow - 2026-06-04",
    )
    assert "cid:qavorel-logo-horizontal" in html
    assert "analysis_only" not in html
    assert "blocked_low_price" not in html
    assert "Analysis only - event risk active" in html
    assert "Blocked - below minimum price" in html
    assert "Source Confidence" in html
    assert "Safety Status" in html


def test_broker_emails_include_logo_and_safety_statements():
    payload = {
        "generated_at": "2026-06-04T13:00:00Z",
        "environment": "sandbox",
        "quantity": 10,
        "placed_count": 1,
        "preview_succeeded_count": 1,
        "failed_count": 0,
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "orders": [{"ticket": {"ticker": "META", "quantity": 10, "limit_price": 617.68, "environment": "sandbox"}, "preview_status": "succeeded", "place_status": "succeeded"}],
        "rejected_candidates": [],
    }
    buy_html = render_sandbox_order_html(payload)
    assert "cid:qavorel-logo-horizontal" in buy_html
    assert "Production Endpoint Used" in buy_html
    assert "Live Orders Placed" in buy_html
    sell_html = render_sell_html({**payload, "requested_tickers": ["META"], "rejected": []})
    assert "cid:qavorel-logo-horizontal" in sell_html
    assert "Production Endpoint Used" in sell_html
    prod_html = render_production_preview_html({"generated_at": "2026-06-04T13:00:00Z", "preview_succeeded_count": 1, "production_place_called": False, "live_order_placed": False, "ticket": {"ticker": "META", "quantity": 1, "limit_price": 617.68}})
    assert "cid:qavorel-logo-horizontal" in prod_html
    assert "No production order was placed" in prod_html


def test_fixtures_generate_and_pass_quality():
    payload = generate_fixtures()
    assert payload["status"] == "passed"
    for item in payload["fixtures"]:
        assert item["quality"]["status"] == "passed"


def test_quality_fails_missing_logo():
    result = check_email_html("<html><body><h1>Qavorel</h1><p>Source Confidence</p><p>Safety Status</p><p>Generated now</p></body></html>")
    assert result["status"] == "failed"
    assert any("logo" in error.lower() for error in result["errors"])
