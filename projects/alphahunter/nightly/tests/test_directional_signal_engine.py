import json

from projects.alphahunter.nightly.directional_signals.signal_engine import DirectionalSignalEngine

from directional_signal_test_helpers import write_signal_fixture


def test_directional_signal_engine_writes_outputs_when_enabled(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    result = DirectionalSignalEngine(config_path).run(explicit_cli_opt_in=True)
    assert result["enabled"] is True
    assert result["summary"]["candidate_count"] == 1
    assert result["signals"][0]["manual_confirmation_required"] is True
    assert (tmp_path / "latest_directional_signals.json").exists()
    assert (tmp_path / "latest_directional_signals.md").exists()
    assert (tmp_path / "latest_directional_signal_summary.json").exists()
    payload = json.loads((tmp_path / "latest_directional_signals.json").read_text(encoding="utf-8"))
    assert payload["directional_signal_mode"] == "Enabled"
    assert (tmp_path / "directional_signal_input_diagnostics.json").exists()
    assert (tmp_path / "directional_signal_input_diagnostics.md").exists()


def test_directional_signal_engine_disabled_without_opt_in(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPHAHUNTER_DIRECTIONAL_SIGNALS", raising=False)
    config_path = write_signal_fixture(tmp_path)
    result = DirectionalSignalEngine(config_path).run(write_disabled=True)
    assert result["enabled"] is False
    assert result["summary"]["enabled"] is False
    assert (tmp_path / "latest_directional_signal_summary.json").exists()


def test_directional_signal_engine_continues_with_missing_optional_inputs(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["input_files"]["candidate_diagnostics_json"] = str(tmp_path / "missing.json")
    config_path.write_text(json.dumps(config), encoding="utf-8")
    result = DirectionalSignalEngine(config_path).run(explicit_cli_opt_in=True)
    assert result["enabled"] is True
    assert result["warnings"]


def test_directional_signal_engine_uses_score_as_brain_v2_score_fallback(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    brain_path = tmp_path / "brain.json"
    rows = json.loads(brain_path.read_text(encoding="utf-8"))
    rows[0]["brain_v2"].pop("brain_v2_score")
    rows[0]["score"] = 83.0
    brain_path.write_text(json.dumps(rows), encoding="utf-8")

    result = DirectionalSignalEngine(config_path).run(explicit_cli_opt_in=True)

    assert result["signals"][0]["brain_v2_score"] == 83.0
    assert result["signals"][0]["signal"] != "DATA_BLOCKED"


def test_directional_signal_engine_falls_back_to_top_25_source(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    top25_path = tmp_path / "top25.json"
    (tmp_path / "brain.json").write_text("[]", encoding="utf-8")
    top25_path.write_text(json.dumps([{"ticker": "top", "score": 81.0, "confidence": 0.72, "data_quality": 0.75}]), encoding="utf-8")
    config["input_files"]["top_25_json"] = str(top25_path)
    config_path.write_text(json.dumps(config), encoding="utf-8")

    result = DirectionalSignalEngine(config_path).run(explicit_cli_opt_in=True)

    by_ticker = {item["ticker"]: item for item in result["signals"]}
    assert by_ticker["TOP"]["brain_v2_score"] == 81.0


def test_directional_signal_engine_hydrates_sparse_source_without_overwriting_complete_fields(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    alerts_path = tmp_path / "alerts.json"
    alerts_path.write_text(
        json.dumps(
            {
                "alerts": [
                    {"ticker": "test", "alert_type": "score_surge", "severity": "important", "score": None, "confidence": None},
                    {"ticker": "PL", "alert_type": "sparse_only", "severity": "watch"},
                ]
            }
        ),
        encoding="utf-8",
    )

    result = DirectionalSignalEngine(config_path).run(explicit_cli_opt_in=True)
    tickers = {row["ticker"] for row in result["signals"]}
    diagnostics = json.loads((tmp_path / "directional_signal_input_diagnostics.json").read_text(encoding="utf-8"))

    assert "TEST" in tickers
    assert "PL" not in tickers
    by_ticker = {item["ticker"]: item for item in result["signals"]}
    assert by_ticker["TEST"]["brain_v2_score"] == 90.0
    assert any(item["ticker"] == "PL" and item["final_signal"] == "SPARSE_ONLY_NOT_CLASSIFIED" for item in diagnostics)


def test_directional_signal_engine_missing_confidence_needs_review_not_data_blocked(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    brain_path = tmp_path / "brain.json"
    rows = json.loads(brain_path.read_text(encoding="utf-8"))
    rows[0].pop("confidence", None)
    rows[0]["brain_v2"].pop("confidence", None)
    rows[0]["score"] = 83.0
    (tmp_path / "diagnostics.json").write_text(json.dumps([{"ticker": "TEST", "data_quality": 0.88}]), encoding="utf-8")
    brain_path.write_text(json.dumps(rows), encoding="utf-8")
    latest = json.loads((tmp_path / "latest_report.json").read_text(encoding="utf-8"))
    latest["top_25"][0].pop("confidence", None)
    (tmp_path / "latest_report.json").write_text(json.dumps(latest), encoding="utf-8")

    result = DirectionalSignalEngine(config_path).run(explicit_cli_opt_in=True)

    assert result["signals"][0]["signal"] == "NEEDS_REVIEW"
