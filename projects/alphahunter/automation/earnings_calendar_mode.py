"""Automation integration for Earnings Calendar Universe Mode."""

from __future__ import annotations

import html
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from projects.alphahunter.automation.automation_config import resolve_path
from projects.alphahunter.automation.digest.digest_types import DigestBuildResult
from projects.alphahunter.automation.email_system.email_cards import blocked_summary_card, earnings_candidate_card, earnings_compact_card, risk_note_card
from projects.alphahunter.automation.email_system.email_contract import build_contract
from projects.alphahunter.automation.email_system.email_context import report_status_from_payload
from projects.alphahunter.automation.email_system.email_labels import human_label
from projects.alphahunter.automation.email_system.email_subjects import build_subject
from projects.alphahunter.automation.email_system.email_types import EmailSection
from projects.alphahunter.automation.emailer import Emailer
from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata
from projects.alphahunter.data.earnings_calendar import QUALITY_HTML, QUALITY_JSON, build_earnings_summary_counts, finalize_earnings_candidate_fields, parse_earnings_date, render_earnings_diagnostics_html, run_earnings_calendar_analysis, write_earnings_outputs
from projects.alphahunter.data.earnings_calendar_quality import build_earnings_quality
from projects.alphahunter.data.earnings_calendar_merge import build_earnings_sp500_merge
from projects.alphahunter.nightly.core_watchlist.core_watchlist_integration import run_sp500_nightly_outputs
from projects.alphahunter.nightly.news_catalysts.news_config import config_from_args
from projects.alphahunter.nightly.news_catalysts.news_integration import apply_news_gate_to_earnings_analysis
from projects.alphahunter.nightly.sentiment import apply_sentiment_to_candidates


EARNINGS_EMAIL_QUALITY_JSON = Path("projects/alphahunter/output/data/earnings_calendar/latest_earnings_email_quality.json")
EARNINGS_EMAIL_QUALITY_HTML = Path("projects/alphahunter/output/data/earnings_calendar/latest_earnings_email_quality.html")


