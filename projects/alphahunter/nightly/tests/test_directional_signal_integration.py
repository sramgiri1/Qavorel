import json
from types import SimpleNamespace

from projects.alphahunter.nightly.directional_signals.signal_integration import run_directional_signals
from projects.alphahunter.nightly.run import main as nightly_main

from directional_signal_test_helpers import write_signal_fixture


def test_directional_signal_integration_runs(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    result = run_directional_signals(config_path, explicit_cli_opt_in=True)
    assert result["enabled"] is True
    assert result["output_paths"]["signals_json"].endswith("latest_directional_signals.json")


def test_runner_signals_only_mode_writes_outputs(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    assert nightly_main(["--signals-only", "--directional-signals", "--directional-signal-config", str(config_path)]) == 0
    assert (tmp_path / "latest_directional_signals.md").exists()


def test_runner_disable_directional_signals_writes_disabled_summary(tmp_path):
    config_path = write_signal_fixture(tmp_path)
    assert nightly_main(["--signals-only", "--directional-signals", "--disable-directional-signals", "--directional-signal-config", str(config_path)]) == 0
    summary = json.loads((tmp_path / "latest_directional_signal_summary.json").read_text(encoding="utf-8"))
    assert summary["enabled"] is False


def test_scanner_does_not_crash_when_signal_generation_fails(tmp_path, monkeypatch):
    signal_config = write_signal_fixture(tmp_path)
    nightly_config = tmp_path / "nightly_config.json"
    nightly_config.write_text(
        json.dumps(
            {
                "scanner_name": "test_scanner",
                "use_m9_universe": False,
                "directional_signal_config_file": str(signal_config),
                "use_calibration": False,
                "use_outcome_tracking": False,
                "use_news_catalyst_lite": False,
                "use_watchlist_triage": False,
                "use_smart_alerts": False,
                "use_lightweight_backtest": False,
            }
        ),
        encoding="utf-8",
    )

    class FakeScanner:
        def __init__(self, *args, **kwargs):
            pass

        def run(self):
            return SimpleNamespace(
                output_paths={"latest_report_json": str(tmp_path / "latest_report.json")},
                top_25=[{"ticker": "TEST"}],
                all_scored_candidates=[{"ticker": "TEST"}],
                generated_at="2026-05-31T12:00:00Z",
                tickers_loaded=1,
                tickers_scanned=1,
                passed_filters=1,
                failed_filters=0,
                brain_v2_summary={},
            )

    def fail_signals(*args, **kwargs):
        raise RuntimeError("signal failure")

    monkeypatch.setattr("projects.alphahunter.nightly.run.NightlyScanner", FakeScanner)
    monkeypatch.setattr("projects.alphahunter.nightly.run.run_directional_signals", fail_signals)
    assert nightly_main([str(nightly_config), "--directional-signals"]) == 0
