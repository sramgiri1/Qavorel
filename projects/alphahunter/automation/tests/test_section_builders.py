import json
import tempfile
import unittest

from projects.alphahunter.automation.digest.digest_data_loader import load_digest_data
from projects.alphahunter.automation.digest.section_builders import build_confirmed_watchlist_section, build_sections
from projects.alphahunter.automation.digest.digest_types import DigestCandidate, DigestDataBundle, DigestStatus
from projects.alphahunter.automation.digest.html_renderer import render_html_digest
from projects.alphahunter.automation.digest.interactive_report_renderer import render_interactive_report

from digest_test_helpers import make_digest_config


class SectionBuilderTests(unittest.TestCase):
    def test_section_builders_create_expected_sections(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
        ids = {section.section_id for section in sections}
        self.assertIn("status", ids)
        self.assertIn("smart_alerts", ids)
        self.assertIn("news_catalysts", ids)
        self.assertIn("review_queue", ids)
        self.assertIn("backtest_snapshot", ids)
        self.assertIn("provider_quality", ids)
        self.assertNotIn("directional_signals", ids)

    def test_directional_signals_section_requires_explicit_email_flag(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["sections"]["directional_signals"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
        ids = {section.section_id for section in sections}
        self.assertIn("directional_signals", ids)
        self.assertIn("executive_summary", ids)
        self.assertIn("data_quality_blocked", ids)

    def test_email_section_order_puts_executive_and_directional_before_review_alerts(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["sections"]["directional_signals"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
        ids = [section.section_id for section in sections]
        self.assertLess(ids.index("executive_summary"), ids.index("directional_signals"))
        self.assertLess(ids.index("directional_signals"), ids.index("review_queue"))
        self.assertLess(ids.index("review_queue"), ids.index("smart_alerts"))

    def test_sector_and_freshness_sections_appear_before_news(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            nightly = fixture["nightly"]
            (nightly / "sector_watchlists.json").write_text(
                json.dumps({"sectors": [{"sector_group": "AI / Datacenter", "candidate_count": 1, "catalyst_count": 1, "stale_data_count": 0, "items": [{"ticker": "TEST", "directional_signal": "WATCH", "score": 84, "catalyst_count": 1}]}], "summary": {"candidate_count": 1}}),
                encoding="utf-8",
            )
            (nightly / "sector_watchlist_summary.json").write_text(json.dumps({"candidate_count": 1, "sector_count": 1}), encoding="utf-8")
            (nightly / "freshness_summary.json").write_text(json.dumps({"freshness_status": "fresh", "price_data_status": "fresh", "fundamentals_status": "fresh", "news_status": "fresh", "provider_validation_status": "fresh", "fmp_mode": "local outputs only", "stale_candidate_count": 0}), encoding="utf-8")
            config["input_files"]["sector_watchlist_json"] = str(nightly / "sector_watchlists.json")
            config["input_files"]["sector_watchlist_summary_json"] = str(nightly / "sector_watchlist_summary.json")
            config["input_files"]["freshness_summary_json"] = str(nightly / "freshness_summary.json")
            config["sections"]["sector_watchlists"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
        ids = [section.section_id for section in sections]
        self.assertLess(ids.index("directional_signals") if "directional_signals" in ids else ids.index("executive_summary"), ids.index("sector_watchlists"))
        self.assertLess(ids.index("sector_watchlists"), ids.index("review_queue"))
        self.assertLess(ids.index("provider_quality"), ids.index("news_catalysts"))

    def test_fixture_ticker_removed_from_production_digest(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["force_production_hygiene"] = True
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["sections"]["directional_signals"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
            html = render_html_digest(bundle, sections, config)
        self.assertNotIn(">TEST<", html)
        self.assertNotIn("TEST Systems", html)

    def test_directional_main_section_limits_data_blocked_rows(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            signals = [{"ticker": f"B{i}", "signal": "DATA_BLOCKED", "signal_strength": "blocked"} for i in range(8)]
            (fixture["nightly"] / "directional_signals.json").write_text(
                json.dumps({"enabled": True, "signals": signals, "summary": {"enabled": True, "candidate_count": 8, "signal_counts": {"DATA_BLOCKED": 8}}}),
                encoding="utf-8",
            )
            (fixture["nightly"] / "directional_signal_summary.json").write_text(
                json.dumps({"enabled": True, "candidate_count": 8, "signal_counts": {"DATA_BLOCKED": 8}}),
                encoding="utf-8",
            )
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["sections"]["directional_signals"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
        directional = next(section for section in sections if section.section_id == "directional_signals")
        self.assertEqual(len(directional.items), 3)

    def test_directional_signal_note_when_generated_but_omitted(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = False
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
        ids = {section.section_id for section in sections}
        self.assertIn("directional_signal_note", ids)

    def test_directional_signals_section_includes_calibration_summary(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["sections"]["directional_signals"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
            html = render_html_digest(bundle, sections, config)
        directional = next(section for section in sections if section.section_id == "directional_signals")
        self.assertEqual(directional.summary["calibration_v2"]["signal_changed_count"], 1)
        self.assertIn("Confidence", html)
        self.assertIn("Positive signal confirmed", html)
        self.assertNotIn("calibrated positive signal", html)
        self.assertIn("Open signal report", html)

    def test_compact_directional_signals_section_before_sector_watchlists(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            nightly = fixture["nightly"]
            signals = [
                {"ticker": "BWA", "signal": "BUY", "brain_v2_score": 75.4, "confidence": 0.65, "negative_drivers": ["partial_data_fetch_warning"], "calibration_v2_enabled": True, "signal_subtype": "calibrated_buy", "confidence_explanation": {"confidence_band": "Medium", "confidence_percent": 65, "summary": "partial data warning, provider data fresh"}},
                {"ticker": "STRL", "signal": "SELL_REVIEW", "brain_v2_score": 73.0, "confidence": 0.65, "negative_drivers": ["dropped_from_top_25"], "signal_subtype": "deterioration_review", "confidence_explanation": {"confidence_band": "Medium", "confidence_percent": 65, "summary": "provider data fresh"}},
                {"ticker": "CLS", "signal": "WATCH", "brain_v2_score": 74.6, "confidence": 0.65, "signal_subtype": "near_buy", "confidence_explanation": {"confidence_band": "Medium", "confidence_percent": 65, "summary": "provider data fresh"}},
            ]
            (nightly / "directional_signals.json").write_text(json.dumps({"enabled": True, "signals": signals, "summary": {"enabled": True, "candidate_count": 3, "signal_counts": {"BUY": 1, "SELL_REVIEW": 1, "WATCH": 1, "DATA_BLOCKED": 0}}}), encoding="utf-8")
            (nightly / "directional_signal_summary.json").write_text(json.dumps({"enabled": True, "candidate_count": 3, "signal_counts": {"BUY": 1, "SELL_REVIEW": 1, "WATCH": 1, "DATA_BLOCKED": 0}}), encoding="utf-8")
            (nightly / "sector_watchlists.json").write_text(json.dumps({"sectors": [{"sector_group": "Industrial Infrastructure", "candidate_count": 1, "buy_count": 1, "watch_count": 0, "needs_review_count": 0, "sell_review_count": 0, "catalyst_count": 0, "items": [{"ticker": "BWA", "directional_signal": "BUY", "score": 75.4, "risk_flags": ["partial_data_fetch_warning"]}]}]}), encoding="utf-8")
            config["input_files"]["sector_watchlist_json"] = str(nightly / "sector_watchlists.json")
            config["_directional_signals_enabled"] = True
            config["_include_directional_signals_in_email"] = True
            config["sections"]["directional_signals"] = True
            config["sections"]["sector_watchlists"] = True
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
            html = render_html_digest(bundle, sections, config)
        ids = [section.section_id for section in sections]
        self.assertLess(ids.index("directional_signals"), ids.index("sector_watchlists"))
        self.assertIn("Buy", html)
        self.assertIn("Sell Review", html)
        self.assertIn("Watchlist Leaders", html)
        self.assertLess(html.index("Signal Highlights"), html.index("Theme Watch"))
        self.assertNotIn("Context</th>", html.split("Signal Highlights", 1)[1].split("Theme Watch", 1)[0])

    def test_alert_breakdown_is_rendered(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
            html = render_html_digest(bundle, sections, fixture["config"])
        alerts = next(section for section in sections if section.section_id == "smart_alerts")
        self.assertEqual(alerts.summary["total"], 30)
        self.assertEqual(alerts.summary["watch_info"], 29)
        self.assertIn("Alerts: 30 total", html)
        self.assertIn("29 watch/info", html)

    def test_sector_context_and_counts_are_informative(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            nightly = fixture["nightly"]
            (nightly / "sector_watchlists.json").write_text(
                json.dumps(
                    {
                        "sectors": [
                            {
                                "sector_group": "Industrial Infrastructure",
                                "candidate_count": 3,
                                "buy_count": 1,
                                "watch_count": 1,
                                "needs_review_count": 1,
                                "sell_review_count": 0,
                                "catalyst_count": 0,
                                "stale_data_count": 0,
                                "items": [
                                    {"ticker": "BWA", "directional_signal": "BUY", "score": 75.4, "risk_flags": ["partial_data_fetch_warning"]},
                                    {"ticker": "SANM", "directional_signal": "NEEDS_REVIEW", "score": 77.7, "risk_flags": ["negative_free_cash_flow"]},
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            fixture["config"]["input_files"]["sector_watchlist_json"] = str(nightly / "sector_watchlists.json")
            fixture["config"]["sections"]["sector_watchlists"] = True
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
            html = render_html_digest(bundle, sections, fixture["config"])
            interactive = render_interactive_report(bundle, sections, fixture["config"])
        sector = next(section for section in sections if section.section_id == "sector_watchlists")
        contexts = [item["context_summary"] for item in sector.items[0]["items"]]
        self.assertTrue(all(context != "risk" for context in contexts))
        self.assertIn("1 Buy", html)
        self.assertIn("no high-confidence catalyst", html)
        self.assertIn("Themes", interactive)
        self.assertIn("Partial data warning", interactive)
        self.assertIn("Negative free cash flow", interactive)

    def test_provider_status_and_freshness_wording_are_human_readable(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            nightly = fixture["nightly"]
            (nightly / "provider_validation.json").write_text(json.dumps({"validation_status": "passed_with_warnings"}), encoding="utf-8")
            (nightly / "freshness_summary.json").write_text(
                json.dumps(
                    {
                        "critical_data_status": "fresh",
                        "optional_data_status": "unknown",
                        "price_data_status": "fresh",
                        "fundamentals_status": "fresh",
                        "provider_validation_status": "fresh",
                        "fmp_mode": "local outputs only",
                        "critical_stale_candidate_count": 0,
                        "optional_unknown_candidate_count": 25,
                        "news_unknown_candidate_count": 25,
                    }
                ),
                encoding="utf-8",
            )
            fixture["config"]["input_files"]["freshness_summary_json"] = str(nightly / "freshness_summary.json")
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
            html = render_html_digest(bundle, sections, fixture["config"])
            interactive = render_interactive_report(bundle, sections, fixture["config"])
        self.assertIn("Provider Warning", html)
        self.assertNotIn("Raw provider status", html)
        self.assertNotIn("passed_with_warnings", html)
        self.assertIn("Provider detail", interactive)
        self.assertNotIn("passed_with_warnings", interactive)
        self.assertIn("optional catalyst data unavailable for 25", html)
        self.assertIn("Signal-blocking stale data", html)

    def test_high_risk_reason_is_risk_specific(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            nightly = fixture["nightly"]
            candidate = {"ticker": "SANM", "score": 80, "confidence": 0.65, "risk_flags": ["negative_free_cash_flow"], "brain_v2": {"brain_v2_score": 80, "confidence": 0.65, "explanation": {"score_change_summary": "New entrant into the Top 25 versus prior state."}}}
            (nightly / "brain_v2_top_25.json").write_text(json.dumps([candidate]), encoding="utf-8")
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
        high_risk = next(section for section in sections if section.section_id == "high_risk")
        self.assertIn("Negative free cash flow", high_risk.items[0]["main_reason"])
        self.assertNotIn("New entrant", high_risk.items[0]["main_reason"])

    def test_news_unknown_copy_is_distinct_from_scan_completed_copy(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            config = fixture["config"]
            config["input_files"]["news_summary_json"] = str(fixture["nightly"] / "missing_news_summary.json")
            config["input_files"]["catalysts_json"] = str(fixture["nightly"] / "missing_catalysts.json")
            bundle = load_digest_data(config)
            sections = build_sections(bundle, config)
        news = next(section for section in sections if section.section_id == "news_catalysts")
        self.assertIn("News freshness is unknown", news.empty_message)

        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            (fixture["nightly"] / "catalysts.json").write_text("[]", encoding="utf-8")
            (fixture["nightly"] / "news_summary.json").write_text(json.dumps({"generated_at": "2026-05-31T12:00:00Z", "catalyst_count": 0}), encoding="utf-8")
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
        news = next(section for section in sections if section.section_id == "news_catalysts")
        self.assertIn("News scan completed", news.empty_message)

    def test_review_first_reasons_are_candidate_specific(self):
        with tempfile.TemporaryDirectory() as tempdir:
            fixture = make_digest_config(tempdir)
            nightly = fixture["nightly"]
            review_rows = [
                {"ticker": "AAA", "priority_score": 90, "bucket_names": ["new_entrants", "breakout_watch"], "risk_flags": ["negative_free_cash_flow"]},
                {"ticker": "BBB", "priority_score": 80, "bucket_names": ["rising_candidates", "volume_surge_watch"], "risk_flags": ["partial_data_fetch_warning"]},
            ]
            candidates = [
                {"ticker": "AAA", "score": 80, "confidence": 0.7, "risk_flags": ["negative_free_cash_flow"], "brain_v2": {"brain_v2_score": 80}},
                {"ticker": "BBB", "score": 68, "confidence": 0.65, "risk_flags": ["partial_data_fetch_warning"], "brain_v2": {"brain_v2_score": 68}},
            ]
            (nightly / "review_queue.json").write_text(json.dumps(review_rows), encoding="utf-8")
            (nightly / "brain_v2_top_25.json").write_text(json.dumps(candidates), encoding="utf-8")
            bundle = load_digest_data(fixture["config"])
            sections = build_sections(bundle, fixture["config"])
        review = next(section for section in sections if section.section_id == "review_queue")
        reasons = [item["why_review_now"] for item in review.items]
        self.assertEqual(len(set(reasons)), len(reasons))

    def test_confirmed_watchlist_does_not_use_new_entrant_reason(self):
        bundle = DigestDataBundle(
            generated_at="2026-05-31T12:00:00Z",
            status=DigestStatus(generated_at="2026-05-31T12:00:00Z"),
            candidates=[
                DigestCandidate(
                    ticker="ABC",
                    brain_v2_score=80,
                    confidence=0.7,
                    bucket_names=["confirmed_watchlist"],
                    main_reason="New entrant into the Top 25 versus prior state.",
                )
            ],
        )
        section = build_confirmed_watchlist_section(bundle, 5)
        self.assertFalse(any("new entrant" in item["main_reason"].lower() for item in section.items))


if __name__ == "__main__":
    unittest.main()