def run_earnings_calendar_mode(
    config: dict[str, Any],
    args: Any,
    *,
    started_at: str,
    run_id: str,
    provider_mode: str,
) -> dict[str, Any]:
    """Run earnings-calendar universe mode and write digest-shaped outputs."""

    warnings: list[str] = []
    errors: list[str] = []
    target = parse_earnings_date(getattr(args, "earnings_date"))
    analysis = run_earnings_calendar_analysis(
        target_date=target,
        source=getattr(args, "earnings_calendar_source", "nasdaq"),
        session=getattr(args, "earnings_session", "all"),
        top_n=int(getattr(args, "earnings_top_n", 25) or 25),
        min_dollar_volume=float(getattr(args, "earnings_min_dollar_volume", 10_000_000) or 10_000_000),
        min_price=float(getattr(args, "earnings_min_price", 5) or 5),
        max_spread_bps=getattr(args, "earnings_max_spread_bps", None),
        no_hold_through_event=bool(getattr(args, "earnings_no_hold_through_event", True)),
        risk_mode=getattr(args, "earnings_risk_mode", "conservative"),
        analysis_only=bool(getattr(args, "earnings_analysis_only", True)),
        allow_sandbox_paper=bool(getattr(args, "earnings_allow_sandbox_paper", False)),
        include_unknown_time=bool(getattr(args, "earnings_include_unknown_time", False) or getattr(args, "earnings_session", "all") in {"all", "unknown"}),
        provider_mode=provider_mode,
        max_fmp_calls=getattr(args, "max_fmp_calls", 25),
        seed_tickers=getattr(args, "earnings_seed_tickers", None),
        provider_config=config,
    )
    if analysis.get("success") and getattr(args, "earnings_merge_with_sp500", False):
        sp500_payload = run_sp500_nightly_outputs(
            getattr(args, "core_watchlist_config", None),
            top_movers=int(getattr(args, "sp500_top_movers", None) or getattr(args, "sp500_mover_count", None) or getattr(args, "mover_count", None) or 5),
            top_picks=int(getattr(args, "sp500_top_picks", None) or getattr(args, "sp500_setup_count", None) or getattr(args, "sp500_top_n", 5) or 5),
            emerging_enabled=bool(getattr(args, "emerging_leaders", False) and not getattr(args, "disable_emerging_leaders", False)),
            emerging_top_n=int(getattr(args, "emerging_top_n", None) or getattr(args, "emerging_count", None) or 5),
            emerging_universe=getattr(args, "emerging_universe", None),
            legacy_markdown_reports=bool(getattr(args, "legacy_markdown_reports", False)),
            live_gainers_enabled=not bool(getattr(args, "disable_live_gainers", False)),
            provider_mode=provider_mode,
            seed_gainer_tickers=getattr(args, "seed_gainer_tickers", None),
            max_live_gainer_provider_calls=getattr(args, "max_live_gainer_provider_calls", None),
            progress=bool(getattr(args, "progress", False)),
            news_catalyst_config=config_from_args(args, provider_mode=provider_mode),
            provider_config=config,
        )
        analysis["sp500"] = sp500_payload
        analysis["merge_requested"] = True
        analysis["merge"] = build_earnings_sp500_merge(analysis, sp500_payload)
    elif getattr(args, "earnings_merge_with_sp500", False):
        analysis["merge_requested"] = True
    if analysis.get("success") and not bool(getattr(args, "disable_news_catalyst_check", False)):
        apply_news_gate_to_earnings_analysis(analysis, config=config_from_args(args, provider_mode=provider_mode), provider_config=config)
    if isinstance(analysis.get("candidates"), list):
        analysis["candidates"] = finalize_earnings_candidate_fields(analysis["candidates"])
        apply_sentiment_to_candidates(
            analysis["candidates"],
            run_id=run_id,
            execution_mode="earnings",
            config={**config, "_provider_mode": provider_mode, "_sentiment_risk_mode": getattr(args, "sentiment_risk_mode", "conservative")},
            write_outputs=True,
        )
        analysis["summary_counts"] = build_earnings_summary_counts(events=analysis.get("events", []) if isinstance(analysis.get("events"), list) else [], candidates=analysis["candidates"])
        if isinstance(analysis.get("diagnostics"), dict):
            if analysis["diagnostics"].get("normalized_event_count") is not None:
                analysis["summary_counts"]["events_found"] = analysis["diagnostics"].get("normalized_event_count")
            analysis["diagnostics"]["summary_counts"] = analysis["summary_counts"]
    analysis["quality"] = build_earnings_quality(analysis)
    if analysis.get("success"):
        write_earnings_outputs(analysis)
    _write_quality_outputs(analysis["quality"])
    warnings.extend(analysis.get("warnings", []))
    errors.extend(analysis.get("errors", []))
    digest_result = write_earnings_digest(
        config,
        analysis,
        target_date_arg=getattr(args, "earnings_date", None),
        preview=bool(getattr(args, "preview_digest", False) or getattr(args, "preview_interactive_report", False)),
        test_subject=bool(getattr(args, "send_digest_test", False)),
    )
    email_result: dict[str, Any] = {"success": True, "sent": False, "dry_run": True, "error_message": None}
    sandbox_paper: dict[str, Any] = {}

    if not analysis.get("success"):
        status = "earnings_calendar_failed"
    else:
        status = "earnings_calendar_preview" if getattr(args, "preview_digest", False) else "success"

    if analysis.get("success") and getattr(args, "sandbox_paper_ready_now", False):
        if not getattr(args, "earnings_allow_sandbox_paper", False):
            warnings.append("Earnings sandbox-paper flow was requested but blocked because --earnings-allow-sandbox-paper was not provided.")
        else:
            from projects.alphahunter.trading.sandbox_paper_pipeline import run_sandbox_paper_pipeline

            sandbox_paper = run_sandbox_paper_pipeline(
                config,
                digest_json_path=digest_result.json_path,
                run_id=run_id,
                quantity=int(getattr(args, "sandbox_paper_quantity", 10) or 10),
                max_orders=getattr(args, "sandbox_paper_max_orders", None),
                preview_only=bool(getattr(args, "sandbox_paper_preview_only", False)),
                confirm_place=bool(getattr(args, "confirm_sandbox_batch_place", False)),
                send_email=bool(getattr(args, "send_sandbox_order_email", False)),
                cancel_after_place=bool(getattr(args, "cancel_sandbox_orders_after_place", False)),
                sections="market",
                source="earnings-calendar",
                dry_run=bool(getattr(args, "dry_run", False)),
                mode_label="earnings_calendar",
            )
            if sandbox_paper.get("email_result"):
                email_result = sandbox_paper["email_result"]

    if analysis.get("success") and getattr(args, "send_digest_test", False) and not getattr(args, "skip_email", False):
        email_result = Emailer(config).send_email(
            digest_result.subject,
            digest_result.text,
            [],
            dry_run=bool(getattr(args, "dry_run", False)),
            html_body=None if getattr(args, "plain_text_email", False) else digest_result.html,
            plain_text=digest_result.text,
            inline_images=digest_result.inline_images,
        )
        status = "test_email_sent" if email_result.get("success") else "email_failed"
    elif analysis.get("success") and getattr(args, "earnings_output_only", False):
        status = "earnings_calendar_output_only"

    return {
        "status": status,
        "analysis": analysis,
        "digest_result": digest_result,
        "email_result": email_result,
        "sandbox_paper": sandbox_paper,
        "warnings": warnings,
        "errors": errors,
        "digest_info": _digest_info(digest_result, analysis, sandbox_paper),
        "output_paths": {
            "digest_html": digest_result.html_path,
            "digest_text": digest_result.text_path,
            "digest_json": digest_result.json_path,
            "interactive_report": digest_result.interactive_report_path,
            "preview_html": digest_result.preview_path,
        },
    }


