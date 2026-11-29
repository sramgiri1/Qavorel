"""HTML renderer for the Qavorel market brief."""

from __future__ import annotations

from html import escape
import re
from typing import Any

from projects.alphahunter.reporting.cell_renderers import html_bullets
from projects.alphahunter.reporting.copy_labels import (
    analysis_status_to_human,
    data_mode_to_human,
    format_generated_timestamp,
    humanize_flag,
    humanize_signal,
    provider_status_to_human,
    freshness_status_to_human,
)
from projects.alphahunter.reporting.copy_simplifier import confidence_to_short_text, risk_reason_to_bullets, technical_reason_to_bullets
from projects.alphahunter.branding.brand import (
    MARKET_BRIEF_NAME,
    PRODUCT_BRAND,
    TAGLINE_SHORT,
    brand_text,
)
from projects.alphahunter.branding.brand_assets import cid_img_tag, email_logo_role

from .digest_types import DigestDataBundle, DigestSection
from .research_card_renderer import (
    render_research_card_email_html,
    research_card_from_emerging_leader,
    research_card_from_sp500_setup,
)


DIGEST_DISCLAIMER = (
    f"{MARKET_BRIEF_NAME}. Research workflow support only. Directional signals, technical indicators, "
    "research plans, broker previews, and performance snapshots are research inputs only. They do not guarantee performance. "
    f"Manual review is required before any investment decision. Generated from saved {PRODUCT_BRAND} data."
)

HERO_SUBTITLE = TAGLINE_SHORT


def render_html_digest(bundle: DigestDataBundle, sections: list[DigestSection], config: dict[str, Any]) -> str:
    branding = config.get("branding", {})
    brand = escape(str(branding.get("brand", PRODUCT_BRAND)))
    report_title_value = "S&P 500 Nightly Brief" if config.get("_sp500_nightly_enabled") else str(branding.get("report_title", MARKET_BRIEF_NAME))
    report_title = escape(report_title_value)
    subtitle_value = str(branding.get("subtitle") or HERO_SUBTITLE)
    if config.get("_sp500_nightly_enabled"):
        subtitle_value = "Top Movers • Top Setups • Emerging Leaders • Risk • Research Plans"
    if "nightly scanner" in subtitle_value.lower() or "scanner research summary" in subtitle_value.lower():
        subtitle_value = HERO_SUBTITLE
    if "directional signals" in subtitle_value.lower() and "sector watchlists" in subtitle_value.lower():
        subtitle_value = HERO_SUBTITLE
    subtitle = escape(subtitle_value)
    generated = escape(_human_timestamp(bundle.generated_at, config))
    analysis_badge = analysis_status_to_human(bundle.status.scanner_status, bundle.status.errors)
    provider_badge = f"Provider {_provider_status_label(bundle.status.provider_status)}"
    mode_badge = "Saved Data Mode"
    max_width = int(config.get("style", {}).get("max_width_px", 720))
    preheader = escape(_build_preheader(bundle, sections))
    body = _render_email_body(bundle, sections, config)
    run_mode = "sp500-nightly" if config.get("_sp500_nightly_enabled") else ("sp500_top5" if config.get("_sp500_top5_enabled") else "standard")
    hero_logo = _email_hero_logo(run_mode, report_title_value, subtitle_value)
    is_sp500_nightly = bool(config.get("_sp500_nightly_enabled"))
    hero_style = (
        "background:#ffffff;color:#111827;border-radius:14px;padding:18px 12px 12px;text-align:center;border:1px solid #e5e7eb;"
        if is_sp500_nightly
        else "background:#0f172a;color:#ffffff;border-radius:14px;padding:42px 28px 34px;text-align:center;"
    )
    hero_badges = (
        ""
        if is_sp500_nightly
        else f"""
        <div style="margin-top:20px;">
          <span style="{_hero_badge_style('ready')}">{escape(analysis_badge)}</span>
          <span style="{_hero_badge_style('warning')}">{escape(provider_badge)}</span>
          <span style="{_hero_badge_style('mode')}">{escape(mode_badge)}</span>
          <span style="{_hero_badge_style('mode')}">No Provider Calls</span>
        </div>"""
    )
    generated_style = "font-size:12px;color:#64748b;margin-top:10px;" if is_sp500_nightly else "font-size:13px;color:#cbd5e1;margin-top:16px;"
    html = f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{brand} - {report_title}</title>
  </head>
  <body style="margin:0;padding:0;background:#f5f7fb;color:#111827;font-family:Arial,Helvetica,sans-serif;">
    <div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;font-size:1px;line-height:1px;">{preheader}</div>
    <div style="max-width:{max_width}px;margin:0 auto;padding:26px 16px 34px;">
      <div class="hero" style="{hero_style}">
        {hero_logo}
        {hero_badges}
        <div style="{generated_style}">Generated {generated}</div>
      </div>
      {body}
    </div>
  </body>
