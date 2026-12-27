from pathlib import Path

from projects.alphahunter.reporting.copy_labels import humanize_flag, provider_status_to_human
from projects.alphahunter.reporting.copy_simplifier import (
    caveats_to_bullets,
    confidence_to_short_text,
    manual_checks_to_bullets,
    reason_to_bullets,
    risk_reason_to_bullets,
    technical_reason_to_bullets,
)
from projects.alphahunter.reporting.report_copy_quality import run_report_copy_quality


def test_humanize_flag_known_values():
    assert humanize_flag("partial_data_fetch_warning") == "Partial data warning"
    assert humanize_flag("negative_free_cash_flow") == "Negative free cash flow"
    assert humanize_flag("high_debt_to_equity") == "High debt-to-equity"


def test_signal_reasons_convert_to_bullets():
    sell = reason_to_bullets("Prior SELL_REVIEW is preserved because deterioration context remains and positive evidence has not clearly offset it.", {"signal": "SELL_REVIEW"})
    needs = reason_to_bullets("Evidence is mixed or data reliability is not high enough for a positive signal.", {"signal": "NEEDS_REVIEW"})
    buy = reason_to_bullets("Calibrated BUY: score, evidence, reliability, and confidence meet the local-output threshold with only limited moderate risk.", {"signal": "BUY"})

    assert "Deterioration risk remains." in sell
    assert "Positive and risk evidence are mixed." in needs
    assert "Score and evidence cleared the threshold." in buy


def test_confidence_caveats_and_manual_checks_are_compact():
    context = {"confidence_band": "Medium", "confidence_percent": 65, "summary": "partial data warning, no completed outcome windows, provider data fresh, no high-confidence catalyst available"}
    assert confidence_to_short_text(context) == "Medium 65%"
    assert caveats_to_bullets(context["summary"]) == [
        "Some fields are incomplete.",
        "Outcome tracking is still warming up.",
        "Provider data is fresh.",
        "No strong catalyst was found.",
    ]
    assert manual_checks_to_bullets(["review latest report", "inspect risk flags", "verify provider quality"]) == [
        "Review candidate details.",
        "Check risk flags.",
        "Confirm provider quality.",
    ]


def test_technical_summaries_convert_to_bullets():
    overextended = technical_reason_to_bullets("Overextended risk: RSI is above 80 (91.9); Stoch RSI is pinned near the upper range; price is above the upper Bollinger band.")
    deterioration = technical_reason_to_bullets("Deterioration risk: MACD is negative or deteriorating, volume flow is weakening.")

    assert "RSI is very high at 80." in overextended or "RSI is very high at 91.9." in overextended
    assert "Stoch RSI is near the top of its range." in overextended
    assert "Price is above the upper Bollinger band." in overextended
    assert "MACD is weakening." in deterioration
    assert "Volume flow is weakening." in deterioration


def test_risk_reason_and_provider_status_are_humanized():
    summary, bullets = risk_reason_to_bullets(["negative_free_cash_flow"])
    assert summary == "Cash-flow risk needs review."
    assert "Free cash flow is negative." in bullets
    assert provider_status_to_human("passed_with_warnings") == "Warning"


def test_report_copy_quality_detects_long_cells_and_repeated_caveats(tmp_path):
    long_text = "This is a very long cell without any bullet or detail formatting " * 5
    repeated = "partial data warning, no completed outcome windows, provider data fresh, no high-confidence catalyst available"
    email = tmp_path / "email.html"
    interactive = tmp_path / "interactive.html"
    email.write_text(
        f"<div>S&P 500 Top Setups</div><div>Emerging Leaders / Pre-Breakout Watch</div><div>Latest news</div><table><tr><td>{long_text}</td></tr><tr><td>{repeated}</td></tr></table>",
        encoding="utf-8",
    )
    interactive.write_text("<table>" + "".join(f"<tr><td>{repeated}</td></tr>" for _ in range(6)) + "</table>", encoding="utf-8")
    (tmp_path / "latest_email_digest.txt").write_text("S&P 500 Top Setups\nEmerging Leaders / Pre-Breakout Watch\n", encoding="utf-8")

    result = run_report_copy_quality(email_html=email, interactive_html=interactive, output_dir=tmp_path)

    assert result["status"] == "passed_with_warnings"
    assert result["long_cells"]
    assert result["repeated_caveats"]
    assert Path(result["output_paths"]["json"]).exists()
    assert Path(result["output_paths"]["markdown"]).exists()


