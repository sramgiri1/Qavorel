"""Email templates and safety checks for Qavorel automation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from projects.alphahunter.branding.brand import MARKET_BRIEF_NAME, PRODUCT_BRAND

DISCLAIMER = (
    "This scanner output is for research purposes only and is not investment advice. "
    "It does not recommend buying, selling, or holding any security. "
    "Scores are based on available data and may be incomplete or incorrect."
)

BANNED_TERMS = [
    "buy",
    "sell",
    "guaranteed",
    "sure thing",
    "skyrocket",
    "moonshot",
    "financial advice",
    "next nvidia",
    "next sandisk",
    "risk-free",
    "will outperform",
]


def success_subject(config: dict[str, Any], run_date: str) -> str:
    return f"{config['email'].get('subject_prefix', PRODUCT_BRAND)}: Market brief report - {run_date}"


def failure_subject(config: dict[str, Any], run_date: str) -> str:
    return f"{config['email'].get('subject_prefix', PRODUCT_BRAND)}: Analysis failed - {run_date}"


def render_success_email(report_json: dict[str, Any], report_markdown: str, config: dict[str, Any], output_paths: dict[str, str]) -> str:
    top_n = int(config.get("report", {}).get("include_top_n_in_body", 10))
    top = report_json.get("top_25", [])[:top_n]
    lines = [
        f"{MARKET_BRIEF_NAME} completed.",
        "",
        f"Run timestamp: {report_json.get('generated_at')}",
        f"Tickers scanned: {report_json.get('tickers_scanned')}",
        f"Passed filters: {report_json.get('passed_filters')}",
        f"Failed filters: {report_json.get('failed_filters')}",
        "",
        f"Top {len(top)} research candidates:",
        "",
        "| Rank | Ticker | Company | Score | Confidence | Main reason | Main risk |",
        "| ---: | --- | --- | ---: | ---: | --- | --- |",
    ]
    for rank, candidate in enumerate(top, start=1):
        main_reason = (candidate.get("reasons") or ["ranked by scanner"])[0]
        main_risk = (candidate.get("risk_flags") or ["none_flagged"])[0]
        lines.append(f"| {rank} | {candidate['ticker']} | {candidate['company_name']} | {candidate['score']:.2f} | {candidate['confidence']:.2f} | {main_reason} | {main_risk} |")
    lines.extend([
        "",
        "Output files:",
        *[f"- {key}: {path}" for key, path in output_paths.items()],
        "",
        "Risk warning summary:",
        *_summary_lines(top, "risk_flags"),
        "",
        "Missing data summary:",
        *_summary_lines(top, "missing_data"),
        *_alert_summary_lines(report_json),
        *_outcome_summary_lines(report_json),
        *_triage_summary_lines(report_json),
        "",
        DISCLAIMER,
        "",
    ])
    body = "\n".join(lines)
    if contains_banned_language(body):
        raise ValueError("success email contains banned recommendation language outside the required disclaimer")
    return body


def render_failure_email(run_timestamp: str, failure_stage: str, error_summary: str, log_path: str, previous_report_available: bool) -> str:
    body = "\n".join([
        f"{MARKET_BRIEF_NAME} did not complete successfully.",
        "",
        f"Run timestamp: {run_timestamp}",
        f"Failure stage: {failure_stage}",
        f"Error summary: {error_summary}",
        f"Log path: {log_path}",
        f"Previous report available: {previous_report_available}",
        "",
        "Recommended next action: inspect the automation log and rerun with dry-run or force mode after resolving the issue.",
        "",
        DISCLAIMER,
        "",
    ])
    if contains_banned_language(body):
        raise ValueError("failure email contains banned recommendation language outside the required disclaimer")
    return body


def render_test_email(config: dict[str, Any]) -> tuple[str, str]:
    today = datetime.now().date().isoformat()
    subject = f"{config['email'].get('subject_prefix', PRODUCT_BRAND)}: Test email - {today}"
    body = "\n".join([
        f"{PRODUCT_BRAND} email configuration test.",
        "",
        "If you received this message, SMTP delivery is configured for the pre-market scanner.",
        "",
        DISCLAIMER,
        "",
    ])
    return subject, body


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(DISCLAIMER, "").lower()
    return any(term in cleaned for term in BANNED_TERMS)


def _summary_lines(candidates: list[dict[str, Any]], field: str) -> list[str]:
    lines = []
    for candidate in candidates:
        values = candidate.get(field) or []
        if values:
            lines.append(f"- {candidate['ticker']}: {', '.join(str(value) for value in values[:3])}")
    return lines or ["- none_flagged"]


def _outcome_summary_lines(report_json: dict[str, Any]) -> list[str]:
    summary = report_json.get("outcome_summary") or {}
    if not summary:
        return []
    return [
        "",
        "Outcome tracking summary:",
        f"- Tracked candidates: {summary.get('tracked_candidate_count', 0)}",
        f"- New selections: {summary.get('new_selections_today', 0)}",
        f"- Matured 1-day outcomes: {(summary.get('completed_windows') or {}).get('one_day', 0)}",
        f"- Matured 1-week outcomes: {(summary.get('completed_windows') or {}).get('one_week', 0)}",
        f"- Best current tracked candidate: {_candidate_summary(summary.get('best_current_candidate'))}",
        f"- Weakest current tracked candidate: {_candidate_summary(summary.get('weakest_current_candidate'))}",
        f"- Full outcome report: {report_json.get('outcome_report_path', 'n/a')}",
    ]


def _candidate_summary(value: dict[str, Any] | None) -> str:
    if not value:
        return "n/a"
    current_return = value.get("return")
    formatted = "n/a" if not isinstance(current_return, (int, float)) else f"{current_return * 100:.2f}%"
    return f"{value.get('ticker')} ({formatted})"


def _triage_summary_lines(report_json: dict[str, Any]) -> list[str]:
    summary = report_json.get("triage_summary") or {}
    if not summary:
        return []
    review_items = summary.get("top_review_items") or []
    return [
        "",
        "Watchlist triage summary:",
        f"- Review queue items: {summary.get('review_queue_count', 0)}",
        f"- New entrants: {summary.get('new_entrant_count', 0)}",
        f"- Rising candidates: {summary.get('rising_candidate_count', 0)}",
        f"- High-risk candidates: {summary.get('high_risk_count', 0)}",
        f"- Dropped candidates: {summary.get('dropped_count', 0)}",
        f"- Review first: {', '.join(item.get('ticker', '') for item in review_items[:5]) or 'none'}",
        f"- Full triage report: {report_json.get('triage_report_path', 'n/a')}",
    ]


def _alert_summary_lines(report_json: dict[str, Any]) -> list[str]:
    summary = report_json.get("alert_summary") or {}
    if not summary:
        return []
    counts = summary.get("alert_counts_by_type") or {}
    top_alerts = summary.get("top_alerts") or []
    if not top_alerts and summary.get("important_count", 0) == 0 and summary.get("critical_count", 0) == 0:
        top_line = "No important alerts triggered in this run."
    else:
        top_line = ", ".join(f"{item.get('ticker')}:{item.get('alert_type')}" for item in top_alerts[:5]) or "none"
    breakout_volume_count = counts.get("breakout_confirmed", 0) + counts.get("volume_surge", 0)
    risk_data_count = counts.get("risk_worsened", 0) + counts.get("data_quality_issue", 0)
    return [
        "",
        "Smart alerts summary:",
        f"- Top alerts: {top_line}",
        f"- Critical alerts: {summary.get('critical_count', 0)}",
        f"- Important alerts: {summary.get('important_count', 0)}",
        f"- New high-score entrants: {counts.get('high_score_new_entrant', 0)}",
        f"- Score surge alerts: {counts.get('score_surge', 0)}",
        f"- Breakout/volume alerts: {breakout_volume_count}",
        f"- Risk/data alerts: {risk_data_count}",
        f"- Full alert report: {report_json.get('alert_report_path', 'n/a')}",
    ]
