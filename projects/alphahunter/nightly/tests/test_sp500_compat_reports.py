from __future__ import annotations

from pathlib import Path

from projects.alphahunter.nightly.report import write_compat_scanner_reports


def test_sp500_nightly_writes_legacy_scanner_outputs(tmp_path: Path) -> None:
    paths = write_compat_scanner_reports(
        {
            "summary": {
                "picks_tickers": ["AAPL", "MSFT"],
                "top_picks_complete_count": 2,
                "top_picks_pending_count": 1,
                "top_picks_requested": 5,
            },
            "output_paths": {"latest_sp500_top_picks_json": "ignored.json"},
        },
        tmp_path,
        mode="sp500_nightly",
    )
    for key in ("latest_report_json", "latest_report_markdown", "top_25_json", "run_log_json"):
        assert Path(paths[key]).exists()
    assert (tmp_path / "latest_report.json").exists()
    assert (tmp_path / "latest_report.md").exists()
    assert (tmp_path / "top_25.json").exists()
    assert (tmp_path / "run_log.json").exists()