def test_report_copy_quality_checks_enterprise_branding(tmp_path):
    email = tmp_path / "latest_email_digest.html"
    interactive = tmp_path / "latest_interactive_report.html"
    email.write_text(
        """
        <html><body>
          <div class="hero" style="text-align:center">
            <div>Qavorel</div>
            <div>Market Brief</div>
            <div>Generated May 31, 2026, 3:47 PM ET</div>
          </div>
          <a data-cta="true">Attached reports</a>
          <div>S&P 500 Top Setups</div>
          <div>Emerging Leaders / Pre-Breakout Watch</div>
          <div>Latest news</div>
          <table><tr><td>Provider status</td><td>Warning</td></tr></table>
        </body></html>
        """,
        encoding="utf-8",
    )
    interactive.write_text(
        """
        <html><body>
          <header class="hero" style="text-align:center">
            <div>Qavorel</div>
            <div>Market Brief</div>
            <div>Qavorel Research Console</div>
            <div>Generated May 31, 2026, 3:47 PM ET</div>
          </header>
          <table><tr><td>Data mode</td><td>Saved Data Mode</td></tr></table>
        </body></html>
        """,
        encoding="utf-8",
    )

    result = run_report_copy_quality(email_html=email, interactive_html=interactive, output_dir=tmp_path)

    assert result["status"] in {"passed", "passed_with_warnings"}
    assert result["branding_checks"]["email_contains_qavorel_brief"]
    assert result["branding_checks"]["interactive_contains_qavorel_research_console"]


def test_report_copy_quality_detects_old_branding(tmp_path):
    email = tmp_path / "latest_email_digest.html"
    interactive = tmp_path / "latest_interactive_report.html"
    old = "<html><body><div class='hero'>AlphaHunter Pre-Market Brief Nightly scanner research summary</div><table><tr><td>passed_with_warnings</td></tr></table></body></html>"
    email.write_text(old, encoding="utf-8")
    interactive.write_text(old, encoding="utf-8")

    result = run_report_copy_quality(email_html=email, interactive_html=interactive, output_dir=tmp_path)

    assert result["status"] == "failed"
    assert any("banned visible phrase" in warning for warning in result["warnings"])
    assert any("raw provider status" in warning for warning in result["warnings"])


def test_report_copy_quality_detects_emerging_card_visibility_mismatch(tmp_path):
    email = tmp_path / "latest_email_digest.html"
    interactive = tmp_path / "latest_interactive_report.html"
    email.write_text(
        """
        <html><body>
          <div class="hero" style="text-align:center">
            <img src="cid:qavorel-sp500-banner" alt="Qavorel S&P 500 Nightly Brief">
            <div>Generated June 2, 2026, 6:30 AM ET</div>
          </div>
          <section>
            <p>Today's S&P 500 nightly brief separates movers, setups, and emerging leaders.</p>
            <h2>S&P 500 Top Movers</h2>
            <p>Mover Window. Follow-through watch. Fade watch.</p>
            <h2>S&P 500 Top Setups</h2>
            <p>Target 1. Why This Made Top 5. Why Watch, Not Buy. Data Freshness. Latest news.</p>
            <h2>Emerging Leaders / Pre-Breakout Watch</h2>
            <article>
              <h3>Emerging Leader 01 - Pre-Breakout Base</h3>
              <p>Breakout Level. Distance. Entry Zone. Target 1. Target 2. Invalidation. Reward/Risk.</p>
              <h4>Why It Matters</h4>
              <p>Old bullet-only card.</p>
              <h4>Caution</h4>
              <h4>Next Checks</h4>
            </article>
            <h2>Risk Desk</h2>
            <p>Risk desk is scoped to movers and setups. Time Horizon. Activation Trigger. Review Signals. Setup Quality. Price vs Entry. Event Risk. Sector Mix. Mover / Pick Overlap.</p>
            <h2>Attached Reports</h2>
          </section>
          <a data-cta="true">Attached reports</a>
        </body></html>
        """,
        encoding="utf-8",
    )
    interactive.write_text(
        """
        <html><body>
          <header class="hero" style="text-align:center">
            <div>Qavorel Research Console</div>
            <div>Generated June 2, 2026, 6:30 AM ET</div>
          </header>
        </body></html>
        """,
        encoding="utf-8",
    )

    result = run_report_copy_quality(email_html=email, interactive_html=interactive, output_dir=tmp_path)

    messages = list(result.get("errors") or []) + list(result.get("warnings") or [])
    assert result["status"] in {"failed", "passed_with_warnings"}
    assert any(
        "plan snapshot" in item or "old bullet-only" in item or "Emerging Leaders" in item
        for item in messages
    )