</html>
"""
    return brand_text(html)


def _email_hero_logo(run_mode: str, report_title: str, subtitle: str) -> str:
    role = email_logo_role(run_mode)
    if role == "sp500_banner":
        return cid_img_tag(
            "sp500_banner",
            width=680,
            style="display:block;width:100%;max-width:680px;height:auto;margin:0 auto;border:0;border-radius:10px;background:#ffffff;",
        )
    image = cid_img_tag(
        "horizontal_logo",
        width=420,
        style="display:block;width:100%;max-width:420px;height:auto;margin:0 auto 16px;border:0;border-radius:8px;background:#ffffff;",
    )
    return (
        image
        + f'<div style="font-size:24px;font-weight:800;line-height:1.25;margin-top:8px;">{escape(report_title)}</div>'
        + f'<div style="font-size:14px;color:#cbd5e1;margin-top:10px;">{escape(subtitle)}</div>'
    )


def _strict_investment_email(config: dict[str, Any]) -> bool:
    investment = config.get("investment_ready_email") if isinstance(config.get("investment_ready_email"), dict) else {}
    return bool(investment.get("enabled") and investment.get("strict_requested_count") and not config.get("_allow_partial_ready_email"))


def _render_email_body(bundle: DigestDataBundle, sections: list[DigestSection], config: dict[str, Any]) -> str:
    by_id = {section.section_id: section for section in sections}
    if config.get("_sp500_nightly_enabled"):
        return _render_sp500_nightly_email_body(bundle, by_id, config)
    if config.get("_sp500_top5_enabled"):
        return _render_sp500_top5_email_body(bundle, by_id, config)
    parts = [
        _editorial_intro(bundle, by_id),
        _newsletter_card("Executive Snapshot", _render_executive_snapshot(bundle, by_id), section_name="executive-snapshot"),
        _newsletter_card(_research_plan_section_title(by_id.get("research_plans")), _render_research_plans(by_id.get("research_plans"), config), section_name="research-plans"),
        _newsletter_card("Signal Highlights", _render_newsletter_signal_highlights(by_id.get("directional_signals") or by_id.get("directional_signal_note")), section_name="signal-highlights"),
        _newsletter_card("Theme Watch", _render_theme_watch(by_id.get("sector_watchlists"), config), section_name="theme-watch"),
        _newsletter_card("Core 50 Watchlist", _render_core_watchlist(by_id.get("core_watchlist"), config), section_name="core-watchlist") if by_id.get("core_watchlist") else "",
        _newsletter_card("Technical Readout", _render_technical_readout(by_id.get("technical_confirmation"), config), section_name="technical-readout"),
        _newsletter_card("Risk Desk", _render_risk_desk(bundle, by_id, config), section_name="risk-desk"),
        _newsletter_card("Broker Readiness", _render_broker_readiness(by_id.get("broker_readiness")), section_name="broker-readiness") if by_id.get("broker_readiness") else "",
        _newsletter_card("Events Ahead", _render_events_ahead(bundle, by_id, config), section_name="events-ahead"),
        _newsletter_card("Performance Check", _render_performance_check(by_id, config), section_name="performance-check"),
        _newsletter_card("Open Research Console", _render_research_console(config), section_name="research-console"),
        _newsletter_card("Was this briefing useful?", _render_feedback_block(), section_name="feedback"),
    ]
    footer = (
        '<div style="font-size:12px;line-height:1.55;color:#64748b;padding:18px 4px 0;text-align:center;">'
        f"{escape(DIGEST_DISCLAIMER)}"
        "</div>"
    )
    return "\n".join(part for part in parts if part) + footer


def _render_sp500_top5_email_body(bundle: DigestDataBundle, by_id: dict[str, DigestSection], config: dict[str, Any]) -> str:
    footer = (
        '<div style="font-size:12px;line-height:1.55;color:#64748b;padding:18px 4px 0;text-align:center;">'
        f"{escape(DIGEST_DISCLAIMER)}"
        "</div>"
    )
    top5 = by_id.get("sp500_top5")
    parts = [
        _sp500_editorial_intro(bundle, top5),
        _newsletter_card(top5.title if top5 else "S&P 500 Setup Brief", _render_sp500_top5_summary(top5), section_name="sp500-top5-summary"),
        _newsletter_card("Quick Reference — Complete Setups", _render_sp500_top5_quick_reference(top5), section_name="sp500-top5-quick-reference"),
        _newsletter_card("Complete Research Setup Cards", _render_sp500_top5_cards(top5), section_name="sp500-top5-cards"),
        _newsletter_card("Pending Watchlist Candidates", _render_sp500_pending_candidates(top5), section_name="sp500-pending-watchlist"),
        _newsletter_card("Sector Coverage Note", _render_sp500_sector_note(top5), section_name="sp500-sector-note"),
        _newsletter_card("Risk Desk", _render_sp500_risk_desk(bundle, by_id), section_name="risk-desk"),
        _newsletter_card("Broker Readiness", _render_broker_readiness(by_id.get("broker_readiness")), section_name="broker-readiness") if by_id.get("broker_readiness") else "",
        _newsletter_card("Source Confidence", _render_source_confidence(bundle, by_id), section_name="source-confidence"),
        _newsletter_card("Safety Status", _render_safety_status(bundle, by_id), section_name="safety-status"),
        _newsletter_card("Performance Check", _render_sp500_performance_check(by_id), section_name="performance-check"),
        _newsletter_card("Attached Reports", _render_attached_reports_notice(config), section_name="attached-reports"),
    ]
    return "\n".join(part for part in parts if part) + footer


def _render_sp500_nightly_email_body(bundle: DigestDataBundle, by_id: dict[str, DigestSection], config: dict[str, Any]) -> str:
    footer = (
        '<div style="font-size:12px;line-height:1.55;color:#64748b;padding:18px 4px 0;text-align:center;">'
        f"{escape(DIGEST_DISCLAIMER)}"
        "</div>"
    )
    movers = by_id.get("sp500_movers")
    picks = by_id.get("sp500_top5")
    emerging = by_id.get("emerging_leaders")
    strict_investment = _strict_investment_email(config)
    enabled_sections = config.get("sections", {}) if isinstance(config.get("sections"), dict) else {}

    def show_section(name: str, default: bool = True) -> bool:
        return bool(enabled_sections.get(name, default))

    parts = [
        _sp500_nightly_editorial_intro(movers, picks, emerging, strict_investment=strict_investment),
        _newsletter_card(movers.title if movers else "S&P 500 Top 5 Movers", _render_sp500_movers_cards(movers), section_name="sp500-top-movers") if show_section("sp500_movers") else "",
        _newsletter_card(_sp500_picks_title(picks, config), _render_sp500_top5_cards(picks), section_name="sp500-top-picks"),
        _newsletter_card(_emerging_title(emerging, config), _render_emerging_leaders_cards(emerging), section_name="emerging-leaders") if config.get("_emerging_leaders_enabled") else "",
        "" if strict_investment else _newsletter_card("Common Notes", _render_common_notes(), section_name="common-notes"),
        "" if strict_investment else _newsletter_card("Watchlist - Not Ready Yet", _render_not_ready_watchlists(picks, emerging), section_name="not-ready-watchlist"),
        _newsletter_card("Risk / Data Notes", _render_sp500_nightly_risk_desk(bundle, by_id), section_name="risk-desk") if show_section("risk_desk") else "",
        _newsletter_card("Broker Readiness", _render_broker_readiness(by_id.get("broker_readiness")), section_name="broker-readiness") if by_id.get("broker_readiness") else "",
        _newsletter_card("Source Confidence", _render_source_confidence(bundle, by_id), section_name="source-confidence") if show_section("source_confidence") else "",
        _newsletter_card("Safety Status", _render_safety_status(bundle, by_id), section_name="safety-status") if show_section("safety_status") else "",
        _newsletter_card("Report Status", _render_attached_reports_notice(config, nightly=True), section_name="attached-reports") if show_section("attached_reports") else "",
    ]
    return "\n".join(part for part in parts if part) + footer


def _render_run_metadata(bundle: DigestDataBundle) -> str:
    items = [
        f"Analysis {analysis_status_to_human(bundle.status.scanner_status, bundle.status.errors).lower()}.",
        f"Provider {provider_status_to_human(bundle.status.provider_status).lower()}.",
        "Saved data mode.",
        "Provider calls: 0.",
        "FMP calls: 0.",
    ]
    return (
        '<p style="margin:0;color:#374151;font-size:14px;line-height:1.5;">'
        + escape("Run metadata: " + " • ".join(items))
        + "</p>"
    )


def _sp500_nightly_editorial_intro(movers: DigestSection | None, picks: DigestSection | None, emerging: DigestSection | None = None, *, strict_investment: bool = False) -> str:
    mover_tickers = ", ".join(str(item.get("ticker")) for item in (movers.items if movers else [])[:5]) or "none"
    setup_items = picks.items if picks else []
    emerging_items = emerging.items if emerging else []
    pick_tickers = ", ".join(str(item.get("ticker")) for item in setup_items[:5]) or "none"
    emerging_tickers = ", ".join(str(item.get("ticker")) for item in emerging_items[:5]) or "none"
    if strict_investment:
        lines = [
            f"Movers: {mover_tickers}.",
            f"S&P 500 Setups: {pick_tickers}.",
            f"Emerging Leaders: {emerging_tickers}.",
            _readiness_mix_line(setup_items, emerging_items),
            "Event data may be unavailable; manually verify earnings/catalysts before acting.",
        ]
    else:
        ready_tickers = ", ".join(str(item.get("ticker")) for item in setup_items if item.get("ready_to_enter")) or "none"
        waiting_tickers = ", ".join(str(item.get("ticker")) for item in setup_items if not item.get("ready_to_enter")) or "none"
        emerging_ready = ", ".join(str(item.get("ticker")) for item in emerging_items if item.get("ready_to_enter")) or "none"
        emerging_waiting = ", ".join(str(item.get("ticker")) for item in emerging_items if not item.get("ready_to_enter")) or "none"
        lines = [
            f"Movers: {mover_tickers}.",
            f"S&P 500 Setups: {pick_tickers}.",
            f"Ready now: {ready_tickers}.",
            f"Waiting: {waiting_tickers}.",
            f"Emerging Leaders: {emerging_tickers}.",
            f"Emerging ready now: {emerging_ready}.",
            f"Emerging watch / trigger pending: {emerging_waiting}.",
        ]
    lines.append("Run Metadata: analysis ready • saved data mode • provider calls 0 • FMP calls 0.")
    return (
        '<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;padding:22px 24px;margin:18px 0 16px;">'
        '<div style="font-size:12px;font-weight:800;color:#2563eb;text-transform:uppercase;letter-spacing:.05em;margin-bottom:8px;">Today&apos;s Readout</div>'
        f'{html_bullets(lines, limit=8)}'
        "</div>"
    )


def _readiness_mix_line(setups: list[dict[str, Any]], emerging: list[dict[str, Any]]) -> str:
    setup_counts = _status_counts(setups)
    emerging_counts = _status_counts(emerging)
    setup_text = _status_counts_text(setup_counts) or "setup statuses are shown on each card"
    emerging_text = _status_counts_text(emerging_counts) or "emerging statuses are shown on each card"
    return f"Readiness mix: S&P 500 {setup_text}; Emerging {emerging_text}."


def _status_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        status = str(item.get("actionability_status") or item.get("readiness_badge") or item.get("ready_to_enter_status") or "Watch-First")
        if status.startswith("Not Ready - "):
            status = status.replace("Not Ready - ", "", 1)
        counts[status] = counts.get(status, 0) + 1
    return counts


def _status_counts_text(counts: dict[str, int]) -> str:
    return ", ".join(f"{count} {status}" for status, count in counts.items() if status)


def _render_sp500_movers_snapshot(section: DigestSection | None) -> str:
    if not section:
        return _empty("S&P 500 movers output is unavailable.")
    summary = section.summary
    metrics = '<div style="font-size:0;margin:0 -5px 10px;">' + "".join(
        _small_stat(label, value)
        for label, value in [
            ("Movers", len(section.items)),
            ("Considered", summary.get("candidates_considered", 0)),
            ("Provider calls", summary.get("provider_calls_made", 0)),
            ("FMP calls", summary.get("fmp_calls_made", 0)),
        ]
    ) + "</div>"
    tickers = ", ".join(str(item.get("ticker")) for item in section.items[:5]) or "none"
    return metrics + html_bullets([f"Top movers: {tickers}.", "Movers are informational and are not automatically picks.", "Ranking uses price move, volume, ATR move, and freshness."], limit=3)


def _render_sp500_movers_cards(section: DigestSection | None) -> str:
    if not section or not section.items:
        return _empty("No S&P 500 movers were available from saved local data.")
    cards = []
    for item in section.items[:5]:
        move = item.get("percent_change_1d")
        move_text = f"{move:+.2f}%" if isinstance(move, (int, float)) else _display(move)
        rel = item.get("relative_volume")
        rel_text = f"{rel:.2f}x" if isinstance(rel, (int, float)) else _display(rel)
        atr = item.get("atr_move")
        atr_text = f"{atr:.2f} ATR" if isinstance(atr, (int, float)) else _display(atr)
        bullets = [
            f"Move: {move_text}.",
            f"Relative volume: {rel_text}.",
            f"ATR move: {atr_text}.",
            _selection_source_panel_text(item),
            str(item.get("move_reason") or "Price and volume action ranked strongly in saved local data."),
        ]
        cards.append(
            '<div style="border:1px solid #e5e7eb;border-radius:12px;padding:14px;margin:12px 0;background:#fbfdff;">'
            f'<div style="font-size:13px;font-weight:800;color:#2563eb;text-transform:uppercase;letter-spacing:.05em;">Mover {int(item.get("rank") or 0):02d}</div>'
            f'<div style="font-size:21px;font-weight:800;color:#111827;margin-top:5px;">{escape(str(item.get("ticker") or ""))} <span style="font-size:14px;color:#64748b;font-weight:700;">{escape(str(item.get("company_name") or ""))}</span></div>'
            f'<div style="font-size:13px;color:#64748b;margin-top:4px;">{escape(str(item.get("sector") or "Unknown"))} &bull; {escape(str(item.get("mover_type") or "Unusual Volume Watch"))} &bull; Current {_money(item.get("current_price"))}</div>'
            f'{html_bullets(bullets, limit=4)}'
            "</div>"
        )
    return "".join(cards)


def _emerging_title(section: DigestSection | None, config: dict[str, Any]) -> str:
    target = int((section.summary.get("top_n") if section else config.get("_emerging_top_n")) or 5)
    return f"Emerging Leaders / Pre-Breakout Watch — {min(target, len(section.items) if section else 0)}"


def _render_emerging_leaders_cards(section: DigestSection | None) -> str:
    if not section:
        return _empty("Emerging Leaders output is unavailable.")
    items = list(section.items or [])
    if not items:
        reasons = section.summary.get("ready_gate_top_reasons", {}) if isinstance(section.summary.get("ready_gate_top_reasons"), dict) else {}
        bullets = ["No valid emerging leader card was available from saved local data today."]
        if reasons:
            bullets.append("Main blockers: " + ", ".join(f"{humanize_flag(key)} ({value})" for key, value in list(reasons.items())[:3]) + ".")
        bullets.append("Hard-excluded candidates are retained in diagnostics rather than shown as full cards.")
        return html_bullets(bullets, limit=4)
    return "".join(_compact_emerging_card(item, index) for index, item in enumerate(items[:5], start=1))


def _emerging_card_is_complete(item: dict[str, Any]) -> bool:
    if not isinstance(item, dict) or item.get("completion_status") != "complete":
        return False
    required = [
        "current_price",
        "breakout_level",
        "entry_zone",
        "target_1",
        "target_2",
        "invalidation_level",
        "reward_risk",
        "time_horizon",
        "activation_trigger",
        "review_signals",
        "atr_check",
        "volume_confirmation",
        "relative_strength",
        "thesis_bullets",
        "caution_bullets",
    ]
    return all(_present_emerging_value(item.get(key)) for key in required)


def _present_emerging_value(value: Any) -> bool:
    if isinstance(value, list):
        return bool(value)
    if value in {None, "", "n/a", "Unknown"}:
        return False
    return True


def _render_sp500_picks_snapshot(section: DigestSection | None, config: dict[str, Any]) -> str:
    if not section:
        return _empty("S&P 500 picks output is unavailable.")
    requested = int(config.get("_sp500_top_picks") or config.get("_sp500_top_n") or section.summary.get("top_n") or 5)
    selected = len(section.items)
    pending = section.summary.get("pending_candidates", []) if isinstance(section.summary.get("pending_candidates"), list) else []
    bullets = [
        f"{selected} complete pick(s) available; requested {requested}.",
        "Picks require complete entry, targets, invalidation, ATR, volume, and relative strength.",
        "Pending names are compact only and are not rendered as pick cards.",
    ]
    if pending:
        bullets.append(f"{len(pending)} pending name(s) need complete saved research-plan data.")
    if selected == 0:
        reasons = section.summary.get("pick_gate_top_reasons", {}) if isinstance(section.summary.get("pick_gate_top_reasons"), dict) else {}
        if reasons:
            bullets.append("Main blockers: " + ", ".join(f"{humanize_flag(key)} ({value})" for key, value in list(reasons.items())[:3]) + ".")
        if section.summary.get("research_plan_repair_attempted"):
            bullets.append(f"{PRODUCT_BRAND} attempted local plan repair for {section.summary.get('research_plan_repair_attempt_count', 0)} candidate(s).")
    return html_bullets(bullets, limit=4)


def _sp500_picks_title(section: DigestSection | None, config: dict[str, Any]) -> str:
    target = int((section.summary.get("top_n") if section else config.get("_sp500_top_n")) or 5)
    return f"S&P 500 Top {min(target, len(section.items) if section else 0)} Setups"


def _render_sp500_sector_overlap_summary(movers: DigestSection | None, picks: DigestSection | None) -> str:
    pick_items = picks.items if picks else []
    mover_items = movers.items if movers else []
    sectors: dict[str, int] = {}
    for item in pick_items:
        sector = str(item.get("sector") or "Unknown")
        sectors[sector] = sectors.get(sector, 0) + 1
    sector_lines = [f"{sector}: {count}" for sector, count in sectors.items()] or ["No complete picks available."]
    mover_tickers = {str(item.get("ticker") or "").upper() for item in mover_items}
    pick_tickers = {str(item.get("ticker") or "").upper() for item in pick_items}
    overlap = sorted(ticker for ticker in mover_tickers & pick_tickers if ticker)
    bullets = ["Sector Mix: " + "; ".join(sector_lines) + "."]
    concentrated = [sector for sector, count in sectors.items() if count > 2]
    if concentrated:
        bullets.append(f"Sector concentration: {', '.join(concentrated)} has more than two picks; review sector-level exposure before acting.")
    else:
        bullets.append("No sector has more than two picks.")
    if overlap:
        bullets.append("Mover / Pick Overlap: " + ", ".join(overlap) + ".")
    else:
        bullets.append("Mover / Pick Overlap: None today.")
    return html_bullets(bullets, limit=4)


def _render_sp500_nightly_risk_desk(bundle: DigestDataBundle, by_id: dict[str, DigestSection]) -> str:
    movers = by_id.get("sp500_movers")
    picks = by_id.get("sp500_top5")
    emerging = by_id.get("emerging_leaders")
    scoped = {str(item.get("ticker") or "").upper() for item in (movers.items if movers else []) + (picks.items if picks else []) + (emerging.items if emerging else [])}
    high_risk = by_id.get("high_risk").items if by_id.get("high_risk") else []
    review = by_id.get("review_queue").items if by_id.get("review_queue") else []
    bullets = [
        f"Risk desk is scoped to {len(scoped)} mover/setup/emerging ticker(s).",
        "Pending candidates are not treated as picks.",
        "Use full HTML reports for risk context when report attachments are enabled.",
    ]
    risk_map: dict[tuple[str, str], dict[str, Any]] = {}

    def add_risk(item: dict[str, Any], source: str, raw_label: Any) -> None:
        ticker = str(item.get("ticker") or "").upper()
        if not ticker or ticker not in scoped:
            return
        label = _risk_label(raw_label)
        if not label:
            return
        key = (ticker, label.lower())
        record = risk_map.setdefault(key, {"ticker": ticker, "label": label, "sources": []})
        if source not in record["sources"]:
            record["sources"].append(source)

    for source, section in (("Top Movers", movers), ("Top Setups", picks), ("Emerging Leaders", emerging)):
        for item in section.items if section else []:
            for label in _item_risk_labels(item):
                add_risk(item, source, label)
    for item in high_risk + review:
        risks = item.get("risk_flags") or ([item.get("main_risk")] if item.get("main_risk") else []) or [item.get("key_risk") or "risk review"]
        for risk in risks[:2]:
            add_risk(item, "Risk Desk", risk)

    if not risk_map:
        bullets.append("No high-priority risk rows were found for today's movers and picks.")
    risk_rows = []
    source_order = {"Top Setups": 0, "Emerging Leaders": 1, "Top Movers": 2, "Risk Desk": 3}
    for record in list(risk_map.values())[:5]:
        sources = sorted(record["sources"], key=lambda value: source_order.get(value, 99))
        risk_rows.append(
            f'<div style="font-size:14px;color:#111827;margin:7px 0;"><strong>{escape(str(record["ticker"]))}</strong> '
            f'<span style="color:#64748b;">{escape(str(record["label"]))}</span>'
            f'<div style="font-size:12px;color:#64748b;">Sources: {escape(", ".join(sources))}</div></div>'
        )
    top = "<p style=\"font-weight:700;margin:12px 0 4px;color:#0f172a;\">Scoped risk review</p>" + "".join(risk_rows) if risk_rows else ""
    return html_bullets(bullets, limit=4) + top


def _item_risk_labels(item: dict[str, Any]) -> list[str]:
    labels: list[str] = []
    for key in ("risk_flags", "main_risk_bullets", "caution_bullets"):
        value = item.get(key)
        if isinstance(value, list):
            labels.extend(str(part) for part in value[:3])
        elif value:
            labels.append(str(value))
    if str(item.get("relative_strength") or "").lower().startswith("benchmark unavailable"):
        labels.append("Relative strength benchmark unavailable")
    if str(item.get("event_risk_label") or "") == "Event data unavailable":
        labels.append("Event data unavailable")
    return _dedupe([label for label in labels if label])


def _risk_label(value: Any) -> str:
    text = humanize_flag(value)
    lowered = text.lower()
    if "partial data" in lowered:
        return "Partial data warning"
    if "benchmark" in lowered and "unavailable" in lowered:
        return "Relative strength benchmark unavailable"
    if "event" in lowered and "unavailable" in lowered:
        return "Event data unavailable"
    if "validate current price" in lowered or "watch-first" in lowered:
        return ""
    return text[:90]


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        key = value.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(value)
    return output


def _sp500_editorial_intro(bundle: DigestDataBundle, section: DigestSection | None) -> str:
    count = len(section.items) if section else 0
    requested = int((section.summary.get("top_n") if section else 5) or 5)
    tickers = ", ".join(str(item.get("ticker")) for item in (section.items if section else [])[:5])
    if count >= requested:
        copy = (
            f"Today&apos;s S&amp;P 500 mode is focused on {count} complete research setup(s): {escape(tickers or 'none')}. "
            "Each setup passed the local completeness gate for entry, targets, invalidation, reward/risk, ATR, volume, and relative strength. "
            "Full HTML reports are attached to this email."
        )
    elif count:
        copy = (
            f"Only {count} complete research setup(s) were available from saved outputs today: {escape(tickers or 'none')}. "
            "Additional Core 50 names are listed as pending watchlist candidates because complete setup levels are not available. "
            "Full HTML reports are attached to this email."
        )
    else:
        copy = (
            "No complete S&amp;P 500 research setup passed the saved-output completeness gate today. "
            "High-quality Core 50 names are listed as pending watchlist candidates instead of incomplete setup cards. "
            "Full HTML reports are attached to this email."
        )
    return (
        '<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;padding:22px 24px;margin:18px 0 16px;">'
        f'<p style="margin:0;color:#374151;font-size:16px;line-height:1.58;">{copy}</p>'
        "</div>"
    )


def _render_sp500_top5_summary(section: DigestSection | None) -> str:
    if not section:
        return _empty("S&P 500 Top 5 output is unavailable.")
    summary = section.summary
    metrics = '<div style="font-size:0;margin:0 -5px 10px;">' + "".join(
        _small_stat(label, value)
        for label, value in [
            ("Selected", len(section.items)),
            ("Considered", summary.get("candidates_considered", 0)),
            ("Pending", summary.get("pending_candidate_count", 0)),
            ("Provider calls", summary.get("provider_calls_made", 0)),
            ("FMP calls", summary.get("fmp_calls_made", 0)),
        ]
    ) + "</div>"
    sectors = summary.get("sector_counts", {}) if isinstance(summary.get("sector_counts"), dict) else {}
    sector_text = ", ".join(f"{name}: {count}" for name, count in sectors.items()) or "n/a"
    requested = int(summary.get("top_n_requested") or summary.get("top_n") or 5)
    lines = [
        f"Complete setup tickers: {', '.join(str(item.get('ticker')) for item in section.items) or 'none'}.",
        f"Sector coverage: {sector_text}.",
        "Email is self-contained; full supporting HTML reports are attached.",
    ]
    if len(section.items) < requested:
        lines.insert(0, f"Only {len(section.items)} complete setup(s) were available; requested {requested}.")
    return metrics + html_bullets(lines, limit=4)


def _render_sp500_top5_quick_reference(section: DigestSection | None) -> str:
    items = [item for item in (section.items if section else []) if _sp500_card_is_complete(item)]
    if not items:
        return _empty("No complete S&P 500 research setups were available.")
    rows = []
    for item in items[:5]:
        rows.append(
            "<tr>"
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("rank") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("sector") or "Unknown"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(humanize_signal(item.get("signal")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("setup_type") or "Research Setup"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("plan_status") or "Plan Unavailable"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_money(item.get("current_price")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("entry_zone") or "n/a"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_money(item.get("target_1")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_money(item.get("target_2")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_money(item.get("invalidation")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("reward_risk") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("time_horizon") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("setup_quality_band") or ""))} {escape(str(item.get("setup_quality_score") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("atr_check") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("volume_confirmation") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("relative_strength") or ""))}</td>'
            "</tr>"
        )
    return _table("".join(rows), ["#", "Ticker", "Sector", "Signal", "Setup", "Plan Status", "Current", "Entry Zone", "Target 1", "Target 2", "Invalidation", "R/R", "Time Horizon", "Setup Quality", "ATR", "Volume", "Relative Strength"])


def _render_sp500_top5_cards(section: DigestSection | None) -> str:
    items = list(section.items if section else [])
    if not items:
        return _render_no_complete_picks(section)
    return "".join(_compact_sp500_setup_card(item, index) for index, item in enumerate(items[:5], start=1))


def _render_no_complete_picks(section: DigestSection | None) -> str:
    summary = section.summary if section else {}
    reasons = summary.get("ready_gate_top_reasons", {}) if isinstance(summary.get("ready_gate_top_reasons"), dict) else {}
    bullets = ["No actionable S&P 500 setup cards were available from saved local data today."]
    if reasons:
        bullets.append("Main blockers:")
        for reason, count in list(reasons.items())[:4]:
            bullets.append(f"{count} candidate(s): {humanize_flag(reason)}.")
    bullets.append("Excluded candidates are retained in local actionability diagnostics.")
    return html_bullets(bullets, limit=8)


def _compact_sp500_setup_card(item: dict[str, Any], index: int) -> str:
    ticker = escape(str(item.get("ticker") or ""))
    company = escape(str(item.get("company_name") or ""))
    status = _readiness_badge(item)
    readout = _one_line_readout(item)
    caution = _one_line_caution(item)
    next_condition = _next_condition(item, kind="sp500")
    panel = _compact_plan_panel(
        [
            ("Current Price", _money(item.get("current_price"))),
            ("Readiness Badge", str(item.get("actionability_status") or item.get("readiness_badge") or "Watch-First")),
            ("Plan Status", str(item.get("plan_status") or item.get("actionability_status") or "Actionable")),
            ("Ideal Entry Zone", str(item.get("entry_zone") or _entry_zone_from_bounds(item))),
            ("Target 1", _money(item.get("target_1"))),
            ("Target 2", _money(item.get("target_2"))),
            ("Invalidation Level", _money(item.get("invalidation") or item.get("invalidation_level"))),
            ("Reward/Risk", _rr_text(item)),
            ("Time Horizon", str(item.get("time_horizon") or "Manual timing review")),
            ("Activation Trigger", _activation_text(item)),
            ("Setup Quality", _setup_quality_text(item)),
            ("ATR Check", str(item.get("atr_check") or item.get("atr_check_label") or "Unavailable")),
            ("Volume Confirmation", str(item.get("volume_confirmation") or item.get("volume_confirmation_label") or "Unavailable")),
            ("Relative Strength", str(item.get("relative_strength") or item.get("relative_strength_label") or "Unavailable")),
            ("Event Risk", _event_risk_text(item)),
            ("News Gate", _news_gate_panel_text(item)),
            ("Quote Source", _quote_source_panel_text(item)),
            ("Selection", _selection_source_panel_text(item)),
        ]
    )
    return (
        '<div style="border:1px solid #dbe4ef;border-radius:12px;padding:15px;margin:12px 0;background:#ffffff;">'
        f'<div style="font-size:12px;font-weight:800;color:#2563eb;text-transform:uppercase;letter-spacing:.05em;">S&amp;P 500 Setup {index:02d}</div>'
        f'<div style="font-size:20px;font-weight:800;color:#111827;margin-top:5px;">{ticker} <span style="font-size:14px;color:#64748b;font-weight:700;">{company}</span></div>'
        f'<div style="font-size:13px;color:#64748b;margin-top:4px;">{escape(humanize_signal(item.get("signal")))} &bull; {escape(str(item.get("setup_type") or "Research Setup"))} &bull; {_badge_html(status, ready=bool(item.get("ready_to_enter")))} &bull; Horizon {escape(str(item.get("time_horizon") or "Manual timing review"))}</div>'
        f'{panel}'
        f'{_latest_news_html(item)}'
        f'<p style="margin:10px 0 0;color:#374151;font-size:14px;line-height:1.5;"><strong>Readout:</strong> {escape(readout)}</p>'
        f'<p style="margin:6px 0 0;color:#64748b;font-size:13px;line-height:1.45;"><strong>Caution:</strong> {escape(caution)}</p>'
        f'<p style="margin:6px 0 0;color:#0f172a;font-size:13px;line-height:1.45;"><strong>Next condition:</strong> {escape(next_condition)}</p>'
        "</div>"
    )


def _compact_emerging_card(item: dict[str, Any], index: int) -> str:
    ticker = escape(str(item.get("ticker") or ""))
    company = escape(str(item.get("company_name") or ""))
    status = _readiness_badge(item)
    readout = _one_line_readout(item, emerging=True)
    caution = _one_line_caution(item)
    next_condition = _next_condition(item, kind="emerging")
    panel = _compact_plan_panel(
        [
            ("Current Price", _money(item.get("current_price"))),
            ("Readiness Badge", str(item.get("actionability_status") or status)),
            ("Stage", str(item.get("pre_breakout_stage") or item.get("setup_stage") or status)),
            ("Breakout Level", _money(item.get("breakout_level"))),
            ("Distance to Breakout", _percent_text(item.get("distance_to_breakout_pct"))),
            ("Trigger Price", _money(item.get("trigger_price") or item.get("breakout_level"))),
            ("Ideal Entry Zone", str(item.get("entry_zone") or _entry_zone_from_bounds(item))),
            ("Target 1", _money(item.get("target_1"))),
            ("Target 2", _money(item.get("target_2"))),
            ("Invalidation Level", _money(item.get("invalidation_level") or item.get("invalidation"))),
            ("Reward/Risk", _rr_text(item)),
            ("Time Horizon", str(item.get("time_horizon") or "Manual timing review")),
            ("Activation Trigger", _activation_text(item)),
            ("Setup Quality", _setup_quality_text(item)),
            ("ATR Check", str(item.get("atr_check") or item.get("atr_check_label") or "Unavailable")),
            ("Volume / Accumulation", str(item.get("volume_confirmation") or item.get("accumulation_label") or "Unavailable")),
            ("Relative Strength", str(item.get("relative_strength") or item.get("relative_strength_label") or "Unavailable")),
            ("Event Risk", _event_risk_text(item)),
            ("News Gate", _news_gate_panel_text(item)),
            ("Quote Source", _quote_source_panel_text(item)),
            ("Selection", _selection_source_panel_text(item)),
        ]
    )
    return (
        '<div style="border:1px solid #dbe4ef;border-radius:12px;padding:15px;margin:12px 0;background:#ffffff;">'
        f'<div style="font-size:12px;font-weight:800;color:#16a34a;text-transform:uppercase;letter-spacing:.05em;">Emerging Leader {index:02d}</div>'
        f'<div style="font-size:20px;font-weight:800;color:#111827;margin-top:5px;">{ticker} <span style="font-size:14px;color:#64748b;font-weight:700;">{company}</span></div>'
        f'<div style="font-size:13px;color:#64748b;margin-top:4px;">{escape(str(item.get("theme") or "Unknown / Other"))} &bull; {_badge_html(status, ready=bool(item.get("ready_to_enter")))} &bull; Horizon {escape(str(item.get("time_horizon") or "Manual timing review"))}</div>'
        f'{panel}'
        f'{_latest_news_html(item)}'
        f'<p style="margin:10px 0 0;color:#374151;font-size:14px;line-height:1.5;"><strong>Readout:</strong> {escape(readout)}</p>'
        f'<p style="margin:6px 0 0;color:#64748b;font-size:13px;line-height:1.45;"><strong>Caution:</strong> {escape(caution)}</p>'
        f'<p style="margin:6px 0 0;color:#0f172a;font-size:13px;line-height:1.45;"><strong>Next condition:</strong> {escape(next_condition)}</p>'
        "</div>"
    )


def _render_not_ready_watchlists(picks: DigestSection | None, emerging: DigestSection | None) -> str:
    blocks = []
    sp500 = _compact_not_ready_rows(picks, title="S&P 500 Additional Watchlist", kind="sp500")
    if sp500:
        blocks.append(sp500)
    emerging_rows = _compact_not_ready_rows(emerging, title="Emerging Additional Watchlist", kind="emerging")
    if emerging_rows:
        blocks.append(emerging_rows)
    return "".join(blocks) if blocks else _empty("No additional not-ready watchlist names beyond the displayed cards.")


def _compact_not_ready_rows(section: DigestSection | None, *, title: str, kind: str) -> str:
    if not section:
        return ""
    items = section.summary.get("not_ready_candidates", []) if isinstance(section.summary.get("not_ready_candidates"), list) else []
    if not items:
        items = section.summary.get("pending_candidates", []) if isinstance(section.summary.get("pending_candidates"), list) else []
    if not items:
        return ""
    rows = []
    for item in items[:5]:
        ticker = str(item.get("ticker") or "")
        status = str(item.get("ready_to_enter_status") or item.get("plan_status") or item.get("pre_breakout_stage") or "Not Ready")
        condition = _not_ready_condition(item, kind=kind)
        rows.append(f"<li><strong>{escape(ticker)}</strong> - {escape(status)} - {escape(condition)}</li>")
    return (
        f'<div style="margin:0 0 12px;"><div style="font-weight:800;color:#0f172a;margin-bottom:6px;">{escape(title)}</div>'
        '<ul style="margin:4px 0 0;padding-left:18px;color:#374151;line-height:1.5;">'
        + "".join(rows)
        + "</ul></div>"
    )


def _not_ready_names(picks: DigestSection | None, emerging: DigestSection | None) -> list[str]:
    names: list[str] = []
    for section in (picks, emerging):
        if not section:
            continue
        for item in section.summary.get("not_ready_candidates", []) if isinstance(section.summary.get("not_ready_candidates"), list) else []:
            ticker = str(item.get("ticker") or "")
            if ticker:
                names.append(ticker)
    return names


def _render_common_notes() -> str:
    return html_bullets(
        [
            "Most setup candidates are Watch, not Buy.",
            "Event data may be unavailable in saved outputs; manually verify earnings and catalysts.",
            "SPY/sector ETF cache may be unavailable; Qavorel may use Core 50 peer medians.",
            "Waiting setups are not ready-to-enter until their listed next condition is met.",
        ],
        limit=4,
    )


def _not_ready_condition(item: dict[str, Any], *, kind: str) -> str:
    blockers = item.get("ready_to_enter_blockers") if isinstance(item.get("ready_to_enter_blockers"), list) else []
    status = str(item.get("ready_to_enter_status") or "")
    blocker = str(status if status else blockers[0] if blockers else item.get("completion_reason_display") or "needs active entry condition")
    if "Pullback" in blocker and item.get("entry_zone"):
        return f"needs price inside {item.get('entry_zone')}"
    trigger = item.get("trigger_price") or item.get("breakout_level")
    if "Breakout Trigger Pending" in blocker and trigger:
        return f"needs close above {_money(trigger)}"
    rr = item.get("current_price_rr_to_target_2")
    if "Weak Current R/R" in blocker and rr:
        return f"current R/R {rr}R is below threshold"
    return humanize_flag(blocker)


def _next_condition(item: dict[str, Any], *, kind: str) -> str:
    if item.get("next_action_condition"):
        return str(item.get("next_action_condition"))
    if item.get("ready_to_enter"):
        if kind == "emerging":
            trigger = item.get("trigger_price") or item.get("breakout_level")
            if trigger:
                return f"Setup remains active while price holds the trigger area near {_money(trigger)} with constructive volume."
            return "Setup remains active while the entry trigger stays valid."
        return "Setup remains active while price stays inside the entry zone with constructive volume."
    return _not_ready_condition(item, kind=kind)


def _readiness_badge(item: dict[str, Any]) -> str:
    status = str(item.get("actionability_status") or item.get("readiness_badge") or item.get("ready_to_enter_status") or "Watch-First")
    if status.startswith("Not Ready - "):
        status = status.replace("Not Ready - ", "", 1)
    return status or "Watch-First"


def _badge_html(label: str, *, ready: bool) -> str:
    color = "#16a34a" if ready else "#b45309"
    background = "#ecfdf5" if ready else "#fffbeb"
    border = "#bbf7d0" if ready else "#fde68a"
    return (
        f'<span style="display:inline-block;background:{background};border:1px solid {border};'
        f'color:{color};border-radius:999px;padding:2px 8px;font-size:12px;font-weight:800;">{escape(label)}</span>'
    )


def _compact_plan_panel(rows: list[tuple[str, str]]) -> str:
    clean_rows = []
    for label, value in rows:
        text = str(value or "")
        if label == "Quote Source" and not text:
            continue
        clean_rows.append((label, text if text and text.lower() != "n/a" else "Unavailable"))
    rendered = "".join(
        "<tr>"
        f'<td style="padding:5px 7px;color:#cbd5e1;font-size:12px;width:45%;">{escape(label)}</td>'
        f'<td style="padding:5px 7px;color:#fff;font-size:12px;font-weight:700;text-align:right;">{escape(value)}</td>'
        "</tr>"
        for label, value in clean_rows
    )
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" width="100%" '
        'style="background:#0f172a;border-radius:8px;margin-top:10px;border-collapse:collapse;">'
        f"{rendered}</table>"
    )


def _entry_zone_from_bounds(item: dict[str, Any]) -> str:
    low = item.get("ideal_entry_low")
    high = item.get("ideal_entry_high")
    if low is not None and high is not None:
        return f"{_money(low)} - {_money(high)}"
    return "Unavailable"


def _activation_text(item: dict[str, Any]) -> str:
    value = item.get("activation_trigger")
    if value:
        return str(value)
    bullets = item.get("activation_trigger_bullets")
    if isinstance(bullets, list) and bullets:
        return str(bullets[0])
    status = _readiness_badge(item)
    if "Pullback" in status:
        return "Wait for price to enter the preferred entry zone."
    if "Trigger" in status:
        return "Wait for the breakout trigger to activate on constructive volume."
    return "Validate price remains inside the active plan window."


def _setup_quality_text(item: dict[str, Any]) -> str:
    score = item.get("setup_quality_score")
    band = item.get("setup_quality_band") or item.get("setup_quality")
    if isinstance(score, (int, float)):
        return f"{band or 'Setup Quality'} {score:.0f}/100"
    if score:
        return f"{band or 'Setup Quality'} {score}"
    return str(band or "Unavailable")


def _event_risk_text(item: dict[str, Any]) -> str:
    if item.get("latest_news_checked") is False or item.get("news_gate_status") in {"unavailable", "stale", "blocked"}:
        return f"{item.get('catalyst_risk_label') or 'News unavailable'}; sandbox impact: {item.get('sandbox_eligibility_impact') or 'sandbox blocked by default'}"
    if item.get("catalyst_risk_label"):
        return f"{item.get('catalyst_risk_label')} ({item.get('news_gate_status') or 'news gate checked'})"
    label = item.get("event_risk_label") or item.get("event_risk")
    if label:
        return str(label)
    bullets = item.get("event_risk_bullets")
    if isinstance(bullets, list) and bullets:
        return str(bullets[0])
    return "Latest news unavailable; sandbox blocked by default until catalyst gate is checked"


def _news_gate_panel_text(item: dict[str, Any]) -> str:
    checked = "yes" if item.get("latest_news_checked") else "no"
    status = str(item.get("news_gate_status") or "unavailable")
    risk = str(item.get("catalyst_risk_label") or "News Unavailable")
    return f"Checked: {checked}; {risk}; gate {status}"


def _quote_source_panel_text(item: dict[str, Any]) -> str:
    if not (item.get("quote_provider") or item.get("price_provider")):
        return ""
    provider = str(item.get("quote_provider") or item.get("price_provider") or "saved/local")
    status = str(item.get("quote_realtime_status") or item.get("quote_status") or "unknown")
    freshness = str(item.get("quote_freshness_status") or item.get("price_freshness") or "unknown")
    return f"{provider}; {status}; {freshness}"


def _selection_source_panel_text(item: dict[str, Any]) -> str:
    text = str(item.get("selection_badge") or "").strip()
    if text:
        return text
    evidence = item.get("selection_evidence") if isinstance(item.get("selection_evidence"), dict) else {}
    pool = evidence.get("selected_source_pool") or item.get("selected_source_pool") or item.get("fill_pool_name") or item.get("mover_fill_source")
    if not pool:
        return "Source not recorded"
    repeat = "Repeated" if evidence.get("is_repeat_pick") or item.get("is_repeat_pick") else "New today"
    quote = "fresh quote yes" if evidence.get("fresh_quote_used") or item.get("fresh_quote_used") else "fresh quote no"
    news = "fresh news yes" if evidence.get("fresh_news_used") or item.get("fresh_news_used") else "fresh news no"
    return f"Source: {pool}; {repeat}; {quote}; {news}"


def _latest_news_html(item: dict[str, Any]) -> str:
    checked = "yes" if item.get("latest_news_checked") else "no"
    risk = str(item.get("catalyst_risk_label") or "News Unavailable")
    gate = str(item.get("news_gate_status") or "unavailable")
    headline = _safe_source_text(item.get("latest_material_headline"))
    if not headline:
        latest = item.get("latest_news") if isinstance(item.get("latest_news"), dict) else {}
        headline = _safe_source_text(latest.get("top_headline"))
    impact = str(item.get("sandbox_eligibility_impact") or ("sandbox blocked by default" if checked == "no" else "news gate checked"))
    provider_note = _news_provider_note(item)
    return (
        f'<p style="margin:8px 0 0;color:#475569;font-size:12px;line-height:1.4;"><strong>Latest News:</strong> checked {escape(checked)}; risk {escape(risk)}; News Gate {escape(gate)}; headline {escape(headline or "none available")}; Sandbox eligibility impact: {escape(impact)}{escape(provider_note)}</p>'
    )


def _news_provider_note(item: dict[str, Any]) -> str:
    attempts = item.get("provider_attempts") if isinstance(item.get("provider_attempts"), list) else []
    marketaux_skipped = any(
        str(attempt.get("provider") or "").replace("-", "_") == "marketaux"
        and str(attempt.get("provider_status") or "") == "marketaux_skipped_due_to_restricted_capability"
        for attempt in attempts
        if isinstance(attempt, dict)
    )
    if not marketaux_skipped:
        return ""
    provider = str(item.get("news_provider_used") or "")
    if provider == "finnhub":
        return "; Provider: Finnhub; Marketaux skipped because current key/plan is restricted"
    return "; Marketaux restricted; fallback provider/cache did not pass"


def _percent_text(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{value:.2f}%"
    text = str(value or "")
    return text if text else "Unavailable"


def _rr_text(item: dict[str, Any]) -> str:
    value = item.get("current_price_rr_to_target_2") or item.get("rr_from_current_price_to_target_2") or item.get("reward_risk_from_current") or item.get("reward_risk")
    if isinstance(value, (int, float)):
        return f"{value:.2f}R"
    text = str(value or "")
    return text if text else "Available in report"


def _one_line_readout(item: dict[str, Any], *, emerging: bool = False) -> str:
    status = _readiness_badge(item)
    if not item.get("ready_to_enter"):
        if emerging:
            if "Trigger" in status:
                return "Pre-breakout candidate is actionable through the listed trigger condition."
            if "Accumulation" in status or "Watch" in status:
                return "Emerging candidate has constructive evidence and a defined next condition."
            return "Emerging candidate has complete saved plan levels and a defined next condition."
        if "Pullback" in status:
            return "High-quality setup with a defined pullback entry condition."
        if "Trigger" in status:
            return "Setup remains actionable through the listed trigger condition."
        if "Weak" in status:
            return "Setup quality is useful, but current-price reward/risk needs to improve."
    source = item.get("thesis_bullets") or item.get("top5_selection_bullets") or item.get("why_emerging_bullets") or []
    if isinstance(source, list) and source:
        return str(source[0])
    if emerging:
        return "Emerging setup has complete saved pre-breakout plan levels."
    return "Inside active entry window with complete saved research-plan levels."


def _one_line_caution(item: dict[str, Any]) -> str:
    status = _readiness_badge(item)
    if not item.get("ready_to_enter"):
        if "Pullback" in status:
            return "Use the listed entry zone before treating the setup as active."
        if "Trigger" in status:
            return "Use the listed trigger condition before treating the setup as active."
    source = item.get("caution_bullets") or item.get("why_watch_not_buy_bullets") or []
    if isinstance(source, list) and source:
        return str(source[0])
    return "Validate latest price, liquidity, and event risk manually before any decision."


def _sp500_card_is_complete(item: dict[str, Any]) -> bool:
    if not isinstance(item, dict) or not item.get("complete_research_setup"):
        return False
    required_values = [
        item.get("current_price"),
        item.get("entry_zone"),
        item.get("target_1"),
        item.get("target_2"),
        item.get("invalidation"),
        item.get("reward_risk"),
    ]
    if any(value in {None, "", "n/a"} for value in required_values):
        return False
    for key in ("atr_check", "volume_confirmation", "relative_strength"):
        if str(item.get(key) or "Unknown") == "Unknown":
            return False
    return True


def _render_sp500_pending_candidates(section: DigestSection | None) -> str:
    pending = section.summary.get("pending_candidates", []) if section and isinstance(section.summary.get("pending_candidates"), list) else []
    if not pending:
        return _empty("No pending watchlist candidates.")
    rows = []
    for item in pending[:5]:
        reasons = ", ".join(str(reason) for reason in (item.get("completion_reasons_display") or item.get("completion_reasons") or [])[:3]) or str(item.get("completion_reason_display") or "Incomplete setup")
        rows.append(
            f"<li><strong>{escape(str(item.get('ticker') or ''))}</strong> - Core score {escape(_display(item.get('core_watchlist_score')))} - {escape(reasons)}</li>"
        )
    return (
        '<p style="margin:0 0 8px;color:#374151;">The following high-quality Core 50 names ranked well, but full setup levels are not available in saved outputs:</p>'
        "<ul style=\"margin:4px 0 0;padding-left:18px;line-height:1.45;color:#374151;\">"
        + "".join(rows)
        + "</ul>"
    )


def _render_sp500_sector_note(section: DigestSection | None) -> str:
    if not section:
        return _empty("Sector coverage is unavailable.")
    sectors: dict[str, int] = {}
    for item in section.items:
        sector = str(item.get("sector") or "Unknown")
        sectors[sector] = sectors.get(sector, 0) + 1
    over = [name for name, count in sectors.items() if count > 2]
    bullets = [f"{len(sectors)} sector(s) represented across the Top 5."]
    if over:
        bullets.append(f"More than two names appear in {', '.join(over)} because eligible alternatives were limited.")
    else:
        bullets.append("Sector diversification kept the list from clustering in one group.")
    return html_bullets(bullets, limit=3)


def _render_attached_reports_notice(config: dict[str, Any], *, nightly: bool = False) -> str:
    body = '<div data-attachment-manifest-list="true"><p style="margin:0;color:#64748b;">Report packaging will be finalized before send.</p></div>'
    body += (
        '<p style="margin:10px 0 0;color:#64748b;font-size:13px;line-height:1.5;">'
        "Reports are generated locally. When attachments are enabled, HTML reports are included so this briefing can be reviewed outside the Qavorel workspace."
        "</p>"
    )
    return body


def _render_source_confidence(bundle: DigestDataBundle, by_id: dict[str, DigestSection]) -> str:
    provider = by_id.get("provider_quality").summary if by_id.get("provider_quality") else {}
    sections = [section for key, section in by_id.items() if key in {"sp500_movers", "sp500_top5", "emerging_leaders"}]
    provider_calls = sum(int((section.summary or {}).get("provider_calls_made") or 0) for section in sections)
    news_calls = sum(int((section.summary or {}).get("news_calls_made") or 0) for section in sections)
    candidate_count = sum(len(section.items or []) for section in sections)
    primary = str(provider.get("primary_provider") or "auto").upper()
    provider_status = provider.get("provider_display_status") or provider_status_to_human(provider.get("status") or bundle.status.provider_status)
    lines = [
        f"Quote/data: {provider_status}; primary route {primary}; provider calls recorded {provider_calls}.",
        f"News/catalyst: latest gate shown on setup cards; news calls recorded {news_calls}.",
        f"Setup plans: {candidate_count} displayed candidate card(s) carry quote, plan, and selection-source context.",
        "Broker actions: none for this research digest.",
    ]
    return html_bullets(lines, limit=4)


def _render_safety_status(bundle: DigestDataBundle, by_id: dict[str, DigestSection]) -> str:
    broker = by_id.get("broker_readiness").summary if by_id.get("broker_readiness") else {}
    new_orders = broker.get("new_orders_today", 0)
    live_enabled = bool(broker.get("live_place_enabled"))
    production_preview = bool(broker.get("production_preview_enabled"))
    lines = [
        "Research workflow only; this digest did not create or release trade tickets.",
        "No production orders were placed and no live orders were placed.",
        f"Live trading locked: {'no' if live_enabled else 'yes'}.",
        f"Production preview status: {'enabled separately' if production_preview else 'not used in this run'}.",
        f"Broker order count observed today: {new_orders}.",
    ]
    return html_bullets(lines, limit=5)


def _render_sp500_risk_desk(bundle: DigestDataBundle, by_id: dict[str, DigestSection]) -> str:
    summary = by_id.get("executive_summary").summary if by_id.get("executive_summary") else {}
    provider = by_id.get("provider_quality").summary if by_id.get("provider_quality") else {}
    high_risk = by_id.get("high_risk").items if by_id.get("high_risk") else []
    review = by_id.get("review_queue").items if by_id.get("review_queue") else []
    top_risks = (high_risk or review)[:3]
    bullets = [
        f"Data blocked: {_display(summary.get('data_blocked_count', 0))}.",
        f"Signal-blocking stale data: {_display(provider.get('signal_blocking_stale_candidate_count', summary.get('signal_blocking_stale_candidate_count', 0)))}.",
        f"Partial data warnings: {_display(provider.get('partial_data_warning_count', 0))}.",
        "Use attached reports for full risk context.",
    ]
    risk_rows = []
    for item in top_risks:
        risks = item.get("risk_flags") or ([item.get("main_risk")] if item.get("main_risk") else [])
        risk_text = humanize_flag(risks[0]) if risks else humanize_flag(item.get("key_risk") or "risk review")
        risk_rows.append(
            f'<div style="font-size:14px;color:#111827;margin:7px 0;"><strong>{escape(str(item.get("ticker") or ""))}</strong> '
            f'<span style="color:#64748b;">{escape(risk_text)}</span></div>'
        )
    top = "<p style=\"font-weight:700;margin:12px 0 4px;color:#0f172a;\">Top risk review</p>" + "".join(risk_rows) if risk_rows else ""
    return html_bullets(bullets, limit=4) + top


def _render_sp500_performance_check(by_id: dict[str, DigestSection]) -> str:
    backtest = by_id.get("backtest_snapshot").summary if by_id.get("backtest_snapshot") else {}
    technical_perf = by_id.get("technical_performance").summary if by_id.get("technical_performance") else {}
    completed = _number(backtest.get("completed_candidate_windows")) or 0
    pending = _number(backtest.get("pending_candidate_windows")) or 0
    if completed == 0 and pending:
        lines = [
            "Backtest is warming up.",
            "No completed forward windows yet.",
            f"{pending:.0f} windows are pending.",
            "Technical performance tracking is collecting events.",
        ]
    else:
        lines = [
            f"Completed windows: {_display(backtest.get('completed_candidate_windows'))}.",
            f"Pending windows: {_display(backtest.get('pending_candidate_windows'))}.",
            f"Technical events tracked: {_display(technical_perf.get('events_total', 0))}.",
            "Full performance context is included in the attached reports.",
        ]
    return html_bullets(lines, limit=4)


def _render_email_section(section: DigestSection) -> str:
    if section.kind == "executive_summary":
        return _render_executive_summary(section)
    if section.kind == "directional_signals":
        return _render_directional_signals(section)
    if section.kind == "directional_signal_note":
        return _render_directional_signal_note(section)
    if section.kind == "sector_watchlists":
        return _render_email_sector_highlights(section)
    if section.kind == "review_queue":
        return _render_email_review_queue(section)
    if section.kind == "freshness_provider_quality":
        return _render_email_data_provider(section)
    if section.kind == "technical_confirmation":
        return _render_technical_confirmation(section)
    if section.kind == "technical_performance":
        return _render_technical_performance(section)
    if section.kind == "backtest":
        return _render_backtest(section)
    return ""


def _metrics_row(bundle: DigestDataBundle) -> str:
    status = bundle.status
    metrics = [
        ("Universe Analyzed", status.universe_scanned),
        ("Candidates Scored", status.candidates_scored),
        ("Alerts", status.alert_count),
        ("Review Queue", status.review_queue_count),
        ("Provider Status", _provider_status_label(status.provider_status)),
    ]
    cells = []
    for label, value in metrics:
        cells.append(
            f'<td style="padding:10px 12px;border-right:1px solid #e5e7eb;">'
            f'<div style="font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:.04em;">{escape(str(label))}</div>'
            f'<div style="font-size:18px;font-weight:700;color:#111827;margin-top:2px;">{escape(_display(value))}</div>'
            f"</td>"
        )
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:14px 0;background:#ffffff;border:1px solid #e5e7eb;border-radius:10px;overflow:hidden;"><tr>{"".join(cells)}</tr></table>'


def _build_preheader(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    by_id = {section.section_id: section for section in sections}
    if by_id.get("sp500_movers") or by_id.get("sp500_top5"):
        movers = by_id.get("sp500_movers")
        picks = by_id.get("sp500_top5")
        ready_count = sum(1 for item in (picks.items if picks else []) if item.get("ready_to_enter"))
        emerging = by_id.get("emerging_leaders")
        emerging_ready = sum(1 for item in (emerging.items if emerging else []) if item.get("ready_to_enter"))
        return (
            f"{PRODUCT_BRAND} found {len(movers.items) if movers else 0} S&P 500 mover(s), "
            f"{len(picks.items) if picks else 0} displayed setup(s) with {ready_count} ready, "
            f"and {len(emerging.items) if emerging else 0} emerging leader(s) with {emerging_ready} ready."
        )
    summary = by_id.get("executive_summary").summary if by_id.get("executive_summary") else {}
    theme = _top_theme_name(by_id.get("sector_watchlists")) or "key sectors"
    provider_issue = ""
    provider = str(summary.get("provider_display_status") or provider_status_to_human(bundle.status.provider_status))
    if provider and provider.lower() not in {"healthy", "passed"}:
        provider_issue = f" Provider status is {provider.lower()}."
    return (
        f"{PRODUCT_BRAND} found {_display(summary.get('buy_count', 0))} Buy signal(s), "
        f"{_display(summary.get('sell_review_count', 0))} Sell Review name(s), "
        f"{_display(summary.get('data_blocked_count', 0))} data-blocked candidate(s), "
        f"with the strongest theme in {theme}.{provider_issue}"
    )


def _editorial_intro(bundle: DigestDataBundle, by_id: dict[str, DigestSection]) -> str:
    summary = by_id.get("executive_summary").summary if by_id.get("executive_summary") else {}
    technical = by_id.get("technical_confirmation").summary if by_id.get("technical_confirmation") else {}
    theme = _top_theme_name(by_id.get("sector_watchlists"))
    theme_sentence = f"{escape(theme)} is the strongest actionable theme" if theme else "Active watchlist groups define today&apos;s theme context"
    overextended = _number(technical.get("overextended_risk_count")) or 0
    technical_phrase = (
        f"{overextended:.0f} candidate(s) show technical overextension risk"
        if overextended
        else "technical confirmation remains constructive for the leading names"
    )
    provider = summary.get("provider_display_status") or provider_status_to_human(bundle.status.provider_status)
    data_mode = data_mode_to_human(summary.get("fmp_usage_mode"))
    copy = (
        f"Today&apos;s readout highlights {_display(summary.get('buy_count', 0))} Buy candidate(s) "
        f"and {_display(summary.get('sell_review_count', 0))} Sell Review name(s). "
        f"{theme_sentence}, while {escape(technical_phrase)}. "
        f"Critical data is fresh where available, provider status is {escape(str(provider).lower())}, "
        f"and this briefing used {escape(data_mode.lower())} without provider calls."
    )
    return (
        '<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;padding:22px 24px;margin:18px 0 16px;">'
        f'<p style="margin:0;color:#374151;font-size:16px;line-height:1.58;">{copy}</p>'
        "</div>"
    )


def _render_executive_snapshot(bundle: DigestDataBundle, by_id: dict[str, DigestSection]) -> str:
    summary = by_id.get("executive_summary").summary if by_id.get("executive_summary") else {}
    directional = by_id.get("directional_signals")
    counts = directional.summary.get("signal_counts", {}) if directional and isinstance(directional.summary.get("signal_counts"), dict) else {}
    watch_count = counts.get("WATCH", 0)
    cards = [
        ("Universe Analyzed", bundle.status.universe_scanned),
        ("Candidates Scored", bundle.status.candidates_scored),
        ("Buy Signals", summary.get("buy_count", counts.get("BUY", 0))),
        ("Sell Review", summary.get("sell_review_count", counts.get("SELL_REVIEW", 0))),
        ("Watchlist", watch_count),
        ("Provider Status", summary.get("provider_display_status") or provider_status_to_human(bundle.status.provider_status)),
    ]
    snapshot = '<div style="font-size:0;margin:0 -5px;">' + "".join(_metric_card(label, value) for label, value in cards) + "</div>"
    alert_line = (
        f"Alerts: {_display(summary.get('total_alert_count'))} total; "
        f"{_display(summary.get('critical_or_important_alert_count'))} critical or important; "
        f"{_display(summary.get('watch_info_alert_count'))} watch/info."
    )
    freshness_line = (
        f"Critical data: {'Fresh' if (_number(summary.get('critical_stale_candidate_count')) or 0) == 0 else 'Review needed'}; "
        f"optional catalyst data unavailable for {_display(summary.get('optional_unknown_candidate_count', 0))} candidate(s)."
    )
    return snapshot + html_bullets([alert_line, freshness_line], limit=3)


def _render_newsletter_signal_highlights(section: DigestSection | None) -> str:
    if section and section.kind == "directional_signal_note":
        return _empty("Signal detail was generated and moved to the research console.")
    if not section or not section.summary.get("enabled"):
        return _empty("Directional signals were not generated for this digest.")
    groups = section.summary.get("compact_groups", {}) if isinstance(section.summary.get("compact_groups"), dict) else {}
    blocks = []
    for key, label, cta in [
        ("STRONG_BUY", "Strong Buy", "Review candidate"),
        ("BUY", "Buy", "Review candidate"),
        ("SELL_REVIEW", "Sell Review", "Inspect risk context"),
        ("SELL", "Sell", "Inspect risk context"),
        ("WATCH", "Watchlist Leaders", "Open signal detail"),
    ]:
        rows = [item for item in groups.get(key, []) if isinstance(item, dict)][:3]
        if not rows:
            continue
        blocks.append(f'<div style="font-size:18px;font-weight:800;color:#0f172a;margin:14px 0 8px;">{escape(label)}</div>')
        for item in rows:
            context = humanize_flag(item.get("context") or "current signal context")
            confidence = _confidence_text_inline(item)
            blocks.append(
                _mini_candidate_card(
                    str(item.get("ticker") or ""),
                    [
                        f"Score {_display(item.get('score'))} &bull; Confidence {confidence}",
                        _signal_context_sentence(key, context),
                        f"Watch-out: {context}.",
                    ],
                    cta,
                    "signals",
                )
            )
    data_blocked = section.summary.get("data_blocked_count", 0)
    if data_blocked:
        blocks.append(f'<p style="margin:12px 0 0;color:#92400e;">Data Blocked: <strong>{escape(_display(data_blocked))}</strong></p>')
    report_path = section.summary.get("report_path")
    if report_path:
        blocks.append(_cta_link("Open signal report", _relative_path(str(report_path)), secondary=True))
    return "".join(blocks) if blocks else _empty(section.empty_message)


def _render_theme_watch(section: DigestSection | None, config: dict[str, Any]) -> str:
    if not section or not section.items:
        return _empty("No sector watchlist groups were available.")
    blocks = []
    for sector in section.items[:5]:
        title = str(sector.get("sector_group") or "Other / Unknown")
        summary = (
            f"{_display(sector.get('candidate_count'))} candidates &bull; "
            f"{_display(sector.get('buy_count', 0))} Buy &bull; "
            f"{_display(sector.get('sell_review_count', 0))} Sell Review &bull; "
            f"{escape(str(sector.get('news_status') or 'news unknown'))}"
        )
        candidates = []
        for item in sector.get("items", [])[:2]:
            candidates.append(
                f'<div style="font-size:14px;color:#111827;margin:6px 0;"><strong>{escape(str(item.get("ticker") or ""))}</strong> '
                f'<span style="color:#64748b;">{escape(humanize_signal(item.get("directional_signal")))} &bull; Score {escape(_display(item.get("score")))}</span></div>'
            )
        blocks.append(
            '<div style="border-top:1px solid #e5e7eb;padding:14px 0 12px;">'
            f'<div style="font-size:18px;font-weight:800;color:#0f172a;">{escape(title)}</div>'
            f'<div style="font-size:13px;color:#64748b;margin-top:3px;">{summary}</div>'
            f'{"".join(candidates)}'
            f'{_cta_link("Open sector watchlist", _interactive_anchor(config, "sectors"), secondary=True)}'
            "</div>"
        )
    return "".join(blocks)


def _render_research_plans(section: DigestSection | None, config: dict[str, Any]) -> str:
    if not section or not section.items:
        return _empty("Research plans are unavailable. Run research-plans-only from local outputs.")
    quick = section.summary.get("quick_reference", []) if isinstance(section.summary.get("quick_reference"), list) else []
    rows = []
    for index, item in enumerate(quick[:8], start=1):
        if not isinstance(item, dict):
            continue
        rows.append(
            "<tr>"
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{index}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{_signal_badge(str(item.get("signal") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("setup_type") or "n/a"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("plan_actionability_label") or item.get("plan_status_detail") or "Plan Unavailable"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_money(item.get("current_price")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_price_zone(item))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_money(item.get("target_2")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_money(item.get("invalidation_level")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("current_price_rr_label") or "Unknown"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("entry_zone_rr_label") or "Unknown"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_first(item.get("caution_bullets")) or "Review setup.")}</td>'
            "</tr>"
        )
    table = (
        '<div style="font-size:18px;font-weight:800;color:#0f172a;margin:4px 0 8px;">Quick Reference — Today’s Setups</div>'
        + _table("".join(rows), ["#", "Ticker", "Signal", "Setup", "Actionability", "Current", "Entry Zone", "Target 2", "Invalidation", "Current R/R", "Entry R/R", "Caution"])
        if rows
        else ""
    )
    cards = []
    for index, item in enumerate(section.items[:5], start=1):
        bullets = item.get("thesis_bullets", []) if isinstance(item.get("thesis_bullets"), list) else []
        cautions = item.get("caution_bullets", []) if isinstance(item.get("caution_bullets"), list) else []
        is_review = str(item.get("signal") or "").upper() == "SELL_REVIEW" or item.get("plan_status_detail") == "Risk Review Only"
        plan_rows = _review_plan_rows(item) if is_review else _positive_plan_rows(item)
        geometry_note = (
            f'<div style="font-size:13px;color:#92400e;margin-top:8px;"><strong>Plan note:</strong> {escape(str(item.get("plan_geometry_note")))}</div>'
            if item.get("plan_geometry_note")
            else ""
        )
        cards.append(
            '<div style="border:1px solid #e5e7eb;border-radius:12px;padding:14px;margin:12px 0;background:#fbfdff;">'
            f'<div style="font-size:13px;font-weight:800;color:#2563eb;text-transform:uppercase;letter-spacing:.05em;">Research Setup {index:02d} — {escape(str(item.get("setup_type") or "Research Setup"))}</div>'
            f'<div style="font-size:22px;font-weight:800;color:#111827;margin-top:5px;">{escape(str(item.get("ticker") or ""))} <span style="font-size:14px;color:#64748b;font-weight:700;">{escape(str(item.get("company_name") or ""))}</span></div>'
            f'<div style="font-size:13px;color:#64748b;margin-top:4px;">Signal: {escape(humanize_signal(item.get("signal")))} &bull; Plan Status: {escape(str(item.get("plan_actionability_label") or item.get("plan_status_detail") or "Plan Unavailable"))} &bull; Current Price: {escape(_money(item.get("current_price")))}</div>'
            f'{_mini_plan_table(plan_rows)}'
            f'{geometry_note}'
            '<div style="font-size:15px;font-weight:800;color:#0f172a;margin-top:12px;">Setup Snapshot</div>'
            f'<div style="margin-top:8px;">{html_bullets(_setup_snapshot_bullets(item), limit=6)}</div>'
            f'{_optional_bullet_block("Trend Support", item.get("trend_support_bullets"), 3)}'
            f'{_optional_bullet_block("Entry Support", item.get("entry_support_bullets"), 3)}'
            f'{_optional_bullet_block("Confirmation", item.get("confirmation_bullets"), 4)}'
            f'{_optional_bullet_block("Reward/Risk", item.get("reward_risk_bullets"), 4)}'
            '<div style="font-size:15px;font-weight:800;color:#0f172a;margin-top:12px;">The Thesis</div>'
            f'<div style="margin-top:8px;">{html_bullets(bullets[:3], limit=3)}</div>'
            '<div style="font-size:15px;font-weight:800;color:#0f172a;margin-top:12px;">Caution</div>'
            f'<div style="margin-top:8px;">{html_bullets(cautions[:3] or ["Confirm latest price before using levels."], limit=3)}</div>'
            f'{_cta_link("Review Setup", _interactive_anchor(config, "research"), secondary=True)}'
            "</div>"
        )
    note = '<div style="font-size:13px;color:#64748b;margin-top:10px;">Plan levels are generated from saved AlphaHunter data. Validate current price before use.</div>'
    return table + "".join(cards) + note


def _research_plan_section_title(section: DigestSection | None) -> str:
    if not section or not section.items:
        return "Watchlist Plans"
    buy_count = sum(1 for item in section.items if str(item.get("signal") or "").upper() in {"BUY", "STRONG_BUY"})
    return "High-Priority Research Plans" if buy_count else "Watchlist Plans — No Buy Signals Today"


def _positive_plan_rows(item: dict[str, Any]) -> list[tuple[str, str]]:
    rows = [
        ("Current Price", _money(item.get("current_price"))),
        ("Plan Status", str(item.get("plan_actionability_label") or item.get("plan_status_detail") or "Plan Unavailable")),
        ("Ideal Entry Zone", _price_zone(item)),
    ]
    if item.get("trigger_price") is not None:
        rows.append(("Trigger Price", _money(item.get("trigger_price"))))
    rows.extend(
        [
            ("Target 1", _money(item.get("target_1"))),
            ("Target 2", _money(item.get("target_2"))),
            ("Stretch Target", _money(item.get("stretch_target"))),
            ("Invalidation Level", _money(item.get("invalidation_level"))),
            ("Entry Zone R/R", str(item.get("entry_zone_rr_label") or "Unknown")),
            ("Current Price R/R", str(item.get("current_price_rr_label") or "Unknown")),
            ("ATR Check", str(item.get("atr_check_label") or "Unknown")),
            ("Volume", str(item.get("volume_confirmation_label") or "Unknown")),
            ("Relative Strength", str(item.get("relative_strength_label") or "Unknown")),
            ("Time Horizon", str(item.get("time_horizon") or "Needs manual timing review")),
        ]
    )
    return rows


def _review_plan_rows(item: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        ("Current Price", _money(item.get("current_price"))),
        ("Plan Status", str(item.get("plan_actionability_label") or item.get("plan_status_detail") or "Risk Review Only")),
        ("Recovery Trigger", _money(item.get("recovery_trigger"))),
        ("Deterioration Trigger", _money(item.get("deterioration_trigger"))),
        ("Downside Watch Level", _money(item.get("downside_watch_level"))),
        ("Review Horizon", str(item.get("time_horizon") or "Needs manual timing review")),
        ("Main Risk", _first(item.get("main_risk_bullets")) or "Manual review required."),
    ]


def _mini_plan_table(rows: list[tuple[str, str]]) -> str:
    rendered = "".join(
        '<div style="display:flex;justify-content:space-between;gap:12px;padding:8px 10px;border-top:1px solid #334155;">'
        f'<span style="color:#cbd5e1;font-size:12px;">{escape(label)}</span>'
        f'<strong style="color:#ffffff;font-size:13px;text-align:right;">{escape(value)}</strong>'
        "</div>"
        for label, value in rows
    )
    return (
        '<div role="table" style="background:#0f172a;border-radius:10px;overflow:hidden;margin-top:12px;">'
        f"{rendered}</div>"
    )


def _setup_snapshot_bullets(item: dict[str, Any]) -> list[str]:
    return [
        f"Setup type: {item.get('setup_type') or 'n/a'}.",
        f"Plan status: {item.get('plan_actionability_label') or item.get('plan_status_detail') or 'n/a'}.",
        f"ATR check: {item.get('atr_check_label') or 'Unknown'}.",
        f"Volume confirmation: {item.get('volume_confirmation_label') or 'Unknown'}.",
        f"Relative strength: {item.get('relative_strength_label') or 'Unknown'}.",
        f"Reward/Risk: current price {item.get('current_price_rr_label') or 'Unknown'}, entry zone {item.get('entry_zone_rr_label') or 'Unknown'}.",
    ]


def _optional_bullet_block(title: str, bullets: Any, limit: int) -> str:
    if not isinstance(bullets, list) or not bullets:
        return ""
    return (
        f'<div style="font-size:15px;font-weight:800;color:#0f172a;margin-top:12px;">{escape(title)}</div>'
        f'<div style="margin-top:8px;">{html_bullets(bullets[:limit], limit=limit)}</div>'
    )
def _first(values: Any) -> str:
    if isinstance(values, list) and values:
        return str(values[0])
    return ""


def _render_core_watchlist(section: DigestSection | None, config: dict[str, Any]) -> str:
    if not section or not section.items:
        return _empty("Core 50 watchlist is unavailable. Run core-watchlist-only from local cache data.")
    summary = section.summary
    stats = '<div style="font-size:0;margin:0 -5px 10px;">' + "".join(
        _small_stat(label, value)
        for label, value in [
            ("Mode", "Enabled"),
            ("Selected", summary.get("selected_count", 0)),
            ("Sectors", summary.get("sector_coverage_count", 0)),
            ("Provider calls", summary.get("provider_calls_made", 0)),
        ]
    ) + "</div>"
    rows = []
    for item in section.items[:10]:
        rows.append(
            "<tr>"
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("sector") or "Unknown"))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_display(item.get("core_watchlist_score")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_display(item.get("liquidity_score")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("turnover_status") or "selected").replace("_", " ").title())}</td>'
            "</tr>"
        )
    top_liq = ", ".join(escape(str(item.get("ticker"))) for item in section.summary.get("top_liquidity_rows", []) if isinstance(item, dict) and item.get("ticker"))
    additions = summary.get("additions", []) if isinstance(summary.get("additions"), list) else []
    removals = summary.get("review_for_removal", []) if isinstance(summary.get("review_for_removal"), list) else []
    bullets = html_bullets(
        [
            f"Highest liquidity: {top_liq or 'n/a'}.",
            f"New additions: {len(additions)}.",
            f"Review for removal: {len(removals)}.",
        ],
        limit=3,
    )
    report_path = summary.get("report_path")
    link = _cta_link("Open Core 50 report", _relative_path(str(report_path)), secondary=True) if report_path else ""
    return stats + bullets + _table("".join(rows), ["Ticker", "Sector", "Core Score", "Liquidity", "Turnover"]) + link


def _render_technical_readout(section: DigestSection | None, config: dict[str, Any]) -> str:
    if not section or not section.summary.get("enabled"):
        return _empty("Technical indicators are unavailable. Run technical-only mode after installing ta==0.11.0.")
    summary = section.summary
    counts = [
        ("Strong clean", summary.get("strong_clean_confirmation_count", 0)),
        ("Positive with risk", summary.get("positive_with_risk_count", 0)),
        ("Overextended risk", summary.get("overextended_risk_count", 0)),
        ("Signal conflicts", summary.get("technical_directional_conflict_count", 0)),
    ]
    metrics = '<div style="font-size:0;margin:0 -5px 10px;">' + "".join(_small_stat(label, value) for label, value in counts) + "</div>"
    clean = summary.get("top_clean_confirmations", []) if isinstance(summary.get("top_clean_confirmations"), list) else []
    risks = summary.get("top_technical_risks", []) if isinstance(summary.get("top_technical_risks"), list) else []
    lines = []
    if clean:
        lines.append("<strong>Clean confirmation:</strong> " + ", ".join(escape(str(item.get("ticker"))) for item in clean[:3] if item.get("ticker")))
    if risks:
        risk_text = ", ".join(
            f"{escape(str(item.get('ticker') or ''))} - {escape(str(item.get('technical_confirmation_label') or 'Technical risk'))}"
            for item in risks[:3]
        )
        lines.append("<strong>Risk watch:</strong> " + risk_text)
    if not lines:
        lines.append("Technical confirmation is available in the full report.")
    return metrics + "<p style=\"margin:0;color:#374151;line-height:1.5;\">" + "<br>".join(lines) + "</p>" + _cta_link("Open technical tab", _interactive_anchor(config, "technical"), secondary=True)


def _render_risk_desk(bundle: DigestDataBundle, by_id: dict[str, DigestSection], config: dict[str, Any]) -> str:
    summary = by_id.get("executive_summary").summary if by_id.get("executive_summary") else {}
    provider = by_id.get("provider_quality").summary if by_id.get("provider_quality") else {}
    high_risk = by_id.get("high_risk").items if by_id.get("high_risk") else []
    review = by_id.get("review_queue").items if by_id.get("review_queue") else []
    top_risks = (high_risk or review)[:3]
    bullets = [
        f"Data blocked: {_display(summary.get('data_blocked_count', 0))}.",
        f"Signal-blocking stale data: {_display(provider.get('signal_blocking_stale_candidate_count', summary.get('signal_blocking_stale_candidate_count', 0)))}.",
        f"Partial data warnings: {_display(provider.get('partial_data_warning_count', 0))}.",
        f"Needs-review names: {_display(summary.get('data_quality_warning_count', 0))}.",
    ]
    risk_rows = []
    for item in top_risks:
        risks = item.get("risk_flags") or ([item.get("main_risk")] if item.get("main_risk") else [])
        risk_text = humanize_flag(risks[0]) if risks else humanize_flag(item.get("key_risk") or "risk review")
        risk_rows.append(
            f'<div style="font-size:14px;color:#111827;margin:7px 0;"><strong>{escape(str(item.get("ticker") or ""))}</strong> '
            f'<span style="color:#64748b;">{escape(risk_text)}</span></div>'
        )
    top = "<p style=\"font-weight:700;margin:12px 0 4px;color:#0f172a;\">Top risk review</p>" + "".join(risk_rows) if risk_rows else ""
    return html_bullets(bullets, limit=4) + top + _cta_link("Open Risk & Data tab", _interactive_anchor(config, "risk"), secondary=True)


def _render_broker_readiness(section: DigestSection | None) -> str:
    if not section:
        return ""
    summary = section.summary or {}
    if not summary.get("enabled") and str(summary.get("mode") or "disabled") in {"disabled", "missing"}:
        return ""
    mode = str(summary.get("mode") or "disabled")
    if summary.get("live_place_enabled"):
        status_line = "Live trading enabled with strict limits. Manual confirmation and audit logging remain required."
    elif summary.get("production_preview_enabled"):
        status_line = "Production preview-only is enabled. Live placement remains blocked unless explicitly enabled."
    elif summary.get("read_only_connected"):
        status_line = "E*TRADE read-only connected. Cash, holdings, and order state can be synced without preview or placement."
    else:
        status_line = "Broker integration is enabled but not connected for read-only sync."
    bullets = [
        status_line,
        f"Environment: {summary.get('environment') or 'sandbox'}.",
        f"Mode: {mode}.",
        f"Kill switch: {'enabled' if summary.get('kill_switch_enabled', True) else 'disabled'}.",
        f"New orders today: {summary.get('new_orders_today', 0)} / {summary.get('max_new_positions_per_day', 1)}.",
        "Same-day exits are blocked unless emergency policy and manual confirmation pass.",
    ]
    warnings = [str(item) for item in summary.get("warnings", []) if item]
    errors = [_human_broker_message(item) for item in summary.get("errors", []) if item]
    warnings = [_human_broker_message(item) for item in warnings]
    if errors:
        bullets.append("Broker errors: " + "; ".join(errors[:2]))
    elif warnings:
        bullets.append("Broker warnings: " + "; ".join(warnings[:2]))
    return html_bullets(bullets, limit=7)


def _human_broker_message(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    lower = text.lower()
    if "oauth_problem" in lower or "token_expired" in lower:
        return "Broker OAuth token expired; run the OAuth renewal assistant before broker sync."
    if "request token" in lower:
        return "Broker OAuth is at request-token stage; complete verifier exchange before broker sync."
    if not text:
        return "Broker readiness needs attention."
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\b[a-z]+(?:_[a-z0-9]+){1,}\b", lambda m: m.group(0).replace("_", " ").capitalize(), text)
    return _short_copy(text, limit=140)


def _render_events_ahead(bundle: DigestDataBundle, by_id: dict[str, DigestSection], config: dict[str, Any]) -> str:
    upcoming = _events_ahead_candidates(bundle, by_id)
    if upcoming:
        lines = [
            f"{escape(str(item.get('ticker') or ''))} - {escape(str(item.get('event') or 'Upcoming candidate event'))}."
            for item in upcoming[:5]
        ]
        body = html_bullets(lines, limit=5)
    else:
        body = (
            '<p style="margin:0 0 8px;color:#374151;">No major candidate events found in saved data.</p>'
            + html_bullets([
                "Earnings data is unavailable or not refreshed.",
                "Review the full report before relying on event timing.",
            ])
        )
    return body + _cta_link("Open catalysts tab", _interactive_anchor(config, "news"), secondary=True)


def _render_performance_check(by_id: dict[str, DigestSection], config: dict[str, Any]) -> str:
    backtest = by_id.get("backtest_snapshot").summary if by_id.get("backtest_snapshot") else {}
    technical_perf = by_id.get("technical_performance").summary if by_id.get("technical_performance") else {}
    completed = _number(backtest.get("completed_candidate_windows")) or 0
    pending = _number(backtest.get("pending_candidate_windows")) or 0
    if completed == 0 and pending:
        lines = [
            "Backtest is warming up.",
            "No completed forward windows yet.",
            f"{pending:.0f} windows are pending.",
            "Technical performance tracking is collecting events.",
        ]
    else:
        lines = [
            f"Completed windows: {_display(backtest.get('completed_candidate_windows'))}.",
            f"Pending windows: {_display(backtest.get('pending_candidate_windows'))}.",
            f"Technical events tracked: {_display(technical_perf.get('events_total', 0))}.",
        ]
    return html_bullets(lines, limit=4) + _cta_link("Open performance tab", _interactive_anchor(config, "performance"), secondary=True)


def _render_research_console(config: dict[str, Any]) -> str:
    output = config.get("output", {})
    inputs = config.get("input_files", {})
    interactive = _relative_path(str(output.get("latest_interactive_report") or "projects/alphahunter/output/automation/digests/latest_interactive_report.html"))
    main = _relative_path(str(inputs.get("latest_report_md") or "projects/alphahunter/output/nightly/latest_report.md"))
    technical = _relative_path(str(inputs.get("technical_report_md") or "projects/alphahunter/output/nightly/technical_indicators/latest_technical_report.md"))
    signal = _relative_path(str(inputs.get("directional_signal_report_md") or "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md"))
    return (
        _cta_link("Open Interactive Report", interactive)
        + '<div style="font-size:13px;line-height:1.7;color:#374151;margin-top:12px;">'
        f'<strong>Main Report:</strong> <span style="color:#2563eb;">{escape(main)}</span><br>'
        f'<strong>Technical Report:</strong> <span style="color:#2563eb;">{escape(technical)}</span><br>'
        f'<strong>Signal Report:</strong> <span style="color:#2563eb;">{escape(signal)}</span>'
        "</div>"
    )


def _render_feedback_block() -> str:
    options = ["Useful", "Too noisy", "Missed something", "Bad signal"]
    chips = "".join(
        f'<span style="display:inline-block;border:1px solid #cbd5e1;border-radius:999px;padding:6px 10px;margin:4px 4px 4px 0;color:#334155;font-size:13px;">{escape(option)}</span>'
        for option in options
    )
    return (
        f'<div style="margin-bottom:10px;">{chips}</div>'
        '<p style="margin:0;color:#64748b;font-size:13px;line-height:1.5;">'
        "Feedback note: add comments to "
        '<span style="color:#2563eb;">projects/alphahunter/output/feedback/latest_feedback_notes.md</span>'
        "</p>"
    )


def _newsletter_card(title: str, content: str, *, section_name: str) -> str:
    if not content:
        return ""
    return f"""
      <div data-email-section="{escape(section_name)}" style="background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;padding:22px 24px;margin:16px 0;">
        <div style="font-size:24px;font-weight:800;color:#0f172a;margin-bottom:12px;line-height:1.2;">{escape(title)}</div>
        {content}
      </div>
