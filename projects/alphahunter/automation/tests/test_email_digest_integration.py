import json
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from projects.alphahunter.automation._runner_impl import _append_scanner_option, _maybe_retry_scanner_command, main
from projects.alphahunter.automation.automation_config import load_config

from digest_test_helpers import make_digest_config


class EmailDigestIntegrationTests(unittest.TestCase):
    def test_scanner_option_values_with_spaces_are_shell_quoted(self):
        command = _append_scanner_option(
            "python3 -m projects.alphahunter.nightly.run",
            "--provider-config",
            "/tmp/New project/runtime_provider_config.json",
        )

        parts = shlex.split(command)

        self.assertIn("--provider-config", parts)
        self.assertEqual("/tmp/New project/runtime_provider_config.json", parts[parts.index("--provider-config") + 1])

    def test_runner_supports_preview_digest(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config_path, output_dir = _make_automation_config(tempdir, fixture["config_path"])
            code = main(["--config", str(config_path), "--preview-digest"])
            log = json.loads((output_dir / "latest_automation_log.json").read_text(encoding="utf-8"))
            self.assertEqual(0, code)
            self.assertEqual("digest_preview", log["status"])
            self.assertEqual("success", log["digest_build_status"])
            self.assertFalse(log["provider_calls_allowed"])
            self.assertEqual(0, log["provider_calls_made"])
            self.assertFalse(log["scanner_invoked"])
            self.assertEqual("local-outputs-only", log["provider_mode"])
            self.assertTrue((fixture["digest"] / "latest_email_digest.html").exists())
            self.assertTrue((fixture["digest"] / "latest_interactive_report.html").exists())
            payload = json.loads((fixture["digest"] / "latest_email_digest.json").read_text(encoding="utf-8"))
            self.assertTrue(payload["interactive_report_enabled"])
            self.assertTrue(payload["interactive_report_path"].endswith("latest_interactive_report.html"))

    def test_explicit_live_preview_digest_invokes_scanner(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config_path, output_dir = _make_automation_config(tempdir, fixture["config_path"])
            with patch("projects.alphahunter.automation._runner_impl.run_command") as run_command:
                run_command.return_value = {"success": True, "exit_code": 0, "duration_seconds": 0.1, "error_message": None}
                code = main(["--config", str(config_path), "--preview-digest", "--provider-mode", "live", "--selection-mode", "live-first", "--force"])
            log = json.loads((output_dir / "latest_automation_log.json").read_text(encoding="utf-8"))
            self.assertEqual(0, code)
            self.assertTrue(log["scanner_invoked"])
            self.assertEqual("live", log["provider_mode"])
            called_command = run_command.call_args.args[0]
            self.assertIn("--provider-mode live", called_command)

    def test_runner_supports_preview_email_only_and_interactive_report_flags(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            email_only = main(["--config", str(config_path), "--preview-digest", "--preview-email-only"])
            payload = json.loads((fixture["digest"] / "latest_email_digest.json").read_text(encoding="utf-8"))
            interactive_only = main(["--config", str(config_path), "--preview-interactive-report"])
            log = json.loads((Path(tempdir) / "automation" / "latest_automation_log.json").read_text(encoding="utf-8"))
            self.assertEqual(0, email_only)
            self.assertFalse(payload["interactive_report_enabled"])
            self.assertEqual(0, interactive_only)
            self.assertTrue((fixture["digest"] / "latest_interactive_report.html").exists())
            self.assertFalse(log["provider_calls_allowed"])
            self.assertEqual(0, log["provider_calls_made"])
            self.assertFalse(log["scanner_invoked"])

    def test_runner_supports_send_digest_test_without_real_email(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            with patch("smtplib.SMTP") as smtp:
                code = main(["--config", str(config_path), "--send-digest-test", "--dry-run"])
            log = json.loads((Path(tempdir) / "automation" / "latest_automation_log.json").read_text(encoding="utf-8"))
        self.assertEqual(0, code)
        smtp.assert_not_called()
        self.assertFalse(log["provider_calls_allowed"])
        self.assertEqual(0, log["provider_calls_made"])
        self.assertFalse(log["scanner_invoked"])

    def test_runner_supports_skip_scanner_use_latest(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            with patch("subprocess.Popen") as popen:
                code = main(["--config", str(config_path), "--skip-scanner-use-latest", "--dry-run"])
            log = json.loads((Path(tempdir) / "automation" / "latest_automation_log.json").read_text(encoding="utf-8"))
        self.assertEqual(0, code)
        popen.assert_not_called()
        self.assertFalse(log["scanner_invoked"])
        self.assertEqual("local-outputs-only", log["provider_mode"])

    def test_watchdog_failure_does_not_sleep_or_retry_scanner(self):
        config = {
            "scanner_command": "python3 -m projects.alphahunter.nightly.run",
            "scanner_timeout_seconds": 3600,
            "_ops_context": {
                "enabled": True,
                "ops_config": {
                    "retry": {
                        "enabled": True,
                        "retry_on_scanner_failure": True,
                        "max_attempts": 2,
                        "retry_delay_seconds": 60,
                    }
                },
            },
        }
        result = {
            "success": False,
            "duration_seconds": 264,
            "error_message": "child heartbeat stale for at least 240 seconds",
        }
        with patch("projects.alphahunter.automation._runner_impl.time.sleep") as sleep, patch(
            "projects.alphahunter.automation._runner_impl.run_command"
        ) as run:
            _maybe_retry_scanner_command(config, result, [])
        sleep.assert_not_called()
        run.assert_not_called()
        self.assertEqual("skipped_watchdog_failure", config["_ops_context"]["retry_status"]["status"])

    def test_runner_supports_plain_text_and_disable_html_digest_flags(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            code = main(["--config", str(config_path), "--send-digest-test", "--dry-run", "--plain-text-email"])
            legacy_code = main(["--config", str(config_path), "--force", "--skip-email", "--disable-html-digest"])
        self.assertEqual(0, code)
        self.assertEqual(0, legacy_code)

    def test_directional_signals_omitted_by_default_and_included_with_explicit_flag(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            default_code = main(["--config", str(config_path), "--preview-digest", "--directional-signals"])
            default_html = (fixture["digest"] / "previews" / "latest_preview.html").read_text(encoding="utf-8")
            explicit_code = main(["--config", str(config_path), "--preview-digest", "--directional-signals", "--include-directional-signals-in-email"])
            explicit_html = (fixture["digest"] / "previews" / "latest_preview.html").read_text(encoding="utf-8")
        self.assertEqual(0, default_code)
        self.assertEqual(0, explicit_code)
        self.assertIn("moved to the research console", default_html)
        self.assertIn("Buy", explicit_html)
        self.assertNotIn("AlphaHunter Pre-Market Brief", explicit_html)

    def test_sp500_preview_digest_is_top5_and_packages_attachments(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            nightly = fixture["nightly"]
            top5_json = nightly / "sp500_top5.json"
            top5_summary = nightly / "sp500_top5_summary.json"
            top5_html = nightly / "sp500_top5.html"
            top5_payload = {
                "top5": [
                    {
                        "rank": 1,
                        "ticker": "T1",
                        "company_name": "T1 Corp",
                        "sector": "Information Technology",
                        "signal": "BUY",
                        "signal_display": "Buy",
                        "setup_type": "Breakout Watch",
                        "plan_status": "Wait for Breakout",
                        "current_price": 101,
                        "entry_zone": "$100.00 - $102.00",
                        "target_1": 108,
                        "target_2": 114,
                        "invalidation": 96,
                        "reward_risk": "2.00R",
                        "atr_check": "Realistic",
                        "volume_confirmation": "Positive",
                        "relative_strength": "Outperforming",
                        "complete_research_setup": True,
                        "entry_zone_rr_label": "Attractive",
                        "current_price_rr_label": "Acceptable",
                        "rr_from_current_price_to_target_2": 1.8,
                        "selection_reason": ["Selected because it has a complete research plan."],
                        "main_caveat": ["Confirm latest price before using levels."],
                        "thesis_bullets": ["Complete local setup."],
                        "caution_bullets": ["Confirm latest price before using levels."],
                        "next_check_bullets": ["Review risk context."],
                    }
                ],
                "pending_candidates": [
                    {
                        "ticker": "AAPL",
                        "company_name": "Apple Inc.",
                        "core_watchlist_score": 88,
                        "completion_reasons": ["missing_research_plan"],
                        "completion_status": "incomplete",
                    }
                ],
                "summary": {
                    "candidates_considered": 12,
                    "candidates_selected": 1,
                    "complete_setup_count": 1,
                    "pending_candidate_count": 1,
                    "top_n_requested": 5,
                    "provider_calls_made": 0,
                    "fmp_calls_made": 0,
                    "deep_dive_tickers": ["T1"],
                },
            }
            top5_json.write_text(json.dumps(top5_payload), encoding="utf-8")
            top5_summary.write_text(json.dumps(top5_payload["summary"]), encoding="utf-8")
            top5_html.write_text("<html><body><h1>S&P 500 Setup Brief</h1></body></html>\n", encoding="utf-8")
            fixture["config"]["input_files"]["sp500_top5_json"] = str(top5_json)
            fixture["config"]["input_files"]["sp500_top5_summary_json"] = str(top5_summary)
            fixture["config"]["input_files"]["sp500_top5_html"] = str(top5_html)
            fixture["config"]["email_attachments"] = {
                "enabled": True,
                "max_total_attachment_mb": 15,
                "max_single_attachment_mb": 8,
                "attach_interactive_report": True,
                "attach_html_reports": True,
                "attach_markdown_reports": False,
                "attach_json_summary": False,
            }
            fixture["config_path"].write_text(json.dumps(fixture["config"]), encoding="utf-8")
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            with patch("projects.alphahunter.automation._runner_impl.run_sp500_top5") as selector:
                selector.return_value = {"summary": top5_payload["summary"], "output_paths": {"sp500_top5_json": str(top5_json), "sp500_top5_html": str(top5_html), "sp500_top5_summary_json": str(top5_summary)}}
                code = main(["--config", str(config_path), "--preview-digest", "--sp500", "--sp500-top-n", "5", "--attach-reports"])
            html = (fixture["digest"] / "latest_email_digest.html").read_text(encoding="utf-8")
            manifest = json.loads((fixture["digest"] / "email_attachment_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(0, code)
        self.assertIn("S&amp;P 500 Top 5 Setups", html)
        self.assertEqual(1, html.count("S&amp;P 500 Setup 01"))
        self.assertIn("Pending Watchlist Candidates", html)
        self.assertNotIn("Research Plan Pending", html)
        self.assertNotIn("Open Interactive Report", html)
        self.assertIn("Attached Reports", html)
        self.assertTrue(manifest["attachments_enabled"])
        self.assertTrue(manifest["sp500_mode"])
        self.assertFalse(any(str(item["filename"]).endswith(".md") and item["attached"] for item in manifest["attachments"]))
        self.assertGreaterEqual(len([item for item in manifest["attachments"] if item["attached"]]), 2)

    def test_nightly_sp500_preview_uses_smart_defaults_movers_and_complete_picks(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            nightly = fixture["nightly"]
            top5_json = nightly / "sp500_top_picks.json"
            top5_summary = nightly / "sp500_top_picks_summary.json"
            top5_html = nightly / "sp500_top_picks.html"
            movers_json = nightly / "sp500_movers.json"
            movers_summary = nightly / "sp500_movers_summary.json"
            movers_html = nightly / "sp500_movers.html"
            top5_payload = {
                "top5": [],
                "pending_candidates": [{"ticker": "AAPL", "core_watchlist_score": 88, "completion_reasons": ["missing_entry_zone"]}],
                "summary": {
                    "candidates_considered": 6,
                    "candidates_selected": 0,
                    "complete_setup_count": 0,
                    "pending_candidate_count": 1,
                    "top_n_requested": 5,
                    "provider_calls_made": 0,
                    "fmp_calls_made": 0,
                    "deep_dive_tickers": [],
                    "pending_tickers": ["AAPL"],
                },
            }
            movers_payload = {
                "movers": [
                    {
                        "rank": 1,
                        "ticker": "MSFT",
                        "company_name": "Microsoft",
                        "sector": "Information Technology",
                        "current_price": 450,
                        "percent_change_1d": 4.2,
                        "relative_volume": 2.1,
                        "atr_move": 1.4,
                        "volume_confirmation": "Strong",
                        "mover_type": "Upside Volume Breakout",
                        "move_reason": "Price moved sharply with above-normal participation.",
                    }
                ],
                "summary": {"movers_selected": 1, "candidates_considered": 1, "movers_tickers": ["MSFT"], "provider_calls_made": 0, "fmp_calls_made": 0},
            }
            top5_json.write_text(json.dumps(top5_payload), encoding="utf-8")
            top5_summary.write_text(json.dumps(top5_payload["summary"]), encoding="utf-8")
            top5_html.write_text("<html><body><h1>S&P 500 Top Setups</h1></body></html>\n", encoding="utf-8")
            movers_json.write_text(json.dumps(movers_payload), encoding="utf-8")
            movers_summary.write_text(json.dumps(movers_payload["summary"]), encoding="utf-8")
            movers_html.write_text("<html><body><h1>S&P 500 Top Movers</h1></body></html>\n", encoding="utf-8")
            fixture["config"]["input_files"].update(
                {
                    "sp500_top5_json": str(top5_json),
                    "sp500_top5_summary_json": str(top5_summary),
                    "sp500_top5_html": str(top5_html),
                    "sp500_top_picks_json": str(top5_json),
                    "sp500_top_picks_summary_json": str(top5_summary),
                    "sp500_top_picks_html": str(top5_html),
                    "sp500_movers_json": str(movers_json),
                    "sp500_movers_summary_json": str(movers_summary),
                    "sp500_movers_html": str(movers_html),
                }
            )
            fixture["config"]["email_attachments"] = {
                "enabled": True,
                "attach_interactive_report": True,
                "attach_html_reports": True,
                "attach_markdown_reports": False,
                "attach_json_summary": False,
            }
            fixture["config_path"].write_text(json.dumps(fixture["config"]), encoding="utf-8")
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            with patch("projects.alphahunter.automation._runner_impl.run_sp500_nightly_outputs") as nightly_outputs:
                nightly_outputs.return_value = {
                    "summary": {
                        "top_movers_count": 1,
                        "top_picks_complete_count": 0,
                        "top_picks_pending_count": 1,
                        "movers_tickers": ["MSFT"],
                        "picks_tickers": [],
                    },
                    "output_paths": {},
                }
                code = main(["--config", str(config_path), "--preview-digest", "--nightly-sp500"])
            html = (fixture["digest"] / "latest_email_digest.html").read_text(encoding="utf-8")
            text = (fixture["digest"] / "latest_email_digest.txt").read_text(encoding="utf-8")
            manifest_path = fixture["digest"] / "email_attachment_manifest.json"
            log = json.loads((Path(tempdir) / "automation" / "latest_automation_log.json").read_text(encoding="utf-8"))
            actionability_status = json.loads((Path("projects/alphahunter/output/nightly/actionability/latest_actionability_count_status.json")).read_text(encoding="utf-8"))
        self.assertEqual(1, code)
        self.assertIn("Nightly Brief Blocked", html)
        self.assertIn("requested section counts were not filled", html)
        self.assertNotIn("Watchlist - Not Ready Yet", html)
        self.assertIn("Qavorel", text)
        self.assertIn("Nightly Brief Blocked", text)
        self.assertNotIn("Entry: n/a", html)
        self.assertFalse(manifest_path.exists())
        self.assertTrue(log["smart_defaults_applied"])
        self.assertFalse(log["scanner_invoked"])
        self.assertEqual("local-outputs-only", log["provider_mode"])
        self.assertEqual("requested_count_not_filled", log["status"])
        self.assertEqual("requested_count_not_filled", log["email_blocked_reason"])
        self.assertEqual("blocked", actionability_status["status"])

    def test_nightly_sp500_no_report_attachments_disables_manifest(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            nightly = fixture["nightly"]
            top5_json = nightly / "sp500_top_picks.json"
            top5_summary = nightly / "sp500_top_picks_summary.json"
            top5_html = nightly / "sp500_top_picks.html"
            movers_json = nightly / "sp500_movers.json"
            movers_summary = nightly / "sp500_movers_summary.json"
            movers_html = nightly / "sp500_movers.html"
            top5_payload = {"top5": [], "pending_candidates": [], "summary": {"top_n_requested": 5, "provider_calls_made": 0, "fmp_calls_made": 0}}
            movers_payload = {"movers": [], "summary": {"movers_selected": 0, "provider_calls_made": 0, "fmp_calls_made": 0}}
            top5_json.write_text(json.dumps(top5_payload), encoding="utf-8")
            top5_summary.write_text(json.dumps(top5_payload["summary"]), encoding="utf-8")
            top5_html.write_text("<html><body><h1>S&P 500 Top Setups</h1></body></html>\n", encoding="utf-8")
            movers_json.write_text(json.dumps(movers_payload), encoding="utf-8")
            movers_summary.write_text(json.dumps(movers_payload["summary"]), encoding="utf-8")
            movers_html.write_text("<html><body><h1>S&P 500 Top Movers</h1></body></html>\n", encoding="utf-8")
            fixture["config"]["input_files"].update(
                {
                    "sp500_top5_json": str(top5_json),
                    "sp500_top5_summary_json": str(top5_summary),
                    "sp500_top5_html": str(top5_html),
                    "sp500_top_picks_json": str(top5_json),
                    "sp500_top_picks_summary_json": str(top5_summary),
                    "sp500_top_picks_html": str(top5_html),
                    "sp500_movers_json": str(movers_json),
                    "sp500_movers_summary_json": str(movers_summary),
                    "sp500_movers_html": str(movers_html),
                }
            )
            fixture["config"]["email_attachments"] = {
                "enabled": True,
                "attach_interactive_report": True,
                "attach_html_reports": True,
                "attach_markdown_reports": False,
                "attach_json_summary": False,
            }
            fixture["config_path"].write_text(json.dumps(fixture["config"]), encoding="utf-8")
            config_path, _ = _make_automation_config(tempdir, fixture["config_path"])
            with patch("projects.alphahunter.automation._runner_impl.run_sp500_nightly_outputs") as nightly_outputs:
                nightly_outputs.return_value = {
                    "summary": {"top_movers_count": 0, "top_picks_complete_count": 0, "top_picks_pending_count": 0},
                    "output_paths": {},
                }
                code = main(["--config", str(config_path), "--preview-digest", "--nightly-sp500", "--no-report-attachments"])
            manifest_path = fixture["digest"] / "email_attachment_manifest.json"
            log = json.loads((Path(tempdir) / "automation" / "latest_automation_log.json").read_text(encoding="utf-8"))
        self.assertEqual(1, code)
        self.assertFalse(manifest_path.exists())
        self.assertFalse(log["attachments_enabled"])
        self.assertEqual([], log["attachments_added"])
        self.assertEqual("requested_count_not_filled", log["status"])


def _visible_text(html: str) -> str:
    text = re.sub(r"<img\b[^>]*>", "", html)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _make_automation_config(tempdir: str, digest_config_path: Path):
    temp = Path(tempdir)
    automation = temp / "automation"
    scanner = temp / "mock_scanner.py"
    scanner.write_text(
        "import pathlib\n"
        f"out = pathlib.Path({str(temp / 'nightly')!r}); out.mkdir(parents=True, exist_ok=True)\n"
        "(out/'latest_report.json').write_text('{\"tickers_scanned\":1,\"passed_filters\":1,\"top_25\":[]}')\n"
        "(out/'latest_report.md').write_text('# Report')\n"
        "(out/'top_25.json').write_text('[]')\n"
        "(out/'run_log.json').write_text('{\"status\":\"ok\"}')\n",
        encoding="utf-8",
    )
    config = load_config()
    config["scanner_command"] = f"{sys.executable} {scanner}"
    config["nightly_output_dir"] = str(temp / "nightly")
    config["automation_output_dir"] = str(automation)
    config["email"]["dry_run"] = True
    config["email_digest"]["config_file"] = str(digest_config_path)
    config.pop("_config_path", None)
    config_path = temp / "automation_config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path, automation


if __name__ == "__main__":
    unittest.main()