def write_earnings_digest(config: dict[str, Any], analysis: dict[str, Any], *, target_date_arg: str | None = None, preview: bool = False, test_subject: bool = False) -> DigestBuildResult:
    digest_dir = resolve_path(config.get("automation_output_dir", "projects/alphahunter/output/automation")) / "digests"
    digest_dir.mkdir(parents=True, exist_ok=True)
    subject = _subject(analysis, target_date_arg=target_date_arg, test_mode=test_subject)
    contract = _build_earnings_email_contract(analysis, subject=subject, target_date_arg=target_date_arg, test_mode=test_subject)
    email_quality = _write_earnings_email_quality(analysis, contract)
    html_body = contract.html_body
    text_body = contract.plain_text_body
    payload = {
        **brand_metadata(),
        "generated_at": _now(),
        "digest_name": "earnings_calendar",
        "subject": subject,
        "email_contract": {
            "email_kind": contract.email_kind,
            "brand_asset_role": contract.brand_asset_role,
            "quality_check": contract.quality_check,
            "inline_images": contract.inline_images,
            "earnings_email_quality": email_quality,
        },
        "email_mode": "earnings_sp500_merge" if analysis.get("merge") else "earnings_calendar",
        "interactive_report_enabled": True,
        "interactive_report_path": str(digest_dir / "latest_interactive_report.html"),
        "status": {
            "mode": "earnings_calendar",
            "success": bool(analysis.get("success")),
            "target_date": analysis.get("target_date"),
            "source": analysis.get("source"),
        },
        "sections": _digest_sections(analysis),
        "earnings_calendar": analysis,
        "earnings_merge": analysis.get("merge"),
        "warnings": analysis.get("warnings", []),
        "errors": analysis.get("errors", []),
    }
    html_path = digest_dir / "latest_email_digest.html"
    text_path = digest_dir / "latest_email_digest.txt"
    json_path = digest_dir / "latest_email_digest.json"
    interactive_path = digest_dir / "latest_interactive_report.html"
    preview_path = digest_dir / "preview_email_digest.html"
    html_path.write_text(html_body, encoding="utf-8")
    text_path.write_text(text_body, encoding="utf-8")
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    interactive_path.write_text(render_earnings_interactive_report(analysis, subject=subject), encoding="utf-8")
    if preview:
        preview_path.write_text(html_body, encoding="utf-8")
    return DigestBuildResult(
        success=bool(analysis.get("success")),
        subject=subject,
        html_path=str(html_path),
        text_path=str(text_path),
        json_path=str(json_path),
        interactive_report_path=str(interactive_path),
        preview_path=str(preview_path) if preview else str(html_path),
        safety_status="passed",
        warnings=list(analysis.get("warnings", [])),
        errors=list(analysis.get("errors", [])),
        html=html_body,
        text=text_body,
        inline_images=contract.inline_images,
    )


def render_earnings_email_html(analysis: dict[str, Any], *, subject: str) -> str:
    return _build_earnings_email_contract(analysis, subject=subject).html_body


def render_earnings_interactive_report(analysis: dict[str, Any], *, subject: str) -> str:
    return render_earnings_email_html(analysis, subject=subject).replace("Earnings Calendar Summary", "Earnings Calendar Summary").replace("</main>", "<section class='panel'><h2>Diagnostics</h2><pre>" + html.escape(json.dumps(analysis.get("diagnostics", {}), indent=2, sort_keys=True)) + "</pre></section></main>")


def render_earnings_email_text(analysis: dict[str, Any], *, subject: str) -> str:
    return _build_earnings_email_contract(analysis, subject=subject).plain_text_body


def _subject(analysis: dict[str, Any], *, target_date_arg: str | None = None, test_mode: bool = False) -> str:
    target = str(analysis.get("target_date") or "")
    if analysis.get("merge"):
        subject = f"{PRODUCT_BRAND} Earnings + S&P 500 Brief - {target}"
        return subject if not test_mode else f"TEST - {subject}"
    if str(target_date_arg or "").lower() == "tomorrow":
        return build_subject("earnings_calendar", date=target, target_label="Tomorrow", test_mode=test_mode)
    return build_subject("earnings_calendar", date=target, test_mode=test_mode)


