import json
import os
import tempfile
import time
from pathlib import Path

from projects.alphahunter.nightly.freshness.freshness_checker import check_freshness
from projects.alphahunter.nightly.freshness.freshness_renderer import write_freshness_outputs


def test_freshness_checker_detects_fresh_and_stale_files():
    with tempfile.TemporaryDirectory() as tempdir:
        root = Path(tempdir)
        fresh = root / "fresh.json"
        stale = root / "stale.json"
        signals = root / "signals.json"
        _write(fresh, {})
        _write(stale, {})
        _write(signals, {"signals": [{"ticker": "AAPL", "quote_timestamp": "2020-01-01T00:00:00Z"}]})
        old = time.time() - 72 * 3600
        os.utime(stale, (old, old))
        config = {
            "input_files": {
                "latest_report_json": str(stale),
                "latest_provider_validation_json": str(fresh),
                "latest_directional_signals_json": str(signals),
            },
            "thresholds": {"reports_max_age_hours": 24, "provider_validation_max_age_hours": 24},
            "output": {
                "freshness_json": str(root / "freshness.json"),
                "freshness_md": str(root / "freshness.md"),
                "freshness_summary_json": str(root / "freshness_summary.json"),
            },
        }
        payload = check_freshness(config)
        assert payload["summary"]["freshness_status"] == "stale"
        assert payload["summary"]["stale_candidate_count"] == 1
        paths = write_freshness_outputs(payload, config)
        assert Path(paths["freshness_json"]).exists()
        assert Path(paths["freshness_md"]).exists()


def test_freshness_checker_handles_missing_provider_validation():
    with tempfile.TemporaryDirectory() as tempdir:
        root = Path(tempdir)
        report = root / "report.json"
        _write(report, {})
        config = {
            "input_files": {
                "latest_report_json": str(report),
                "latest_provider_validation_json": str(root / "missing.json"),
            },
            "output": {
                "freshness_json": str(root / "freshness.json"),
                "freshness_md": str(root / "freshness.md"),
                "freshness_summary_json": str(root / "freshness_summary.json"),
            },
        }
        payload = check_freshness(config)
        assert payload["summary"]["missing_file_count"] == 1


def test_news_unknown_does_not_mark_candidate_stale():
    with tempfile.TemporaryDirectory() as tempdir:
        root = Path(tempdir)
        report = root / "report.json"
        provider = root / "provider.json"
        signals = root / "signals.json"
        _write(report, {})
        _write(provider, {})
        _write(signals, {"signals": [{"ticker": "AAPL", "quote_timestamp": "2099-01-01T00:00:00Z"}]})
        config = {
            "input_files": {
                "latest_report_json": str(report),
                "latest_provider_validation_json": str(provider),
                "latest_news_report_md": str(root / "missing_news.md"),
                "latest_directional_signals_json": str(signals),
            },
            "output": {
                "freshness_json": str(root / "freshness.json"),
                "freshness_md": str(root / "freshness.md"),
                "freshness_summary_json": str(root / "freshness_summary.json"),
            },
        }
        payload = check_freshness(config)
        assert payload["summary"]["critical_stale_candidate_count"] == 0
        assert payload["summary"]["stale_candidate_count"] == 0
        assert payload["summary"]["optional_unknown_candidate_count"] == 1
        assert payload["candidate_freshness"][0]["optional_unknown_flags"] == ["news_unknown"]


def _write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")
