import json

from projects.alphahunter.nightly.directional_signals.signal_renderer import build_summary, render_signal_markdown, write_signal_outputs
from projects.alphahunter.nightly.directional_signals.signal_safety import SIGNAL_DISCLAIMER


def test_directional_signal_renderer_writes_json_markdown_summary(tmp_path):
    config = {
        "signal_system_name": "test_signals",
        "input_files": {},
        "output": {
            "signals_json": str(tmp_path / "signals.json"),
            "signals_md": str(tmp_path / "signals.md"),
            "signal_summary_json": str(tmp_path / "summary.json"),
        },
    }
    record = {
        "ticker": "TEST",
        "signal": "WATCH",
        "signal_strength": "low",
        "signal_reason": "Research candidate.",
        "manual_checks_required": ["review_report"],
        "blocking_issues": [],
        "brain_v2_score": 70.0,
        "confidence": 0.6,
    }
    summary = build_summary("2026-05-31T12:00:00Z", config, True, True, [record], [], [])
    payload = {"generated_at": "2026-05-31T12:00:00Z", "enabled": True, "signals": [record], "summary": summary, "disclaimer": SIGNAL_DISCLAIMER}
    paths = write_signal_outputs(payload, config)
    assert set(paths) == {"signals_json", "signals_md", "signal_summary_json", "input_diagnostics_json", "input_diagnostics_md"}
    assert json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))["watch_count"] == 1
    assert "Directional Signals Summary" in (tmp_path / "signals.md").read_text(encoding="utf-8")
    assert (tmp_path / "directional_signal_input_diagnostics.json").exists()
    assert (tmp_path / "directional_signal_input_diagnostics.md").exists()


def test_directional_signal_renderer_markdown_includes_mode_status():
    payload = {
        "generated_at": "2026-05-31T12:00:00Z",
        "enabled": False,
        "signals": [],
        "summary": {"explicit_opt_in_detected": False, "candidate_count": 0, "signal_counts": {}, "manual_confirmation_required": True, "no_trade_execution": True, "no_broker_integration": True, "warnings": [], "errors": []},
    }
    text = render_signal_markdown(payload)
    assert "Directional Signals: Disabled" in text
    assert SIGNAL_DISCLAIMER in text