def _build_earnings_email_contract(
    analysis: dict[str, Any],
    *,
    subject: str,
    target_date_arg: str | None = None,
    test_mode: bool = False,
) -> Any:
    target_label = "Tomorrow" if str(target_date_arg or "").lower() == "tomorrow" else str(analysis.get("target_date") or "")
    candidates = list(analysis.get("candidates", []) if isinstance(analysis.get("candidates"), list) else [])
    eligible, setup_unavailable, analysis_only, blocked = _earnings_buckets(candidates)
    diagnostics = analysis.get("diagnostics", {}) if isinstance(analysis.get("diagnostics"), dict) else {}
    summary_counts = analysis.get("summary_counts", {}) if isinstance(analysis.get("summary_counts"), dict) else {}
    source_confidence = _earnings_source_confidence(analysis, candidates)
    safety_status = {
        "workflow": "research only",
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "sandbox_impact": "earnings candidates are analysis-only unless sandbox flow is explicitly enabled",
        "event_rule": "do not hold through earnings by default" if analysis.get("no_hold_through_event", True) or True else "manual event review",
    }
    report_status = report_status_from_payload(analysis, attachments_enabled=False)
    report_status["attachments_enabled"] = False
    report_status["html_report"] = "written"
    sections: list[EmailSection] = [
        EmailSection(
            "Executive Summary",
            _summary_html(analysis),
            text=(
                f"Target date: {analysis.get('target_date')}\n"
                f"Source: {analysis.get('source')}\n"
                f"Candidates: {len(candidates)}\n"
                f"Eligible setup cards: {len(eligible)}"
            ),
            section_id="executive_summary",
        )
    ]
    sections.append(
        EmailSection(
            "Eligible Earnings Setups",
            _cards_or_empty(
                [
                    earnings_candidate_card(_normalize_earnings_card(item), index=index)
                    for index, item in enumerate(eligible[: int(analysis.get("top_n") or 25)], start=1)
                ],
                "No earnings candidates currently have complete quote, liquidity, setup, and risk fields for an eligible setup card.",
            ),
            text="\n".join(_candidate_text(item) for item in eligible) or "No eligible earnings setup cards.",
            section_id="eligible_earnings_setups",
        )
    )
    sections.append(
        EmailSection(
            "Setup Not Available",
            _cards_or_empty(
                [
                    earnings_compact_card(_normalize_earnings_card(item), index=index)
                    for index, item in enumerate(setup_unavailable[:10], start=1)
                ],
                "Every liquidity-passed earnings candidate either has a full setup card or was blocked by event/news rules.",
            ),
            text="\n".join(_candidate_text(item) for item in setup_unavailable) or "No setup-unavailable liquidity-passed candidates.",
            section_id="setup_not_available",
        )
    )
    sections.append(
        EmailSection(
            "Analysis Only - Event Risk",
            _cards_or_empty(
                [
                    earnings_compact_card(_normalize_earnings_card(item), index=index)
                    for index, item in enumerate(analysis_only[:10], start=1)
                ],
                "No event-risk analysis-only candidates.",
            ),
            text="\n".join(_candidate_text(item) for item in analysis_only) or "No event-risk analysis-only candidates.",
            section_id="analysis_only_event_risk",
        )
    )
    sections.append(
        EmailSection(
            "Blocked Candidates Summary",
            _blocked_summary_html(blocked),
            text=_blocked_summary_text(blocked),
            section_id="blocked_candidates_summary",
        )
    )
    if analysis.get("merge"):
        sections.append(EmailSection("S&P 500 Merge Context", _merge_html(analysis), text="S&P 500 merge context was included.", section_id="sp500_merge_context"))
    sections.append(
        EmailSection(
            "News / Catalyst Notes",
            _news_notes_html(candidates),
            text=_news_notes_text(candidates),
            section_id="news_catalyst_notes",
        )
    )
    sections.append(
        EmailSection(
            "Earnings Risk Notes",
            risk_note_card("Earnings setup cards are not automatic buy recommendations. If no-hold-through-event is enabled, action remains analysis-only unless post-event or explicitly allowed."),
            text="Earnings setup cards are not automatic buy recommendations. Do not hold through earnings by default.",
            section_id="earnings_risk_notes",
        )
    )
    return build_contract(
        email_kind="earnings_calendar",
        subject=subject,
        profile_name="earnings-tomorrow" if target_label == "Tomorrow" else "earnings-calendar",
        hero_title="Earnings Calendar Brief" + (f" - {target_label}" if target_label else ""),
        hero_subtitle=f"Target date {analysis.get('target_date')} - source {analysis.get('source')} - session {analysis.get('session')}",
        generated_at=str(analysis.get("generated_at") or _now()),
        summary_metrics=[
            {"label": "Events", "value": summary_counts.get("events_found", len(analysis.get("events", [])))},
            {"label": "Candidates", "value": summary_counts.get("candidates_considered", len(candidates))},
            {"label": "Liquidity Passed", "value": summary_counts.get("liquidity_passed", 0)},
            {"label": "Setup Plans", "value": summary_counts.get("full_setup_plans_generated", len(eligible))},
            {"label": "News Checked", "value": summary_counts.get("news_checked", 0)},
            {"label": "Early News Skips", "value": summary_counts.get("news_skipped_early_block", 0)},
            {"label": "Sandbox Eligible", "value": summary_counts.get("sandbox_eligible", 0)},
            {"label": "Live Orders", "value": 0},
        ],
        main_sections=sections,
        source_confidence=source_confidence,
        safety_status=safety_status,
        report_status=report_status,
        test_mode=test_mode,
        attachments_enabled=False,
    )


