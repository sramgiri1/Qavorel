import json
from pathlib import Path

from projects.alphahunter.broker.etrade.etrade_types import ETradeResponse
from projects.alphahunter.trading import live_canary_dry_run
from projects.alphahunter.trading import production_preview_drill
from projects.alphahunter.trading import production_preview_pipeline as pipeline
from projects.alphahunter.trading.production_preview_email import render_production_preview_text
from projects.alphahunter.trading.production_preview_ticket_builder import build_production_preview_ticket, production_preview_blockers


def test_production_preview_ticket_includes_quote_news_readiness_fields():
    ticket = build_production_preview_ticket(_candidate(), run_id="run1", source_section="S&P 500", quantity=1, account_id_key_source="production_env")

    assert ticket.ticker == "AAPL"
    assert ticket.quantity == 1
    assert ticket.order_action == "BUY"
    assert ticket.order_type == "LIMIT"
    assert ticket.market_session == "REGULAR"
    assert ticket.order_term == "GOOD_FOR_DAY"
    assert ticket.quote_provider == "etrade"
    assert ticket.news_gate_status == "passed"
    assert ticket.readiness_badge == "Entry Zone Active"


def test_production_preview_blocks_bad_order_shapes():
    row = _candidate()

    assert "production_preview_quantity_must_be_1" in production_preview_blockers(row, quantity=10)
    row["latest_news_checked"] = False
    assert "latest_news_not_checked" in production_preview_blockers(row, quantity=1)
    row = _candidate()
    row["news_gate_status"] = "unavailable"
    assert "news_gate_unavailable" in production_preview_blockers(row, quantity=1)


def test_production_preview_pipeline_uses_digest_not_latest_top_picks(monkeypatch, tmp_path):
    digest = _digest(tmp_path)
    fake = FakePreviewClient()
    monkeypatch.setattr(pipeline, "run_profile_preflight", lambda **_: _preflight())
    monkeypatch.setattr(pipeline, "resolve_account_id_key", lambda **kwargs: _assert_env(kwargs, "production"))
    monkeypatch.setattr(pipeline, "load_token", lambda *args, **kwargs: object())
    monkeypatch.setattr(pipeline, "_apply_final_quote_validation", lambda candidates, config: None)
    monkeypatch.setattr(pipeline, "_apply_news_if_missing", lambda candidates, config: None)

    result = pipeline.run_production_preview_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=digest,
        source="fresh-run-ready-now",
        quantity=1,
        send_email=False,
        client=fake,
    )

    assert result["status"] == "completed"
    assert result["preview_succeeded_count"] == 1
    assert result["production_place_called"] is False
    assert result["live_order_placed"] is False
    assert fake.paths == ["/v1/accounts/prod-account-key/orders/preview.json"]


def test_production_preview_pipeline_latest_ready_source(monkeypatch, tmp_path):
    digest = _digest(tmp_path)
    fake = FakePreviewClient()
    monkeypatch.setattr(pipeline, "run_profile_preflight", lambda **_: _preflight())
    monkeypatch.setattr(pipeline, "resolve_account_id_key", lambda **kwargs: "prod-account-key")
    monkeypatch.setattr(pipeline, "load_token", lambda *args, **kwargs: object())
    monkeypatch.setattr(pipeline, "_apply_final_quote_validation", lambda candidates, config: None)
    monkeypatch.setattr(pipeline, "_apply_news_if_missing", lambda candidates, config: None)

    result = pipeline.run_production_preview_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=digest,
        source="latest-ready-now",
        quantity=1,
        send_email=False,
        client=fake,
    )

    assert result["source"] == "latest-ready-now"
    assert result["status"] == "completed"


def test_production_preview_failure_writes_no_place(monkeypatch, tmp_path):
    digest = _digest(tmp_path)
    monkeypatch.setattr(pipeline, "run_profile_preflight", lambda **_: {"status": "failed", "errors": ["Production OAuth token expired after midnight ET."], "broker_call_occurred": False})

    result = pipeline.run_production_preview_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=digest,
        source="fresh-run-ready-now",
        quantity=1,
        send_email=False,
    )

    assert result["status"] == "blocked"
    assert result["production_place_called"] is False
    assert result["live_order_placed"] is False


def test_production_preview_email_states_no_order_was_placed():
    text = render_production_preview_text({"generated_at": "2026-06-03T12:00:00Z", "status": "completed", "preview_status": "succeeded", "ticket": build_production_preview_ticket(_candidate(), run_id="run1", source_section="S&P 500").to_dict()})

    assert "No production order was placed" in text
    assert "Production place called: false" in text
    assert "Live order placed: false" in text


def test_production_preview_drill_writes_history_and_no_place(monkeypatch, tmp_path):
    digest = _digest(tmp_path)
    fake = FakePreviewClient()
    monkeypatch.setattr(pipeline, "OUT", tmp_path / "preview")
    monkeypatch.setattr(production_preview_drill, "OUT", tmp_path / "preview")
    monkeypatch.setattr(production_preview_drill, "HISTORY_JSONL", tmp_path / "preview" / "production_preview_drill_history.jsonl")
    monkeypatch.setattr(production_preview_drill, "HISTORY_HTML", tmp_path / "preview" / "latest_production_preview_drill_history.html")
    monkeypatch.setattr(production_preview_drill, "NO_PLACE_JSON", tmp_path / "preview" / "latest_no_place_enforcement.json")
    monkeypatch.setattr(production_preview_drill, "NO_PLACE_HTML", tmp_path / "preview" / "latest_no_place_enforcement.html")
    monkeypatch.setattr(pipeline, "run_profile_preflight", lambda **_: _preflight())
    monkeypatch.setattr(pipeline, "resolve_account_id_key", lambda **kwargs: "prod-account-key")
    monkeypatch.setattr(pipeline, "load_token", lambda *args, **kwargs: object())
    monkeypatch.setattr(pipeline, "_apply_final_quote_validation", lambda candidates, config: None)
    monkeypatch.setattr(pipeline, "_apply_news_if_missing", lambda candidates, config: None)

    result = pipeline.run_production_preview_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=digest,
        profile_name="prod-preview-drill-1",
        quantity=1,
        send_email=False,
        client=fake,
    )

    assert result["status"] == "completed"
    assert fake.paths == ["/v1/accounts/prod-account-key/orders/preview.json"]
    assert (tmp_path / "preview" / "production_preview_drill_history.jsonl").exists()
    assert (tmp_path / "preview" / "latest_no_place_enforcement.json").exists()
    assert '"status": "passed"' in (tmp_path / "preview" / "latest_no_place_enforcement.json").read_text()