"""


def _metric_card(label: str, value: Any) -> str:
    return (
        '<div style="display:inline-block;vertical-align:top;width:33.333%;min-width:180px;box-sizing:border-box;padding:5px;">'
        '<div style="background:#f8fafc;border:1px solid #e5e7eb;border-radius:12px;padding:14px 12px;">'
        f'<div style="font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:.04em;">{escape(label)}</div>'
        f'<div style="font-size:22px;font-weight:800;color:#111827;margin-top:4px;">{escape(_display(value))}</div>'
        "</div></div>"
    )


def _small_stat(label: str, value: Any) -> str:
    return (
        '<div style="display:inline-block;vertical-align:top;width:50%;min-width:180px;box-sizing:border-box;padding:5px;">'
        '<div style="background:#f8fafc;border:1px solid #e5e7eb;border-radius:10px;padding:11px 12px;">'
        f'<span style="font-size:12px;color:#64748b;">{escape(label)}</span>'
        f'<strong style="display:block;font-size:20px;color:#111827;margin-top:3px;">{escape(_display(value))}</strong>'
        "</div></div>"
    )


def _mini_candidate_card(ticker: str, lines: list[str], cta: str, anchor: str) -> str:
    body = "".join(
        f'<div style="font-size:14px;color:#374151;line-height:1.45;margin-top:4px;">{line}</div>'
        for line in lines[:3]
    )
    return (
        '<div data-candidate-card="true" style="border:1px solid #e5e7eb;border-radius:12px;padding:14px 14px;margin:10px 0;background:#fbfdff;">'
        f'<div style="font-size:20px;font-weight:800;color:#111827;">{escape(ticker)}</div>'
        f"{body}"
        f'{_cta_link(cta, "#" + anchor, secondary=True)}'
        "</div>"
    )


def _cta_link(label: str, href: str, *, secondary: bool = False) -> str:
    if secondary:
        style = "display:inline-block;margin-top:10px;color:#2563eb;font-size:13px;font-weight:700;text-decoration:none;"
    else:
        style = "display:inline-block;background:#2563eb;color:#ffffff;border-radius:999px;padding:11px 18px;font-weight:800;text-decoration:none;margin-top:2px;"
    return f'<a data-cta="true" href="{escape(href)}" style="{style}">{escape(label)}</a>'


def _top_theme_name(section: DigestSection | None) -> str:
    if not section or not section.items:
        return ""
    first = section.items[0]
    return str(first.get("sector_group") or "")


def _confidence_text_inline(item: dict[str, Any]) -> str:
    explanation = item.get("confidence_explanation")
    if isinstance(explanation, dict):
        return confidence_to_short_text(explanation, item.get("confidence"))
    if item.get("confidence_band") or item.get("confidence_percent"):
        return f"{_display(item.get('confidence_band'))} {_display(item.get('confidence_percent'))}%"
    return "n/a"


def _signal_context_sentence(signal: str, context: str) -> str:
    if signal in {"BUY", "STRONG_BUY"}:
        return "Positive signal confirmed."
    if signal in {"SELL_REVIEW", "SELL"}:
        return "Deterioration review."
    if signal == "WATCH":
        return "Worth monitoring."
    return f"{context}."


def _interactive_anchor(config: dict[str, Any], tab_id: str) -> str:
    output = config.get("output", {})
    path = _relative_path(str(output.get("latest_interactive_report") or "projects/alphahunter/output/automation/digests/latest_interactive_report.html"))
    return f"{path}#tab-{tab_id}"


def _events_ahead_candidates(bundle: DigestDataBundle, by_id: dict[str, DigestSection]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for source in [by_id.get("review_queue").items if by_id.get("review_queue") else [], [candidate.to_dict() for candidate in bundle.candidates]]:
        for item in source:
            text = " ".join(str(value) for value in item.get("bucket_names", [])) + " " + str(item.get("main_reason") or item.get("reason") or "")
            if "upcoming_earnings" in text or "earnings" in text.lower():
                items.append({"ticker": item.get("ticker"), "event": "Upcoming earnings watch"})
    return items


def _render_section(section: DigestSection) -> str:
    if section.kind == "status":
        return ""
    if section.kind == "executive_summary":
        content = _render_executive_summary(section)
    elif section.kind == "alerts":
        content = _render_alerts(section)
    elif section.kind == "review_queue":
        content = _render_review_queue(section)
    elif section.kind == "news_catalysts":
        content = _render_news_catalysts(section)
    elif section.kind == "sector_watchlists":
        content = _render_sector_watchlists(section)
    elif section.kind == "directional_signals":
        content = _render_directional_signals(section)
    elif section.kind == "data_quality_blocked":
        content = _render_blocked_signals(section)
    elif section.kind == "directional_signal_note":
        content = _render_directional_signal_note(section)
    elif section.kind == "candidates":
        content = _render_candidates(section)
    elif section.kind == "backtest":
        content = _render_backtest(section)
    elif section.kind == "provider_quality":
        content = _render_provider(section)
    elif section.kind == "freshness_provider_quality":
        content = _render_freshness_provider(section)
    elif section.kind == "technical_confirmation":
        content = _render_technical_confirmation(section)
    elif section.kind == "links":
        content = _render_links(section)
    else:
        content = _render_generic(section)
    return _card(section.title, content)


def _render_executive_summary(section: DigestSection) -> str:
    summary = section.summary or {}
    data_mode = data_mode_to_human(summary.get("fmp_usage_mode"))
    bullets = [
        "Analysis completed successfully.",
        f"{escape(_display(summary.get('candidates_scored')))} candidates were scored across {escape(_display(summary.get('universe_scanned')))} universe symbols.",
        (
            "Directional signals: "
            f"{escape(_display(summary.get('strong_buy_count')))} {escape(humanize_signal('STRONG_BUY'))}, "
            f"{escape(_display(summary.get('buy_count')))} {escape(humanize_signal('BUY'))}, "
            f"{escape(_display(summary.get('sell_review_count')))} {escape(humanize_signal('SELL_REVIEW'))}, "
            f"{escape(_display(summary.get('data_blocked_count')))} {escape(humanize_signal('DATA_BLOCKED'))}."
        ),
        (
            f"Alerts: <strong>{escape(_display(summary.get('total_alert_count')))}</strong> total; "
            f"{escape(_display(summary.get('critical_or_important_alert_count')))} critical / important; "
            f"{escape(_display(summary.get('watch_info_alert_count')))} watch/info."
        ),
        f"Provider status: {escape(_display(summary.get('provider_display_status') or _provider_status_label(summary.get('provider_status'))))}; report used {escape(data_mode.lower())}.",
    ]
    critical_stale = _number(summary.get("critical_stale_candidate_count")) or 0
    optional_unknown = _number(summary.get("optional_unknown_candidate_count")) or 0
    if critical_stale or optional_unknown:
        blocking = _number(summary.get("signal_blocking_stale_candidate_count")) or critical_stale
        bullets.append(
            f"Critical data: {'Fresh' if critical_stale == 0 else 'Stale'}; "
            f"optional catalyst data unavailable for {optional_unknown:.0f} candidate(s); "
            f"signal-blocking stale data: {blocking:.0f} candidate(s)."
        )
    if _number(summary.get("backtest_completed_windows")) == 0 and (_number(summary.get("backtest_pending_windows")) or 0) > 0:
        bullets.append(
            f"Backtest is warming up. No completed forward windows yet. {escape(_display(summary.get('backtest_pending_windows')))} candidate windows are pending."
        )
    else:
        bullets.append(f"Backtest status: {escape(_display(summary.get('backtest_status')))}.")
    return '<ul style="margin:0;padding-left:18px;color:#374151;line-height:1.5;">' + "".join(f"<li>{item}</li>" for item in bullets) + "</ul>"


def _render_alerts(section: DigestSection) -> str:
    summary = section.summary or {}
    breakdown = (
        f'<p style="margin:0 0 8px;color:#374151;">Alerts: <strong>{escape(_display(summary.get("total")))}</strong> total. '
        f'{escape(_display(summary.get("critical", 0)))} critical / {escape(_display(summary.get("important", 0)))} important. '
        f'{escape(_display(summary.get("watch_info", 0)))} watch/info'
        f'{escape(" including suppressed alerts" if summary.get("suppressed") else "")}.</p>'
    )
    if not section.items:
        return breakdown + _empty(section.empty_message)
    rows = []
    for item in section.items:
        rows.append(
            "<tr>"
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;">{_badge(str(item.get("severity", "info")))}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;">'
            f'<div style="font-weight:700;">{escape(str(item.get("title") or item.get("alert_type") or "Alert"))}</div>'
            f'<div style="font-size:12px;color:#4b5563;margin-top:2px;">{escape(str(item.get("reason") or item.get("summary") or ""))}</div>'
            f"</td>"
            "</tr>"
        )
    return breakdown + _table("".join(rows), ["Severity", "Ticker", "Reason"])


def _render_review_queue(section: DigestSection) -> str:
    if not section.items:
        message = section.summary.get("news_status_message") or section.empty_message
        return _empty(message)
    cards = []
    for item in section.items:
        positives = ", ".join(str(value) for value in item.get("positive_drivers", [])[:4]) or "review queue context"
        risk_values = item.get("risk_flags") or ([item.get("key_risk")] if item.get("key_risk") else [])
        risks = ", ".join(str(value) for value in risk_values[:4]) or "none flagged"
        subtitle = f"{escape(str(item.get('company_name') or ''))}" if item.get("company_name") else ""
        confidence_line = _confidence_line(item)
        cards.append(
            f'<div style="border-top:1px solid #edf0f4;padding:10px 0;">'
            f'<div style="font-weight:700;color:#111827;">{escape(str(item.get("ticker") or ""))} <span style="font-weight:400;color:#6b7280;">{subtitle}</span></div>'
            f'<div style="font-size:12px;color:#374151;margin-top:3px;">Signal: <strong>{escape(_display(item.get("directional_signal")))}</strong> · '
            f'Score: <strong>{escape(_display(item.get("score")))}</strong> · Confidence: <strong>{escape(_display(item.get("confidence_band")))}</strong></div>'
            f'<div style="font-size:13px;color:#374151;margin-top:4px;">Why now: {escape(str(item.get("why_review_now") or item.get("reason") or "review queue priority"))}</div>'
            f'<div style="font-size:12px;color:#166534;margin-top:3px;">Positive drivers: {escape(positives)}</div>'
            f'<div style="font-size:12px;color:#92400e;margin-top:3px;">Risks: {escape(risks)}</div>'
            f'{confidence_line}'
            f'<div style="font-size:12px;color:#6b7280;margin-top:3px;">{escape(str(item.get("data_quality_note") or ""))}</div>'
            f'</div>'
        )
    return "".join(cards)


def _render_email_review_queue(section: DigestSection) -> str:
    if not section.items:
        return _empty(section.empty_message)
    rows = []
    for item in section.items[:5]:
        risk_values = item.get("risk_flags") or ([item.get("key_risk")] if item.get("key_risk") else [])
        risk_summary, _risk_bullets = risk_reason_to_bullets(risk_values, item.get("why_review_now") or item.get("reason"), max_items=1)
        why = _short_copy(str(item.get("why_review_now") or item.get("reason") or "review queue priority"))
        rows.append(
            "<tr>"
            f'<td style="padding:8px 6px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:8px 6px;border-top:1px solid #edf0f4;">{_signal_badge(str(item.get("directional_signal") or "n/a"))}</td>'
            f'<td style="padding:8px 6px;border-top:1px solid #edf0f4;">{escape(_display(item.get("score")))}</td>'
            f'<td style="padding:8px 6px;border-top:1px solid #edf0f4;">{escape(why)}</td>'
            f'<td style="padding:8px 6px;border-top:1px solid #edf0f4;color:#92400e;">{escape(risk_summary)}</td>'
            "</tr>"
        )
    return _table("".join(rows), ["Ticker", "Signal", "Score", "Why Now", "Main Risk"])


def _render_news_catalysts(section: DigestSection) -> str:
    if not section.items:
        return _empty(section.empty_message)
    summary = section.summary or {}
    intro = (
        f'<p style="margin:0 0 8px;color:#374151;">Catalysts: <strong>{escape(_display(summary.get("catalyst_count")))}</strong>. '
        f'Potential risk catalysts: <strong>{escape(_display(summary.get("risk_catalyst_count")))}</strong>. '
        f'Manual review: <strong>{escape(_display(summary.get("manual_review_count")))}</strong>.</p>'
    )
    rows = []
    for item in section.items:
        badge = "Risk" if (item.get("risk_score_impact") or 0) < 0 else str(item.get("sentiment_label") or "unknown")
        link = f'<div style="font-size:11px;color:#2563eb;margin-top:2px;">{escape(str(item.get("url") or ""))}</div>' if item.get("url") else ""
        rows.append(
            "<tr>"
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;">{_badge(badge)}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;">{escape(str(item.get("category") or ""))}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;"><div style="font-weight:700;">{escape(_safe_source_text(item.get("title")))}</div>'
            f'<div style="font-size:12px;color:#6b7280;">{escape(str(item.get("publisher") or ""))} · {escape(_age(item.get("age_days")))}</div>{link}</td>'
            "</tr>"
        )
    return intro + _table("".join(rows), ["Type", "Ticker", "Category", "Headline"])


def _render_sector_watchlists(section: DigestSection) -> str:
    if not section.items:
        return _empty(section.empty_message)
    blocks = []
    for sector in section.items:
        rows = []
        for item in sector.get("items", []):
            context = str(item.get("context_summary") or "current candidate")
            rows.append(
                "<tr>"
                f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
                f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{_signal_badge(str(item.get("directional_signal") or "WATCH"))}</td>'
                f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_display(item.get("score")))}</td>'
                f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;color:#374151;">{escape(context)}</td>'
                "</tr>"
            )
        count_bits = [
            f'{escape(_display(sector.get("candidate_count")))} candidates',
            f'{escape(_display(sector.get("buy_count", 0)))} {escape(humanize_signal("BUY"))}',
            f'{escape(_display(sector.get("watch_count", 0)))} {escape(humanize_signal("WATCH"))}',
            f'{escape(_display(sector.get("needs_review_count", 0)))} {escape(humanize_signal("NEEDS_REVIEW"))}',
            f'{escape(_display(sector.get("sell_review_count", 0)))} {escape(humanize_signal("SELL_REVIEW"))}',
            escape(str(sector.get("news_status") or "news unknown")),
        ]
        blocks.append(
            f'<div style="border-top:1px solid #edf0f4;padding:10px 0;">'
            f'<div style="font-weight:700;color:#111827;">{escape(str(sector.get("sector_group") or "Other / Unknown"))}</div>'
            f'<div style="font-size:12px;color:#6b7280;margin:2px 0 6px;">'
            f'{" · ".join(count_bits)}</div>'
            f'{_table("".join(rows), ["Ticker", "Signal", "Score", "Context"]) if rows else _empty("No candidates in this sector group.")}'
            f'</div>'
        )
    return "".join(blocks)


def _render_email_sector_highlights(section: DigestSection) -> str:
    if not section.items:
        return _empty(section.empty_message)
    blocks = []
    for sector in section.items[:5]:
        rows = []
        for item in sector.get("items", [])[:2]:
            rows.append(
                "<tr>"
                f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
                f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{_signal_badge(str(item.get("directional_signal") or "WATCH"))}</td>'
                f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_display(item.get("score")))}</td>'
                "</tr>"
            )
        summary = (
            f'{escape(_display(sector.get("candidate_count")))} candidates · '
            f'{escape(_display(sector.get("buy_count", 0)))} {escape(humanize_signal("BUY"))} · '
            f'{escape(_display(sector.get("watch_count", 0)))} {escape(humanize_signal("WATCH"))} · '
            f'{escape(_display(sector.get("sell_review_count", 0)))} {escape(humanize_signal("SELL_REVIEW"))} · '
            f'{escape(str(sector.get("news_status") or "news unknown"))}'
        )
        blocks.append(
            f'<div style="border-top:1px solid #edf0f4;padding:10px 0;">'
            f'<div style="font-weight:700;color:#111827;">{escape(str(sector.get("sector_group") or "Other / Unknown"))}</div>'
            f'<div style="font-size:12px;color:#6b7280;margin:2px 0 6px;">{summary}</div>'
            f'{_table("".join(rows), ["Ticker", "Signal", "Score"]) if rows else _empty("No top candidates in this sector.")}'
            f'</div>'
        )
    return "".join(blocks)


def _render_directional_signals(section: DigestSection) -> str:
    if not section.summary.get("enabled"):
        return _empty("Directional signals are disabled for this digest.")
    counts = section.summary.get("signal_counts", {}) or {}
    calibration = section.summary.get("calibration_v2", {}) if isinstance(section.summary.get("calibration_v2"), dict) else {}
    intro = (
        f'<p style="margin:0 0 8px;color:#374151;">Signals: '
        f'<strong>{escape(_display(counts.get("STRONG_BUY")))}</strong> {escape(humanize_signal("STRONG_BUY"))}. '
        f'<strong>{escape(_display(counts.get("BUY")))}</strong> {escape(humanize_signal("BUY"))}. '
        f'<strong>{escape(_display(counts.get("SELL_REVIEW")))}</strong> {escape(humanize_signal("SELL_REVIEW"))}. '
        f'<strong>{escape(_display(counts.get("DATA_BLOCKED")))}</strong> {escape(humanize_signal("DATA_BLOCKED"))}.</p>'
    )
    if calibration:
        warnings = ", ".join(calibration.get("distribution", {}).get("warning_flags", []) or [])
        intro += (
            f'<p style="margin:0 0 8px;color:#6b7280;">Calibration v2: '
            f'<strong>{escape(_display("enabled"))}</strong>. '
            f'Signals changed: <strong>{escape(_display(calibration.get("signal_changed_count")))}</strong>. '
            f'{escape("Warnings: " + warnings if warnings else "")}</p>'
        )
    groups = section.summary.get("compact_groups", {}) if isinstance(section.summary.get("compact_groups"), dict) else {}
    blocks = []
    group_titles = [
        ("STRONG_BUY", humanize_signal("STRONG_BUY")),
        ("BUY", humanize_signal("BUY")),
        ("SELL_REVIEW", humanize_signal("SELL_REVIEW")),
        ("SELL", humanize_signal("SELL")),
        ("WATCH", humanize_signal("WATCH")),
    ]
    for group_key, title in group_titles:
        rows = [item for item in groups.get(group_key, []) if isinstance(item, dict)]
        if not rows:
            continue
        bullets = []
        for item in rows:
            confidence = item.get("confidence_explanation") if isinstance(item.get("confidence_explanation"), dict) else {}
            confidence_text = ""
            if confidence:
                confidence_text = (
                    f' <span style="color:#6b7280;">Confidence {escape(_display(confidence.get("confidence_band")))} '
                    f'{escape(_display(confidence.get("confidence_percent")))}%</span>'
                )
            bullets.append(
                f'<li style="margin:4px 0;"><strong>{escape(str(item.get("ticker") or ""))}</strong> '
                f'— Score {escape(_display(item.get("score")))} — {escape(humanize_flag(item.get("context") or ""))}'
                f'{confidence_text}</li>'
            )
        blocks.append(
            f'<div style="margin-top:8px;"><div style="font-weight:700;color:#111827;">{escape(title)}</div>'
            f'<ul style="margin:4px 0 0;padding-left:18px;color:#374151;line-height:1.45;">{"".join(bullets)}</ul></div>'
        )
    if not blocks:
        return intro + _empty(section.empty_message)
    return intro + "".join(blocks)


def _render_email_data_provider(section: DigestSection) -> str:
    summary = section.summary
    if not summary:
        return _empty(section.empty_message)
    rows = [
        ("Provider", summary.get("provider_display_status") or provider_status_to_human(summary.get("status"))),
        ("Primary", str(summary.get("primary_provider") or "unknown").upper()),
        ("Data mode", data_mode_to_human(summary.get("fmp_mode"))),
        ("Critical data", freshness_status_to_human(summary.get("critical_data_status"))),
        ("Optional news/catalyst", freshness_status_to_human(summary.get("optional_data_status"))),
        ("Signal-blocking stale data", summary.get("signal_blocking_stale_candidate_count")),
        ("Partial data warnings", summary.get("partial_data_warning_count")),
    ]
    body = "".join(
        f'<tr><td style="padding:7px 8px;border-top:1px solid #edf0f4;color:#6b7280;">{escape(label)}</td>'
        f'<td style="padding:7px 8px;border-top:1px solid #edf0f4;font-weight:700;">{escape(_display(value))}</td></tr>'
        for label, value in rows
    )
    return _table(body, ["Field", "Status"])


def _render_technical_confirmation(section: DigestSection) -> str:
    summary = section.summary or {}
    if not summary or not summary.get("enabled"):
        return _empty(section.empty_message)
    intro = (
        f'<p style="margin:0 0 8px;color:#374151;">Mode: <strong>{escape(_display(summary.get("mode")))}</strong>. '
        f'Strong clean: <strong>{escape(_display(summary.get("strong_clean_confirmation_count")))}</strong>. '
        f'Positive with risk: <strong>{escape(_display(summary.get("positive_with_risk_count")))}</strong>. '
        f'Overextended risk: <strong>{escape(_display(summary.get("overextended_risk_count")))}</strong>. '
        f'Signal conflicts: <strong>{escape(_display(summary.get("technical_directional_conflict_count")))}</strong>. '
        f'Provider calls: <strong>{escape(_display(summary.get("provider_calls_made", 0)))}</strong>.</p>'
    )
    clean = summary.get("top_clean_confirmations", []) if isinstance(summary.get("top_clean_confirmations"), list) else []
    risks = summary.get("top_technical_risks", []) if isinstance(summary.get("top_technical_risks"), list) else []
    clean_line = ""
    if clean:
        clean_line = (
            '<p style="margin:0 0 8px;color:#374151;"><strong>Top clean confirmations:</strong> '
            + escape(", ".join(str(item.get("ticker")) for item in clean if item.get("ticker")))
            + "</p>"
        )
    risk_rows = []
    for item in risks[:3]:
        risk_bullets = technical_reason_to_bullets(item.get("technical_signal_summary"), max_items=2)
        risk_rows.append(
            "<tr>"
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(str(item.get("technical_confirmation_label") or ""))} {escape(str(item.get("technical_confirmation_subtype") or ""))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;">{escape(_display(item.get("technical_composite_score")))}</td>'
            f'<td style="padding:7px 6px;border-top:1px solid #edf0f4;color:#374151;">{html_bullets(risk_bullets, limit=2)}</td>'
            "</tr>"
        )
    risk_table = _table("".join(risk_rows), ["Ticker", "Label", "Score", "Risk Detail"]) if risk_rows else _empty("No top technical risks were available.")
    return intro + clean_line + risk_table + _cta_link("Open Technical Readout", _interactive_anchor({}, "technical"), secondary=True)


def _render_technical_performance(section: DigestSection) -> str:
    summary = section.summary or {}
    if not summary or not summary.get("enabled"):
        return _empty(section.empty_message)
    completed = _number(summary.get("completed_windows")) or 0
    pending = _number(summary.get("pending_windows")) or 0
    if completed == 0:
        intro = (
            f'<p style="margin:0 0 8px;color:#374151;">Technical performance tracking is warming up. '
            f'No completed forward windows yet. Pending windows: <strong>{pending:.0f}</strong>.</p>'
        )
    else:
        intro = (
            f'<p style="margin:0 0 8px;color:#374151;">Events tracked: <strong>{escape(_display(summary.get("events_total")))}</strong>. '
            f'Completed windows: <strong>{escape(_display(summary.get("completed_windows")))}</strong>. '
            f'Pending windows: <strong>{escape(_display(summary.get("pending_windows")))}</strong>.</p>'
            f'<p style="margin:0 0 8px;color:#6b7280;">Strongest cohort: {escape(_display(summary.get("strongest_completed_cohort")))}. '
            f'Largest drawdown cohort: {escape(_display(summary.get("largest_drawdown_cohort")))}.</p>'
        )
    warnings = summary.get("limited_sample_warnings") if isinstance(summary.get("limited_sample_warnings"), list) else []
    warning_line = f'<p style="margin:0 0 8px;color:#92400e;">Limited sample warnings: {escape(_display(len(warnings)))}</p>' if warnings else ""
    return intro + warning_line


def _render_interactive_report_link(config: dict[str, Any]) -> str:
    output = config.get("output", {})
    interactive_path = str(output.get("latest_interactive_report") or "projects/alphahunter/output/automation/digests/latest_interactive_report.html")
    main_report = str(config.get("input_files", {}).get("latest_report_md") or "projects/alphahunter/output/nightly/latest_report.md")
    return (
        f'<div style="font-size:13px;line-height:1.55;">'
        f'<div><strong>Open Full Report:</strong> <span style="color:#2563eb;">{escape(_relative_path(interactive_path))}</span></div>'
        f'<div><strong>Open Main Markdown Report:</strong> <span style="color:#2563eb;">{escape(_relative_path(main_report))}</span></div>'
        f'</div>'
    )


def _render_blocked_signals(section: DigestSection) -> str:
    count = section.summary.get("data_blocked_count", 0)
    if not count:
        return _empty(section.empty_message)
    reasons = section.summary.get("top_blocked_reasons", {}) or {}
    reason_text = "; ".join(f"{key} ({value})" for key, value in list(reasons.items())[:3]) or "critical scanner input missing"
    tickers = ", ".join(str(item.get("ticker")) for item in section.items[:12] if item.get("ticker"))
    diagnostics = section.summary.get("diagnostics_path")
    return (
        f'<p style="margin:0 0 8px;color:#374151;"><strong>{escape(_display(count))}</strong> records were data-blocked. '
        f'Top reasons: {escape(reason_text)}.</p>'
        f'<p style="margin:0 0 8px;color:#6b7280;">Affected tickers: {escape(tickers or "see diagnostics")}.</p>'
        f'<p style="margin:0;color:#6b7280;">Recommended fix: {escape(str(section.summary.get("recommended_fix") or ""))}</p>'
        f'<div style="font-size:12px;color:#2563eb;margin-top:6px;">{escape(str(diagnostics or ""))}</div>'
    )


def _render_directional_signal_note(section: DigestSection) -> str:
    return f'<div style="color:#6b7280;font-size:13px;">{escape(str(section.summary.get("message") or ""))}</div>'


def _render_candidates(section: DigestSection) -> str:
    if not section.items:
        return _empty(section.empty_message)
    rows = []
    for item in section.items:
        risk_summary, risk_bullets = risk_reason_to_bullets(item.get("risk_flags") or [item.get("main_risk")], item.get("main_reason"), max_items=2)
        confidence_line = _compact_confidence_line(item)
        rows.append(
            "<tr>"
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;font-weight:700;">{escape(str(item.get("ticker") or ""))}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;">{_score_pill(item.get("brain_v2_score") or item.get("score"))}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;">{escape(_percent(item.get("confidence")))}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;">{escape(_short_copy(str(item.get("main_reason") or "")))}{confidence_line}</td>'
            f'<td style="padding:9px 8px;border-top:1px solid #edf0f4;color:#92400e;"><strong>{escape(risk_summary)}</strong>{html_bullets(risk_bullets, muted=True, limit=2)}</td>'
            "</tr>"
        )
    return _table("".join(rows), ["Ticker", "Score", "Confidence", "Reason", "Risk"])


def _render_backtest(section: DigestSection) -> str:
    summary = section.summary
    if not summary or not summary.get("strategy_count"):
        return _empty(section.empty_message)
    warnings = ", ".join(summary.get("sample_size_warnings", []) or [])
    completed = _number(summary.get("completed_candidate_windows")) or 0
    pending = _number(summary.get("pending_candidate_windows")) or 0
    if completed == 0 and pending > 0:
        return (
            f'<p style="margin:0 0 8px;color:#374151;">Backtest is warming up. No completed forward windows yet. '
            f'<strong>{pending:.0f}</strong> candidate windows are pending.</p>'
            f'<p style="margin:0;color:#6b7280;">Backtest scenarios reviewed: {escape(_display(summary.get("strategy_count")))}. '
            f'{escape("Warnings: " + warnings if warnings else "")}</p>'
        )
    return (
        f'<p style="margin:0 0 8px;color:#374151;">Backtest scenarios reviewed: <strong>{escape(_display(summary.get("strategy_count")))}</strong>. '
        f'Completed windows: <strong>{escape(_display(summary.get("completed_candidate_windows")))}</strong>. '
        f'Pending windows: <strong>{escape(_display(summary.get("pending_candidate_windows")))}</strong>.</p>'
        f'<p style="margin:0;color:#6b7280;">Best 5-day rule: {escape(_display(summary.get("best_strategy_5d")))}. '
        f'Best 21-day rule: {escape(_display(summary.get("best_strategy_21d")))}. '
        f'{escape("Warnings: " + warnings if warnings else "")}</p>'
    )


def _render_provider(section: DigestSection) -> str:
    summary = section.summary
    if not summary:
        return _empty(section.empty_message)
    return (
        f'<p style="margin:0 0 6px;">Primary provider: <strong>{escape(_display(summary.get("primary_provider")))}</strong>. '
        f'FMP status: <strong>{escape(_display(summary.get("fmp_status")))}</strong>.</p>'
        f'<p style="margin:0;color:#6b7280;">Fallback count: {escape(_display(summary.get("fallback_count")))}. '
        f'Provider conflicts: {escape(_display(summary.get("provider_conflict_count")))}. '
        f'Missing fundamentals: {escape(_display(summary.get("missing_fundamentals_count")))}.</p>'
    )


def _render_freshness_provider(section: DigestSection) -> str:
    summary = section.summary
    if not summary:
        return _empty(section.empty_message)
    cells = [
        ("Provider", summary.get("provider_display_status") or provider_status_to_human(summary.get("status"))),
        ("Provider detail", provider_status_to_human(summary.get("raw_provider_status") or summary.get("status"))),
        ("Critical data", freshness_status_to_human(summary.get("critical_data_status"))),
        ("Price data", freshness_status_to_human(summary.get("price_data_status"))),
        ("Fundamentals", freshness_status_to_human(summary.get("fundamentals_status"))),
        ("Optional news/catalysts", freshness_status_to_human(summary.get("optional_data_status"))),
        ("Provider validation", freshness_status_to_human(summary.get("provider_validation_status"))),
        ("Data mode", data_mode_to_human(summary.get("fmp_mode"))),
        ("Signal-blocking stale data", summary.get("signal_blocking_stale_candidate_count")),
        ("Optional unknown candidates", summary.get("optional_unknown_candidate_count")),
    ]
    rows = "".join(
        f'<tr><td style="padding:7px 8px;border-top:1px solid #edf0f4;color:#6b7280;">{escape(label)}</td>'
        f'<td style="padding:7px 8px;border-top:1px solid #edf0f4;font-weight:700;">{escape(_display(value))}</td></tr>'
        for label, value in cells
    )
    provider_line = (
        f'<p style="margin:0 0 8px;color:#374151;">Primary provider: <strong>{escape(_display(summary.get("primary_provider")).upper())}</strong>. '
        f'Provider: <strong>{escape(_display(summary.get("provider_display_status") or provider_status_to_human(summary.get("status"))))}</strong>. '
        f'Data source: <strong>{escape(data_mode_to_human(summary.get("fmp_mode")))}</strong>. '
        f'Fallbacks: <strong>{escape(_display(summary.get("fallback_count")))}</strong>. '
        f'Conflicts: <strong>{escape(_display(summary.get("provider_conflict_count")))}</strong>.</p>'
    )
    return provider_line + _table(rows, ["Freshness Area", "Status"])


def _render_links(section: DigestSection) -> str:
    if not section.items:
        return _empty(section.empty_message)
    rows = []
    for item in section.items:
        path = str(item.get("path") or "")
        rows.append(
            f'<div style="font-size:12px;line-height:1.5;margin:5px 0;">'
            f'<strong>{escape(str(item.get("label") or ""))}</strong>: '
            f'<span style="color:#2563eb;">{escape(_relative_path(path))}</span>'
            f'<div style="font-size:10px;color:#9ca3af;">{escape(path)}</div>'
            f'</div>'
        )
    return "".join(rows)


def _render_generic(section: DigestSection) -> str:
    if not section.items:
        return _empty(section.empty_message)
    rows = []
    for item in section.items:
        if isinstance(item, dict):
            ticker = escape(str(item.get("ticker") or ""))
            reason = escape(str(item.get("reason") or item.get("summary") or ""))
            rows.append(f"<li><strong>{ticker}</strong> {reason}</li>")
    return f'<ul style="margin:0;padding-left:18px;">{"".join(rows)}</ul>' if rows else _empty(section.empty_message)


def _card(title: str, content: str) -> str:
    return f"""
      <div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:10px;padding:16px 16px;margin:14px 0;">
        <div style="font-size:17px;font-weight:700;color:#111827;margin-bottom:10px;">{escape(title)}</div>
        {content}
      </div>