def _earnings_buckets(candidates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    eligible: list[dict[str, Any]] = []
    setup_unavailable: list[dict[str, Any]] = []
    analysis_only: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    for item in candidates:
        bucket = str(item.get("bucket") or "").lower()
        action = str(item.get("final_action") or "").lower()
        if bucket == "eligible_setup" and _has_entry_plan(item):
            eligible.append(item)
        elif bucket == "setup_not_available":
            setup_unavailable.append(item)
        elif bucket == "analysis_only_event_risk":
            analysis_only.append(item)
        elif bucket.startswith("blocked") or action.startswith("blocked"):
            blocked.append(item)
        elif action == "analysis_only":
            analysis_only.append(item)
        elif _has_entry_plan(item) and item.get("eligible_for_email_main_cards"):
            eligible.append(item)
        else:
            analysis_only.append(item)
    return eligible, setup_unavailable, analysis_only, blocked


def _has_entry_plan(item: dict[str, Any]) -> bool:
    has_entry = bool(item.get("entry_zone") or (item.get("entry_low") and item.get("entry_high")))
    return bool(
        has_entry
        and item.get("target_1")
        and item.get("target_2")
        and item.get("invalidation")
        and (item.get("reward_risk") or item.get("reward_risk_ratio"))
    )


def _normalize_earnings_card(item: dict[str, Any], *, final_action: str | None = None) -> dict[str, Any]:
    row = dict(item)
    if final_action and not str(row.get("final_action") or "").startswith("blocked"):
        row["final_action"] = final_action
    row.setdefault("entry_zone", row.get("entry_plan_if_available") or row.get("entry_zone"))
    if row.get("ideal_entry_low") and row.get("ideal_entry_high") and not row.get("entry_zone"):
        row["entry_zone"] = f"${float(row['ideal_entry_low']):.2f} - ${float(row['ideal_entry_high']):.2f}"
    if row.get("invalidation_level") and not row.get("invalidation"):
        row["invalidation"] = row.get("invalidation_level")
    row.setdefault("activation_trigger", "Review after event timing and fresh quote confirmation.")
    row.setdefault("next_check", "Post-event quote/news refresh before any action.")
    return row


def _cards_or_empty(cards: list[str], empty: str) -> str:
    return "".join(cards) if cards else f"<p>{html.escape(empty)}</p>"


def _candidate_text(item: dict[str, Any]) -> str:
    return (
        f"- {item.get('ticker')} - {item.get('company_name')} - {item.get('report_time')} - "
        f"{human_label(item.get('liquidity_status') or item.get('quote_status'))} - "
        f"news: {human_label(item.get('catalyst_risk_label') or 'news_unavailable')} / {human_label(item.get('news_gate_status') or 'unavailable')} - "
        f"action: {human_label(item.get('final_action') or 'analysis_only')}"
    )


def _blocked_summary_html(blocked: list[dict[str, Any]]) -> str:
    groups: dict[str, list[str]] = {}
    for item in blocked:
        reason = human_label(item.get("bucket") or item.get("final_action") or item.get("liquidity_status") or item.get("quote_status") or "blocked")
        groups.setdefault(reason, []).append(str(item.get("ticker") or "UNKNOWN"))
    if not groups:
        return "<p>No blocked candidates.</p>"
    return "".join(blocked_summary_card(reason, tickers) for reason, tickers in sorted(groups.items()))


def _blocked_summary_text(blocked: list[dict[str, Any]]) -> str:
    groups: dict[str, list[str]] = {}
    for item in blocked:
        reason = human_label(item.get("bucket") or item.get("final_action") or item.get("liquidity_status") or item.get("quote_status") or "blocked")
        groups.setdefault(reason, []).append(str(item.get("ticker") or "UNKNOWN"))
    return "\n".join(f"- {reason}: {', '.join(tickers)}" for reason, tickers in sorted(groups.items())) or "No blocked candidates."


def _earnings_source_confidence(analysis: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    first = candidates[0] if candidates else {}
    counts = analysis.get("summary_counts", {}) if isinstance(analysis.get("summary_counts"), dict) else {}
    news_checked = sum(1 for item in candidates if item.get("latest_news_checked") or item.get("news_gate_status") in {"passed", "warning", "no_results"})
    news_unavailable = sum(1 for item in candidates if str(item.get("news_gate_status") or "").lower() in {"unavailable", "stale", ""})
    return {
        "calendar": {
            "provider": analysis.get("source"),
            "raw_events": counts.get("events_found", len(analysis.get("events", []))),
            "normalized_candidates": counts.get("candidates_considered", len(candidates)),
        },
        "quote": {
            "provider": first.get("quote_provider") or first.get("final_quote_provider") or analysis.get("provider_mode") or "live provider routing",
            "freshness": first.get("quote_freshness_status") or first.get("quote_status") or "per candidate",
            "quote_checked_count": counts.get("quote_checked", 0),
            "failed_quote_count": counts.get("missing_quote_blocked", 0),
            "fetched_at": first.get("quote_fetched_at") or first.get("final_quote_fetched_at") or str(analysis.get("generated_at") or ""),
        },
        "ohlcv": {
            "provider": _first_present(candidates, "ohlcv_provider") or "per candidate",
            "fresh_count": sum(1 for item in candidates if item.get("ohlcv_freshness_status") == "fresh"),
            "stale_count": sum(1 for item in candidates if item.get("ohlcv_freshness_status") == "stale"),
            "unavailable_count": sum(1 for item in candidates if str(item.get("ohlcv_freshness_status") or "").lower() in {"", "unavailable"}),
            "refresh_attempted": sum(1 for item in candidates if item.get("ohlcv_refresh_attempted")),
        },
        "news": {
            "provider": first.get("news_provider") or analysis.get("news_provider") or "auto routing",
            "status": first.get("news_gate_status") or "per candidate",
            "checked_count": counts.get("news_checked", news_checked),
            "skipped_early": counts.get("news_skipped_early_block", 0),
            "unavailable_count": news_unavailable,
            "gate_impact": "displayed for research; sandbox blocked when unavailable",
        },
        "setup": {
            "source": "earnings calendar analysis",
            "full_setup_plan_count": counts.get("full_setup_plans_generated", 0),
            "fallback_analysis_count": counts.get("fallback_analysis_count", 0),
            "not_evaluated_count": counts.get("not_evaluated_count", 0),
            "setup_not_available_count": counts.get("setup_not_available_count", 0),
            "plan_source": first.get("plan_source") or "generated when quote/liquidity passed",
        },
        "sentiment": {
            "market_regime": first.get("market_regime_label") or "per candidate",
            "sector_regime": first.get("sector_regime_label") or "per candidate",
            "checked_count": sum(1 for item in candidates if item.get("sentiment_check_attempted")),
            "blocked_count": sum(1 for item in candidates if item.get("sentiment_gate_status") == "blocked"),
            "warning_count": sum(1 for item in candidates if item.get("sentiment_gate_status") == "warning"),
            "gate_impact": "event-risk and setup gates remain primary for earnings",
        },
        "broker": {"sandbox_eligible_count": counts.get("sandbox_eligible", 0), "production_live_orders_placed": 0, "actions": "none"},
    }


def _write_earnings_email_quality(analysis: dict[str, Any], contract: Any) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    html_body = contract.html_body or ""
    candidates = analysis.get("candidates", []) if isinstance(analysis.get("candidates"), list) else []
    if contract.email_kind != "earnings_calendar":
        errors.append("global earnings email contract not used")
    errors.extend(contract.quality_check.get("errors", []))
    if "<table><thead><tr><th>#</th><th>Ticker" in html_body:
        errors.append("compact email uses wide long candidate table as primary body")
    for raw in ("analysis_only", "blocked_hold_through_event", "blocked_low_liquidity", "blocked_low_price"):
        if raw in html_body:
            errors.append(f"raw machine label appears in email: {raw}")
    for row in candidates:
        ticker = row.get("ticker") or "unknown"
        if row.get("eligible_for_setup_engine") is False:
            if row.get("setup_score") not in {None, "", 0}:
                errors.append(f"{ticker}: early-blocked candidate has numeric setup score")
            if str(row.get("news_gate_status") or "").lower() in {"passed", "no_results"}:
                errors.append(f"{ticker}: early-blocked candidate shows news passed")
            if row.get("ohlcv_refresh_attempted"):
                errors.append(f"{ticker}: early-blocked candidate attempted OHLCV refresh")
        if row.get("liquidity_status") == "passed" and row.get("bucket") == "setup_not_available":
            if not row.get("ohlcv_refresh_attempted"):
                errors.append(f"{ticker}: liquidity-passed setup unavailable without OHLCV refresh attempt")
            if not (row.get("setup_unavailable_reason") or row.get("setup_engine_fallback_reason")):
                errors.append(f"{ticker}: setup unavailable reason is missing")
            missing = row.get("setup_not_available_missing_fields") or row.get("setup_engine_missing_fields") or row.get("missing_technical_fields")
            if not missing:
                errors.append(f"{ticker}: setup unavailable missing fields are not listed")
            if row.get("quote_provider") and not row.get("ohlcv_provider"):
                errors.append(f"{ticker}: quote provider shown but OHLCV provider missing")
        if str(row.get("catalyst_risk_label") or "").lower() == "severe negative catalyst":
            evidence = row.get("severe_negative_evidence") if isinstance(row.get("severe_negative_evidence"), dict) else {}
            if not (evidence.get("headline") and evidence.get("source")):
                errors.append(f"{ticker}: severe negative news lacks headline/source evidence")
        if row.get("bucket") == "eligible_setup":
            for field in ("entry_zone", "target_1", "target_2", "invalidation", "reward_risk"):
                if not row.get(field):
                    errors.append(f"{ticker}: eligible setup card lacks {field}")
            if row.get("ohlcv_freshness_status") != "fresh":
                errors.append(f"{ticker}: setup card shown with stale or missing OHLCV")
            if _readiness_outside_entry_zone(row):
                errors.append(f"{ticker}: Ready Now-style readiness shown outside entry zone")
    if "Source Confidence" not in html_body:
        errors.append("source confidence missing")
    if "Safety Status" not in html_body:
        errors.append("safety status missing")
    if contract.test_mode and not contract.subject.startswith("TEST - "):
        errors.append("TEST prefix missing")
    counts = analysis.get("summary_counts", {}) if isinstance(analysis.get("summary_counts"), dict) else {}
    if int(counts.get("eligible_setup_plans") or 0) == 0:
        warnings.append("no eligible setup plans generated")
    if candidates and int(counts.get("not_evaluated_count") or 0) > len(candidates) / 2:
        warnings.append("more than 50% candidates blocked before setup engine")
    payload = {
        "generated_at": _now(),
        "status": "failed" if errors else "warnings" if warnings else "passed",
        "subject": contract.subject,
        "email_kind": contract.email_kind,
        "summary_counts": counts,
        "errors": errors,
        "warnings": warnings,
    }
    EARNINGS_EMAIL_QUALITY_JSON.parent.mkdir(parents=True, exist_ok=True)
    EARNINGS_EMAIL_QUALITY_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    EARNINGS_EMAIL_QUALITY_HTML.write_text(_render_earnings_email_quality_html(payload), encoding="utf-8")
    return payload


def _first_present(candidates: list[dict[str, Any]], key: str) -> Any:
    for item in candidates:
        value = item.get(key)
        if value is not None and value != "" and value != []:
            return value
    return None


def _readiness_outside_entry_zone(row: dict[str, Any]) -> bool:
    readiness = str(row.get("readiness_badge") or row.get("readiness_status") or "").lower()
    if readiness not in {"ready now", "entry ready", "entry zone active"}:
        return False
    current = _to_float(row.get("final_quote_price") or row.get("current_price"))
    low = _to_float(row.get("ideal_entry_low") or row.get("entry_low"))
    high = _to_float(row.get("ideal_entry_high") or row.get("entry_high"))
    if current is None or low is None or high is None:
        return False
    return not (low <= current <= high)


def _to_float(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number


def _render_earnings_email_quality_html(payload: dict[str, Any]) -> str:
    rows = "".join(f"<tr><th>{html.escape(str(key).replace('_', ' ').title())}</th><td>{html.escape(str(value))}</td></tr>" for key, value in (payload.get("summary_counts") or {}).items())
    errors = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None</li>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None</li>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Earnings Email Quality</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}</style></head>"
        f"<body><h1>Qavorel Earnings Email Quality</h1><p>Status: <strong>{html.escape(str(payload.get('status')))}</strong></p>"
        f"<h2>Summary Counts</h2><table>{rows}</table><h2>Errors</h2><ul>{errors}</ul><h2>Warnings</h2><ul>{warnings}</ul></body></html>"
    )


def _news_notes_html(candidates: list[dict[str, Any]]) -> str:
    severe = [item for item in candidates if str(item.get("bucket") or "") == "blocked_news_severe_negative"]
    skipped = [item for item in candidates if item.get("news_check_status") == "not_checked_early_block"]
    rows = []
    if skipped:
        rows.append(f"<p>News not checked for {len(skipped)} early-blocked candidate(s) because price/liquidity filters failed first.</p>")
    for item in severe:
        evidence = item.get("severe_negative_evidence") if isinstance(item.get("severe_negative_evidence"), dict) else {}
        headline = evidence.get("headline") or item.get("latest_material_headline") or "Headline unavailable"
        source = evidence.get("source") or "source unavailable"
        rows.append(f"<div class='q-risk'><strong>{html.escape(str(item.get('ticker') or ''))} severe catalyst:</strong> {html.escape(str(headline))} ({html.escape(str(source))})</div>")
    return "".join(rows) if rows else "<p>No severe negative catalyst evidence in displayed candidates. Early-blocked candidates skip news by design.</p>"


def _news_notes_text(candidates: list[dict[str, Any]]) -> str:
    skipped = sum(1 for item in candidates if item.get("news_check_status") == "not_checked_early_block")
    severe = [item for item in candidates if str(item.get("bucket") or "") == "blocked_news_severe_negative"]
    lines = [f"News skipped for early-blocked candidates: {skipped}"]
    for item in severe:
        evidence = item.get("severe_negative_evidence") if isinstance(item.get("severe_negative_evidence"), dict) else {}
        lines.append(f"- {item.get('ticker')}: {evidence.get('headline') or item.get('latest_material_headline')} ({evidence.get('source') or 'source unavailable'})")
    return "\n".join(lines)


def _digest_sections(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    sections = [
        {
            "section_id": "earnings_candidates",
            "title": _candidate_section_title(analysis),
            "summary": _summary(analysis),
            "items": analysis.get("candidates", []),
        }
    ]
    if analysis.get("merge"):
        sp500 = analysis.get("sp500") if isinstance(analysis.get("sp500"), dict) else {}
        movers = (sp500.get("movers") or {}).get("movers", []) if isinstance(sp500.get("movers"), dict) else []
        picks = (sp500.get("picks") or {}).get("top5", []) if isinstance(sp500.get("picks"), dict) else []
        sections.extend(
            [
                {"section_id": "sp500_movers", "title": "S&P 500 Movers", "items": movers},
                {"section_id": "sp500_top5", "title": "S&P 500 Setups", "items": picks},
                {"section_id": "earnings_sp500_overlap", "title": "Earnings + S&P 500 Overlap", "items": (analysis.get("merge") or {}).get("overlap", [])},
            ]
        )
    return sections


def _candidate_section_title(analysis: dict[str, Any]) -> str:
    target = str(analysis.get("target_date") or "")
    try:
        is_tomorrow = datetime.fromisoformat(target).date() == datetime.now(ZoneInfo("America/New_York")).date() + timedelta(days=1)
    except Exception:
        is_tomorrow = False
    return "Tomorrow Earnings Candidates" if is_tomorrow else f"Earnings Candidates - {target}"


def _summary(analysis: dict[str, Any]) -> dict[str, Any]:
    diagnostics = analysis.get("diagnostics", {}) if isinstance(analysis.get("diagnostics"), dict) else {}
    return {
        "target_date": analysis.get("target_date"),
        "source": analysis.get("source"),
        "raw_event_count": diagnostics.get("raw_event_count"),
        "normalized_event_count": diagnostics.get("normalized_event_count"),
        "candidate_count": len(analysis.get("candidates", [])),
        "sandbox_eligible_count": diagnostics.get("sandbox_eligible_count"),
    }


def _summary_html(analysis: dict[str, Any]) -> str:
    summary = _summary(analysis)
    values = [
        ("Target Date", summary.get("target_date")),
        ("Source", summary.get("source")),
        ("Events", summary.get("normalized_event_count")),
        ("Candidates", summary.get("candidate_count")),
    ]
    if analysis.get("merge"):
        values.append(("Overlap", (analysis.get("merge") or {}).get("overlap_count", 0)))
    return "<div class='grid'>" + "".join(f"<div class='metric'>{html.escape(label)}<strong>{html.escape(str(value if value is not None else ''))}</strong></div>" for label, value in values) + "</div>"


def _merge_html(analysis: dict[str, Any]) -> str:
    if not analysis.get("merge"):
        return ""
    sp500 = analysis.get("sp500") if isinstance(analysis.get("sp500"), dict) else {}
    movers = (sp500.get("movers") or {}).get("movers", []) if isinstance(sp500.get("movers"), dict) else []
    picks = (sp500.get("picks") or {}).get("top5", []) if isinstance(sp500.get("picks"), dict) else []
    overlap = (analysis.get("merge") or {}).get("overlap", [])
    mover_rows = "".join(_compact_ticker_row(item) for item in movers) or "<tr><td colspan='4'>No S&P 500 movers.</td></tr>"
    pick_rows = "".join(_compact_ticker_row(item) for item in picks) or "<tr><td colspan='4'>No S&P 500 setups.</td></tr>"
    overlap_rows = "".join(_candidate_row(item) for item in overlap) or "<tr><td colspan='10'>No earnings + S&P 500 overlap.</td></tr>"
    return (
        "<section class='panel'><h2>S&P 500 Movers</h2><table><thead><tr><th>Ticker</th><th>Company</th><th>Source</th><th>Score</th></tr></thead><tbody>"
        f"{mover_rows}</tbody></table></section>"
        "<section class='panel'><h2>S&P 500 Setups</h2><table><thead><tr><th>Ticker</th><th>Company</th><th>Source</th><th>Score</th></tr></thead><tbody>"
        f"{pick_rows}</tbody></table></section>"
        "<section class='panel'><h2>Earnings + S&P 500 Overlap</h2><table><thead><tr><th>#</th><th>Ticker</th><th>Company</th><th>Report</th><th>Price</th><th>Liquidity</th><th>Setup</th><th>Risk</th><th>News Gate</th><th>Final Action</th></tr></thead><tbody>"
        f"{overlap_rows}</tbody></table></section>"
    )


def _candidate_row(item: dict[str, Any]) -> str:
    report = f"{item.get('report_date')} {item.get('report_time')}"
    price = _money(item.get("current_price"))
    return (
        "<tr>"
        f"<td>{html.escape(str(item.get('rank') or ''))}</td>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('company_name') or ''))}</td>"
        f"<td>{html.escape(report)}</td>"
        f"<td>{html.escape(price)}</td>"
        f"<td>{html.escape(str(item.get('liquidity_status') or item.get('quote_status') or ''))}</td>"
        f"<td>{html.escape(str(item.get('setup_score') or ''))}</td>"
        f"<td>{html.escape(str(item.get('earnings_risk_mode') or ''))}</td>"
        f"<td>{html.escape(str(item.get('catalyst_risk_label') or 'News Unavailable'))} / {html.escape(str(item.get('news_gate_status') or 'unavailable'))}</td>"
        f"<td>{html.escape(str(item.get('final_action') or ''))}</td>"
        "</tr>"
    )


def _compact_ticker_row(item: dict[str, Any]) -> str:
    return (
        "<tr>"
        f"<td>{html.escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{html.escape(str(item.get('company_name') or ''))}</td>"
        f"<td>{html.escape(str(item.get('source_label') or item.get('mode') or 'sp500'))}</td>"
        f"<td>{html.escape(str(item.get('top5_score') or item.get('mover_score') or item.get('setup_quality_score') or ''))}</td>"
        "</tr>"
    )


def _money(value: Any) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return ""


def _digest_info(digest_result: DigestBuildResult, analysis: dict[str, Any], sandbox_paper: dict[str, Any]) -> dict[str, Any]:
    return {
        "digest_enabled": True,
        "digest_html_path": digest_result.html_path,
        "digest_text_path": digest_result.text_path,
        "digest_interactive_report_path": digest_result.interactive_report_path,
        "digest_preview_path": digest_result.preview_path,
        "digest_build_status": "success" if digest_result.success else "failed",
        "earnings_calendar_enabled": True,
        "earnings_calendar_target_date": analysis.get("target_date"),
        "earnings_calendar_source": analysis.get("source"),
        "earnings_calendar_candidate_count": len(analysis.get("candidates", [])),
        "earnings_calendar_diagnostics": analysis.get("diagnostics", {}),
        "sandbox_paper_status": sandbox_paper.get("status") if sandbox_paper else None,
    }


def _write_quality_outputs(quality: dict[str, Any]) -> None:
    QUALITY_JSON.parent.mkdir(parents=True, exist_ok=True)
    QUALITY_JSON.write_text(json.dumps(quality, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    QUALITY_HTML.write_text(render_earnings_diagnostics_html(quality).replace("Earnings Diagnostics", "Earnings Quality"), encoding="utf-8")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
