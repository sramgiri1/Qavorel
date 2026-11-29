import json
from pathlib import Path

from projects.alphahunter.nightly.technical_performance.technical_event_store import update_event_store

from technical_performance_test_helpers import make_config


def test_event_store_creates_events_and_deduplicates_same_day(tmp_path):
    config = make_config(tmp_path)
    first = update_event_store(config, "2026-01-02T09:00:00Z")
    second = update_event_store(config, "2026-01-02T12:00:00Z")

    assert first["events_added"] == 1
    assert second["events_added"] == 0
    assert len(second["events"]) == 1
    event = second["events"][0]
    assert event["event_id"] == "2026-01-02:ABC"
    assert event["directional_signal"] == "BUY"
    assert event["technical_label"] == "Strong Technical Confirmation"
    assert event["indicator_flags"] == ["price_above_sma_50", "macd_positive", "momentum_healthy", "cmf_positive"]
    assert event["price_at_event"] is not None


def test_event_store_preserves_old_events(tmp_path):
    config = make_config(tmp_path)
    update_event_store(config, "2026-01-01T09:00:00Z")
    update_event_store(config, "2026-01-02T09:00:00Z")
    path = Path(config["output"]["technical_event_store_json"])
    events = json.loads(path.read_text(encoding="utf-8"))["events"]

    assert [event["event_id"] for event in events] == ["2026-01-01:ABC", "2026-01-02:ABC"]
    assert all(event["provider_calls_made"] if "provider_calls_made" in event else True for event in events)