def test_live_canary_dry_run_writes_manifest(monkeypatch, tmp_path):
    digest = _digest(tmp_path)
    fake = FakePreviewClient()
    monkeypatch.setattr(pipeline, "OUT", tmp_path / "preview")
    monkeypatch.setattr(live_canary_dry_run, "OUT", tmp_path / "live_canary")
    monkeypatch.setattr(production_preview_drill, "OUT", tmp_path / "preview")
    monkeypatch.setattr(production_preview_drill, "HISTORY_JSONL", tmp_path / "preview" / "production_preview_drill_history.jsonl")
    monkeypatch.setattr(production_preview_drill, "HISTORY_HTML", tmp_path / "preview" / "latest_production_preview_drill_history.html")
    monkeypatch.setattr(production_preview_drill, "NO_PLACE_JSON", tmp_path / "preview" / "latest_no_place_enforcement.json")
    monkeypatch.setattr(production_preview_drill, "NO_PLACE_HTML", tmp_path / "preview" / "latest_no_place_enforcement.html")
    monkeypatch.setattr(pipeline, "run_profile_preflight", lambda **_: _preflight())
    monkeypatch.setattr(pipeline, "resolve_account_id_key", lambda **kwargs: "prod-account-key")
    monkeypatch.setattr(pipeline, "load_token", lambda *args, **kwargs: object())
    monkeypatch.setattr(pipeline, "_apply_final_quote_validation", lambda candidates, config: None)
    monkeypatch.setattr(pipeline, "_apply_news_if_missing", lambda candidates, config: None)

    result = pipeline.run_production_preview_pipeline(
        {"email": {"enabled": False}},
        digest_json_path=digest,
        profile_name="live-canary-dry-run",
        quantity=1,
        send_email=False,
        client=fake,
    )

    assert result["status"] == "completed"
    manifest = tmp_path / "live_canary" / "latest_live_canary_manifest.json"
    assert manifest.exists()
    text = manifest.read_text()
    assert '"live_trading_locked": true' in text
    assert '"production_place_allowed": false' in text


def test_no_place_enforcement_detects_accidental_place_path(tmp_path, monkeypatch):
    monkeypatch.setattr(production_preview_drill, "OUT", tmp_path)
    monkeypatch.setattr(production_preview_drill, "NO_PLACE_JSON", tmp_path / "latest_no_place_enforcement.json")
    monkeypatch.setattr(production_preview_drill, "NO_PLACE_HTML", tmp_path / "latest_no_place_enforcement.html")

    production_preview_drill.write_no_place_enforcement(
        {"profile": "prod-preview-drill-1", "ticket": {"quantity": 1, "order_type": "LIMIT", "order_action": "BUY"}},
        request_paths=["/v1/accounts/acct/orders/place.json"],
    )

    assert '"status": "failed"' in (tmp_path / "latest_no_place_enforcement.json").read_text()


class FakePreviewClient:
    def __init__(self):
        self.paths = []

    def request(self, method, path, *, body=None, **kwargs):
        self.paths.append(path)
        assert method == "POST"
        assert "preview" in path
        assert "place" not in path
        return ETradeResponse(
            status_code=200,
            data={"PreviewOrderResponse": {"PreviewIds": [{"previewId": "preview-1"}], "Message": [{"description": "ok"}]}},
            text="{}",
            headers={},
            url=path,
        )


def _assert_env(kwargs, expected):
    assert kwargs["environment"] == expected
    return "prod-account-key"


def _preflight():
    return {"status": "passed", "production_account_id_key_status": {"source": "production_env"}, "errors": [], "warnings": []}


def _digest(tmp_path: Path) -> Path:
    path = tmp_path / "digest.json"
    path.write_text(
        json.dumps({"sections": [{"section_id": "sp500_top5", "items": [_candidate()]}]}),
        encoding="utf-8",
    )
    return path


def _candidate():
    return {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "signal": "BUY",
        "setup_type": "Pullback",
        "readiness_badge": "Entry Zone Active",
        "confidence_bucket": "sandbox_eligible",
        "current_price": 100.0,
        "final_quote_price": 100.0,
        "final_bid": 99.95,
        "final_ask": 100.05,
        "final_spread_bps": 10.0,
        "final_quote_provider": "etrade",
        "final_quote_status": "realtime",
        "quote_validation_status": "passed",
        "entry_zone": {"low": 99.0, "high": 101.0},
        "target_1": 105.0,
        "target_2": 110.0,
        "invalidation": 95.0,
        "reward_risk": 2.0,
        "latest_news_checked": True,
        "news_gate_status": "passed",
        "catalyst_risk_label": "Clear",
        "catalyst_action": "allow_sandbox",
        "severe_negative_count": 0,
    }
