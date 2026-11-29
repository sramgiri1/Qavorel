"""Quality checks for single ticker analysis artifacts."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import brand_metadata


def quality_payload(payload: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = list(payload.get("warnings", []))
    resolution = payload.get("ticker_resolution", {})
    quote = payload.get("quote", {})
    ohlcv = payload.get("ohlcv_summary", {})
    setup = payload.get("setup_plan", {})
    charts = payload.get("charts", {}).get("charts", []) if isinstance(payload.get("charts"), dict) else []
    news = payload.get("news_catalyst", {})
    validation = payload.get("ticker_validation_status", {}) if isinstance(payload.get("ticker_validation_status"), dict) else {}
    if not validation:
        failures.append("validation_status_object_missing")
    else:
        if not validation.get("validation_status"):
            failures.append("validation_status_missing")
        if validation.get("validation_status") == "failed" and not validation.get("first_failed_rule"):
            failures.append("first_failed_rule_missing")
        failures.extend(str(item) for item in validation.get("calculation_errors", []) if item)
        if validation.get("fatal_errors") and not validation.get("manual_review_required"):
            failures.append("manual_review_false_with_validation_failure")
    if not resolution.get("resolved_symbol"):
        failures.append("ticker_unresolved")
    if not quote.get("current_price"):
        failures.append("quote_missing")
    if not ohlcv.get("bar_count"):
        failures.append("ohlcv_missing")
    if setup.get("plan_status") == "complete":
        for field in ["ideal_entry_low", "ideal_entry_high", "target_1", "target_2", "invalidation_level"]:
            if setup.get(field) is None:
                failures.append(f"setup_complete_missing_{field}")
    elif any(setup.get(field) is not None for field in ["ideal_entry_low", "target_1", "target_2", "invalidation_level"]):
        failures.append("setup_levels_shown_without_complete_plan")
    for chart in charts:
        if not chart.get("source_label"):
            failures.append(f"{chart.get('name')}:chart_source_label_missing")
        meta = chart.get("metadata", {}) if isinstance(chart.get("metadata"), dict) else {}
        for key in ["has_visible_title", "has_axis_labels", "has_legend", "has_source_footer", "standalone_readable"]:
            if meta.get(key) is not True:
                failures.append(f"{chart.get('name')}:{key}_missing")
        path = Path(str(chart.get("path") or ""))
        if not path.exists():
            failures.append(f"{chart.get('name')}:chart_file_missing")
    tearsheet = payload.get("tearsheet", {}) if isinstance(payload.get("tearsheet"), dict) else {}
    if payload.get("request", {}).get("include_charts") is not False:
        if not Path(str(tearsheet.get("path") or "")).exists():
            failures.append("combined_tearsheet_missing")
        tmeta = tearsheet.get("metadata", {}) if isinstance(tearsheet.get("metadata"), dict) else {}
        for key in ["has_header", "has_ticker", "has_generated_at", "has_price_panel", "has_fibonacci_panel", "has_rsi_panel", "has_relative_strength_panel", "has_sentiment_panel", "has_risk_panel"]:
            if tmeta.get(key) is not True:
                failures.append(f"tearsheet_{key}_missing")
    verdict = payload.get("verdict", {})
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    if not semantics:
        failures.append("decision_semantics_missing")
    else:
        for field in ["trend_view", "trade_action", "execution_readiness", "stop_framework", "reward_risk_framework", "event_reaction", "volatility_profile", "precision_policy"]:
            if not semantics.get(field):
                failures.append(f"decision_semantics_{field}_missing")
        rr = semantics.get("reward_risk_framework", {}) if isinstance(semantics.get("reward_risk_framework"), dict) else {}
        if rr.get("displayed_rr") is not None and not rr.get("displayed_rr_basis"):
            failures.append("rr_without_stop_type")
    for field in ["trend_view", "setup_action", "execution_readiness", "reason_summary"]:
        if not verdict.get(field):
            failures.append(f"verdict_{field}_missing")
    if not verdict.get("bullish_case"):
        failures.append("bullish_verdict_reasons_missing")
    if not verdict.get("bearish_case"):
        failures.append("bearish_verdict_reasons_missing")
    sentiment = payload.get("sentiment_evidence", {})
    if not sentiment.get("sentiment_gate_status"):
        failures.append("market_sector_sentiment_missing")
    if news.get("status") == "unavailable" and news.get("news_gate_status") == "passed":
        failures.append("news_unavailable_marked_clean")
    if news.get("severe_negative_count") and not any(item.get("headline") and item.get("source") for item in news.get("top_headlines", [])):
        failures.append("severe_negative_without_headline_source")
    if not payload.get("source_confidence"):
        failures.append("source_confidence_missing")
    safety = payload.get("safety_status", {})
    if not safety or safety.get("research_only") is not True:
        failures.append("safety_status_missing")
    if payload.get("broker_preview_called") or payload.get("broker_place_called"):
        failures.append("broker_preview_or_place_called")
    fundamentals = payload.get("fundamentals", {})
    fundamental_grade = payload.get("fundamental_grade", {})
    for field in ["growth_grade", "profitability_grade", "valuation_grade", "balance_sheet_grade", "composite_fundamental_grade"]:
        if field not in fundamental_grade:
            failures.append(f"fundamental_{field}_missing")
    if "qavorel_score_stack" not in payload:
        failures.append("qavorel_score_stack_missing")
    earnings = payload.get("earnings_event", {}) if isinstance(payload.get("earnings_event"), dict) else {}
    generated_date = str(payload.get("generated_at") or "")[:10]
    next_earnings = str(earnings.get("next_earnings_date") or "")
    if generated_date and next_earnings and next_earnings < generated_date:
        failures.append("past_next_earnings_treated_as_upcoming")
    if earnings.get("event_data_status") == "stale_provider_date" and earnings.get("event_gate_blocks_execution"):
        failures.append("past_earnings_date_blocks_as_future_event")
    rr_validation = validation.get("reward_risk_validation", {}) if isinstance(validation.get("reward_risk_validation"), dict) else {}
    if rr_validation.get("calculation_errors"):
        failures.append("reward_risk_self_consistency_failed")
    if setup.get("plan_status") == "complete" and not setup.get("reward_risk_basis"):
        failures.append("rr_basis_missing")
    non_meaningful = set(fundamentals.get("non_meaningful_metrics") or [])
    labels = fundamentals.get("valuation_display_labels", {}) if isinstance(fundamentals.get("valuation_display_labels"), dict) else {}
    for metric in ["peg", "enterprise_to_ebitda", "trailing_pe", "forward_pe"]:
        if metric in non_meaningful and labels.get(metric) != "n/m":
            failures.append(f"invalid_multiple_not_displayed_nm:{metric}")
    if fundamentals.get("debt_to_equity") is not None and not fundamentals.get("debt_to_equity_unit"):
        failures.append("debt_equity_unit_missing")
    if str(fundamental_grade.get("gaap_profitability_grade") or "").upper() == "A":
        if any(_num(fundamentals.get(key)) is not None and _num(fundamentals.get(key)) < 0 for key in ["net_margin", "operating_margin", "return_on_equity", "return_on_assets"]):
            failures.append("profitability_grade_a_with_negative_gaap")
    if str(fundamental_grade.get("composite_fundamental_grade") or "").upper() == "A":
        if any(_num(fundamentals.get(key)) is not None and _num(fundamentals.get(key)) < 0 for key in ["net_margin", "operating_margin"]):
            failures.append("composite_grade_a_without_gaap_profitability_caveat")
    for key in ["analyst_forecasts", "ownership_profile", "peer_comparison", "execution_readiness_detail"]:
        if key not in payload:
            failures.append(f"{key}_missing")
    if setup.get("plan_status") == "complete":
        if setup.get("invalidation_distance_pct") is None or not setup.get("stop_realism_label"):
            failures.append("stop_realism_fields_missing")
        try:
            has_separate_tactical = setup.get("tactical_invalidation") is not None and setup.get("reward_risk_basis") == "tactical_stop"
            if float(setup.get("invalidation_distance_pct")) > 20 and setup.get("invalidation_type") != "structural" and not has_separate_tactical:
                failures.append("wide_invalidation_not_marked_structural")
            if float(setup.get("reward_risk_from_current") or 0) < 1.5 and "weak" not in str(setup.get("risk_action_impact", "")).lower() and "analysis only" not in str(setup.get("risk_action_impact", "")).lower():
                failures.append("weak_rr_action_impact_missing")
        except Exception:
            pass
    email_html = Path(str(payload.get("email_result", {}).get("html_path") or ""))
    if email_html.is_file():
        email_text = email_html.read_text(encoding="utf-8", errors="ignore")
        if _has_local_path(email_text):
            failures.append("local_path_in_ticker_email")
        if _has_false_precision(email_text):
            failures.append("false_precision_in_ticker_email")
        if "cid:qavorel-ticker-tearsheet-" not in email_text.lower() and payload.get("attachment_manifest", {}).get("policy", {}).get("inline_tearsheet"):
            failures.append("inline_tearsheet_missing_from_email")
    report_html = Path(str(payload.get("output_paths", {}).get("html") or ""))
    if report_html.is_file():
        report_text = report_html.read_text(encoding="utf-8", errors="ignore")
        if _has_false_precision(report_text):
            failures.append("false_precision_in_ticker_report")
        failures.extend(_research_page_failures(report_text, payload))
    manifest = payload.get("attachment_manifest", {}) if isinstance(payload.get("attachment_manifest"), dict) else {}
    if manifest:
        policy = manifest.get("policy", {})
        roles = [item.get("role") for item in manifest.get("attachments", [])]
        if policy.get("attachments_enabled") and policy.get("attach_combined_tearsheet") and "combined_tearsheet" not in roles:
            failures.append("attachment_manifest_missing_tearsheet")
        if policy.get("attachments_enabled") and policy.get("attach_pdf_report") and "pdf_report" not in roles:
            failures.append("attachment_manifest_missing_pdf_report")
        if policy.get("attachments_enabled") and policy.get("attach_self_contained_html") and "self_contained_html" not in roles:
            failures.append("attachment_manifest_missing_self_contained_html")
        if not policy.get("attach_individual_chart_images") and "individual_chart" in roles:
            failures.append("individual_chart_attached_by_default")
        for item in manifest.get("attachments", []):
            filename = str(item.get("filename") or "")
            ticker = str(manifest.get("ticker") or resolution.get("resolved_symbol") or "")
            if not re.match(rf"^Qavorel_{re.escape(ticker)}_Ticker_(Tearsheet|Report|Data)_[0-9]{{8}}\.(png|pdf|html|zip|json|md)$", filename):
                failures.append(f"unsafe_attachment_filename:{filename}")
            if item.get("role") == "pdf_report":
                path = Path(str(item.get("path") or ""))
                if not path.exists() or path.read_bytes()[:5] != b"%PDF-":
                    failures.append("pdf_report_invalid_or_missing")
            if item.get("role") == "self_contained_html":
                report_text = Path(str(item.get("path") or "")).read_text(encoding="utf-8", errors="ignore") if Path(str(item.get("path") or "")).exists() else ""
                if _has_local_path(report_text):
                    failures.append("local_path_in_self_contained_report")
                if "data:image/png;base64," not in report_text.lower():
                    failures.append("self_contained_report_missing_embedded_images")
    if fundamentals.get("status") != "available":
        warnings.append("fundamentals_unavailable")
    if not validation.get("missing_inputs") and _sections_have_unavailable(payload):
        failures.append("missing_inputs_none_while_sections_unavailable")
    if validation.get("validation_status") in {"failed", "warning"} and not (validation.get("warnings") or validation.get("fatal_errors") or validation.get("missing_inputs")):
        failures.append("warnings_none_while_validation_not_passed")
    if news.get("status") in {"unavailable", "disabled"}:
        warnings.append("news_unavailable")
    if ohlcv.get("bar_count", 0) < 200:
        warnings.append("not_enough_bars_for_200_sma")
    if (payload.get("technical_indicators", {}).get("rsi_14") or 0) > 70:
        warnings.append("rsi_overbought")
    return {
        **brand_metadata(),
        "status": "failed" if failures else "passed_with_warnings" if warnings else "passed",
        "failures": failures,
        "warnings": sorted(set(warnings)),
        "ticker": resolution.get("resolved_symbol"),
    }


def write_quality_outputs(payload: dict[str, Any], output_dir: Path) -> dict[str, str]:
    quality = quality_payload(payload)
    json_path = output_dir / "latest_ticker_analysis_quality.json"
    html_path = output_dir / "latest_ticker_analysis_quality.html"
    json_path.write_text(json.dumps(quality, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_quality_html(quality), encoding="utf-8")
    return {"quality_json": str(json_path), "quality_html": str(html_path), "quality_status": quality["status"]}


def _quality_html(payload: dict[str, Any]) -> str:
    failures = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("failures", [])) or "<li>None</li>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None</li>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Ticker Analysis Quality</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827} .bad{color:#b91c1c}.warn{color:#92400e}</style></head><body>"
        f"<h1>Qavorel Ticker Analysis Quality - {html.escape(str(payload.get('ticker') or ''))}</h1>"
        f"<p>Status: <strong>{html.escape(str(payload.get('status')))}</strong></p>"
        f"<h2 class='bad'>Failures</h2><ul>{failures}</ul><h2 class='warn'>Warnings</h2><ul>{warnings}</ul></body></html>"
    )


def _has_local_path(text: str) -> bool:
    lower = text.lower()
    return "file://" in lower or "/users/" in lower or "projects/alphahunter/output" in lower


def _has_false_precision(text: str) -> bool:
    return bool(re.search(r"\$\d+\.\d{3,}|\b(?:Entry|Target|Invalidation|Current|Stop)[^<]{0,120}\d+\.\d{3,}", text or "", re.IGNORECASE))


def _research_page_failures(text: str, payload: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    lower = text.lower()
    required_sections = {
        "overview": "ticker_page_lacks_overview",
        "validation": "ticker_page_lacks_validation_status",
        "verdict": "ticker_page_lacks_qavorel_verdict",
        "charts": "ticker_page_lacks_chart_section",
        "setup": "ticker_page_lacks_setup_plan",
        "analyst": "ticker_page_lacks_analyst_section",
        "financials": "ticker_page_lacks_financial_valuation_section",
        "news": "ticker_page_lacks_news_catalyst_section",
        "earnings": "ticker_page_lacks_earnings_event_section",
        "sentiment": "ticker_page_lacks_market_sector_section",
        "ownership": "ticker_page_lacks_ownership_section",
        "bulls-bears": "ticker_page_lacks_bulls_bears_section",
        "peers": "ticker_page_lacks_peer_comparison",
        "execution": "ticker_page_lacks_execution_readiness",
        "sources": "ticker_page_lacks_source_confidence",
    }
    for section_id, failure in required_sections.items():
        if f"id='{section_id}'" not in lower and f'id="{section_id}"' not in lower:
            failures.append(failure)
    required_text = [
        ("qavorel score stack", "ticker_page_lacks_qavorel_score_stack"),
        ("analyst forecasts", "ticker_page_lacks_analyst_heading"),
        ("financials / valuation", "ticker_page_lacks_financial_heading"),
        ("news &amp; catalysts", "ticker_page_lacks_news_heading"),
        ("bulls vs bears", "ticker_page_lacks_bulls_bears_heading"),
        ("execution readiness", "ticker_page_lacks_execution_heading"),
        ("source confidence", "source_confidence_missing"),
    ]
    for needle, failure in required_text:
        if needle not in lower:
            failures.append(failure)
    if _has_local_path(text):
        failures.append("local_path_in_ticker_report")
    if re.search(r"\bNews:\s*passed\b", text, re.IGNORECASE):
        failures.append("shallow_news_passed_label_in_ticker_report")
    if "{'" in text or "{&#x27;" in text or re.search(r"\{['\"][A-Za-z_]+['\"]\s*:", text):
        failures.append("raw_python_dict_in_ticker_report")
    if "tipranks" in lower or "smart score" in lower:
        failures.append("disallowed_third_party_branding")
    if "place order" in lower or "place-order" in lower or "production place" in lower:
        failures.append("ticker_page_contains_order_place_control")
    if "validation status" not in lower:
        failures.append("ticker_page_lacks_validation_status")
    analyst = payload.get("analyst_forecasts", {}) if isinstance(payload.get("analyst_forecasts"), dict) else {}
    if analyst.get("status") == "available" and (not analyst.get("provider") or not analyst.get("freshness")):
        failures.append("analyst_targets_missing_provider_freshness")
    fundamentals = payload.get("fundamentals", {}) if isinstance(payload.get("fundamentals"), dict) else {}
    if fundamentals.get("status") == "available" and (not fundamentals.get("provider") or not fundamentals.get("freshness")):
        failures.append("financial_metrics_missing_provider_freshness")
    if "unavailable - manual review required" not in lower and payload.get("news_catalyst", {}).get("status") == "unavailable":
        failures.append("unavailable_news_not_marked_manual_review")
    return failures


def _sections_have_unavailable(payload: dict[str, Any]) -> bool:
    for key in ["peer_comparison", "analyst_forecasts", "ownership_profile", "fibonacci", "relative_strength"]:
        section = payload.get(key)
        if isinstance(section, dict):
            if section.get("status") == "unavailable":
                return True
            if any(str(value).lower() == "unavailable" for value in section.values() if isinstance(value, str)):
                return True
    return False