"""


def _table(rows: str, headers: list[str]) -> str:
    head = "".join(f'<th align="left" style="padding:0 8px 8px;font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:.04em;">{escape(header)}</th>' for header in headers)
    return f'<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>'


def _badge(text: str) -> str:
    return f'<span style="{_badge_style(text)}">{escape(text.title())}</span>'


def _signal_badge(text: str) -> str:
    return f'<span style="{_badge_style(text)}">{escape(humanize_signal(text))}</span>'


def _badge_style(text: str) -> str:
    label = str(text).lower()
    if label in {"critical", "failed", "sell", "avoid", "data_blocked"}:
        bg, fg = "#fee2e2", "#991b1b"
    elif label in {"important", "warning", "sell_review", "needs_review"}:
        bg, fg = "#fef3c7", "#92400e"
    elif label in {"watch", "partial"}:
        bg, fg = "#dbeafe", "#1d4ed8"
    else:
        bg, fg = "#dcfce7", "#166534"
    return f"background:{bg};color:{fg};border-radius:999px;padding:4px 9px;font-size:12px;font-weight:700;display:inline-block;"


def _hero_badge_style(kind: str) -> str:
    if kind == "warning":
        bg, fg, border = "#fef3c7", "#92400e", "#fbbf24"
    elif kind == "ready":
        bg, fg, border = "#dcfce7", "#166534", "#86efac"
    else:
        bg, fg, border = "#e0f2fe", "#075985", "#7dd3fc"
    return (
        f"background:{bg};color:{fg};border:1px solid {border};border-radius:999px;"
        "padding:5px 10px;font-size:12px;font-weight:700;display:inline-block;margin:3px;"
    )


def _score_pill(value: Any) -> str:
    numeric = _number(value)
    if numeric is None:
        return '<span style="color:#6b7280;">n/a</span>'
    width = max(4, min(100, numeric))
    return (
        f'<div style="min-width:72px;"><div style="font-weight:700;">{numeric:.1f}</div>'
        f'<div style="height:5px;background:#e5e7eb;border-radius:999px;overflow:hidden;"><div style="height:5px;width:{width:.0f}%;background:#2563eb;"></div></div></div>'
    )


def _empty(message: str) -> str:
    return f'<div style="color:#6b7280;font-size:13px;">{escape(message)}</div>'


def _percent(value: Any) -> str:
    numeric = _number(value)
    if numeric is None:
        return "n/a"
    return f"{numeric:.0%}" if numeric <= 1 else f"{numeric:.1f}"


def _pct_value(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"{numeric:.1f}%"


def _display(value: Any) -> str:
    if value is None or value == "":
        return "n/a"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def _money(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"${numeric:.2f}"


def _rr(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"{numeric:.2f}R"


def _best_plan_text(item: dict[str, Any]) -> str:
    status = str(item.get("plan_status") or "")
    if "Pullback" in status:
        return "Best plan: wait for pullback."
    if "Breakout" in status:
        return "Best plan: wait for breakout confirmation."
    return "Best plan: validate current price before use."


def _price_zone(item: dict[str, Any]) -> str:
    low = _money(item.get("ideal_entry_low"))
    high = _money(item.get("ideal_entry_high"))
    if low == "n/a" or high == "n/a":
        return "n/a"
    return f"{low} - {high}"


def _confidence_line(item: dict[str, Any]) -> str:
    explanation = item.get("confidence_explanation")
    if isinstance(explanation, dict):
        parts = [
            f'Confidence: {confidence_to_short_text(explanation, item.get("confidence"))}',
        ]
        if item.get("data_quality_percent") is not None:
            parts.append(f'Data quality: {_display(item.get("data_quality_percent"))}%')
        if item.get("signal_reliability_percent") is not None:
            parts.append(f'Reliability: {_display(item.get("signal_reliability_percent"))}%')
        return f'<div style="font-size:12px;color:#6b7280;margin-top:3px;">{escape("; ".join(parts))}</div>'
    if isinstance(explanation, str) and explanation:
        return f'<div style="font-size:12px;color:#6b7280;margin-top:3px;">{escape(explanation)}</div>'
    return ""


def _compact_confidence_line(item: dict[str, Any]) -> str:
    explanation = item.get("confidence_explanation")
    if isinstance(explanation, dict):
        return f'<div style="font-size:12px;color:#6b7280;margin-top:3px;">Confidence: {escape(confidence_to_short_text(explanation, item.get("confidence")))}</div>'
    return _confidence_line(item)


def _provider_status_label(status: Any) -> str:
    return provider_status_to_human(status)


def _human_timestamp(value: Any, config: dict[str, Any]) -> str:
    return format_generated_timestamp(value, str(config.get("timezone") or "America/New_York"))


def _age(value: Any) -> str:
    numeric = _number(value)
    if numeric is None:
        return "age n/a"
    return f"{numeric:.1f}d old"


def _safe_source_text(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"\bstrong\s+buy\b", "positive rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bstrong\s+sell\b", "negative rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bbuy\b", "positive rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bsell\b", "negative rating action", text, flags=re.IGNORECASE)
    return text


def _short_copy(value: str, limit: int = 90) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "..."


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _relative_path(path: str) -> str:
    marker = "projects/alphahunter/"
    if marker in path:
        return marker + path.split(marker, 1)[1]
    return path
