"""Plain-text renderer for Qavorel email digest fallback."""

from __future__ import annotations

import re
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_text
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

from .digest_types import DigestDataBundle, DigestSection
from .html_renderer import DIGEST_DISCLAIMER


def render_text_digest(bundle: DigestDataBundle, sections: list[DigestSection], config: dict[str, Any]) -> str:
    sections_by_id = {section.section_id: section for section in sections}
    if config.get("_sp500_nightly_enabled"):
        return _render_sp500_nightly_text(bundle, sections_by_id, config)
    if config.get("_sp500_top5_enabled"):
        return _render_sp500_top5_text(bundle, sections_by_id, config)
    summary = sections_by_id.get("executive_summary").summary if sections_by_id.get("executive_summary") else {}
    theme = _top_theme_name(sections_by_id.get("sector_watchlists")) or "key sectors"
    theme_sentence = f"{theme} is the strongest actionable theme" if theme != "key sectors" else "active watchlist groups define today's theme context"
    preheader = (
        f"AlphaHunter found {summary.get('buy_count', 0)} Buy signal(s), "
        f"{summary.get('sell_review_count', 0)} Sell Review name(s), "
        f"{summary.get('data_blocked_count', 0)} data-blocked candidate(s), "
        f"with the strongest theme in {theme}."
    )
    lines = [
        "AlphaHunter",
        "Market Intelligence Brief",
        "Pre-Market Research • Signals • Sectors • Risk • Technicals",
        f"Generated: {format_generated_timestamp(bundle.generated_at, str(config.get('timezone') or 'America/New_York'))}",
        "",
        preheader,
        "",
        f"Status: {analysis_status_to_human(bundle.status.scanner_status, bundle.status.errors)}",
        f"Provider status: {provider_status_to_human(bundle.status.provider_status)}",
        "",
        "Editorial Intro",
        "----------------",
        (
            f"Today&apos;s readout highlights {summary.get('buy_count', 0)} Buy candidate(s) and "
            f"{summary.get('sell_review_count', 0)} Sell Review name(s). {theme_sentence}. "
            "The briefing was generated from saved provider data without provider calls."
        ).replace("&apos;", "'"),
        "",
    ]
    for section_id, title in [
        ("executive_summary", "Executive Snapshot"),
        ("directional_signals", "Signal Highlights"),
        ("directional_signal_note", "Signal Highlights"),
        ("core_watchlist", "Core 50 Watchlist"),
        ("research_plans", "Today's Research Setups"),
        ("sector_watchlists", "Theme Watch"),
        ("technical_confirmation", "Technical Readout"),
        ("provider_quality", "Risk Desk"),
        ("broker_readiness", "Broker Readiness"),
        ("backtest_snapshot", "Performance Check"),
    ]:
        section = sections_by_id.get(section_id)
        if not section:
            continue
        lines.extend(_section_lines(section, title_override=title))
        lines.append("")
    lines.extend(_events_ahead_lines(bundle, sections_by_id))
    lines.append("")
    lines.extend(_interactive_report_lines(config))
    lines.append("")
    lines.extend(_feedback_lines())
    lines.append("")
    lines.append(DIGEST_DISCLAIMER)
    return brand_text("\n".join(lines).strip() + "\n")


def _render_sp500_top5_text(bundle: DigestDataBundle, sections_by_id: dict[str, DigestSection], config: dict[str, Any]) -> str:
    section = sections_by_id.get("sp500_top5")
    items = [item for item in (section.items if section else []) if _sp500_card_is_complete(item)]
    pending = section.summary.get("pending_candidates", []) if section and isinstance(section.summary.get("pending_candidates"), list) else []
    requested = int(section.summary.get("top_n", 5) if section else 5)
    lines = [
        "AlphaHunter",
        section.title if section else "S&P 500 Setup Brief",
        f"Generated: {format_generated_timestamp(bundle.generated_at, str(config.get('timezone') or 'America/New_York'))}",
        "",
        f"Complete setups available: {len(items)} of {requested} requested.",
        "Full HTML reports are attached.",
        "",
        "Quick Reference - Complete Setups",
        "---------------------------------",
    ]
    if not items:
        lines.append("No complete S&P 500 research setups were available.")
    for item in items[:5]:
        lines.append(
            f"{item.get('rank')}. {item.get('ticker')} - {item.get('sector', 'Unknown')} - "
            f"{humanize_signal(item.get('signal'))} - {item.get('setup_type', 'Research Setup')} - "
            f"{item.get('plan_status', 'Plan Unavailable')}"
        )
        lines.append(
            f"   Current: {_money(item.get('current_price'))}; Entry: {item.get('entry_zone') or 'n/a'}; "
            f"Target 1: {_money(item.get('target_1'))}; Target 2: {_money(item.get('target_2'))}; "
            f"Invalidation: {_money(item.get('invalidation'))}; R/R: {item.get('reward_risk') or 'n/a'}"
        )
        lines.append(
            f"   Time Horizon: {item.get('time_horizon', 'Manual timing review')}; "
            f"ATR: {item.get('atr_check', 'Unknown')}; Volume: {item.get('volume_confirmation', 'Unknown')}; "
            f"Relative Strength: {item.get('relative_strength', 'Unknown')}"
        )
    for item in items[:5]:
        lines.extend(
            [
                "",
                f"S&P 500 Setup {int(item.get('rank') or 0):02d} - {item.get('setup_type', 'Research Setup')}",
                f"{item.get('ticker')} - {item.get('company_name') or item.get('ticker')}",
                f"Sector: {item.get('sector', 'Unknown')}; Signal: {humanize_signal(item.get('signal'))}; Plan Status: {item.get('plan_status', 'Plan Unavailable')}",
                f"Current Price: {_money(item.get('current_price'))}",
                "Important:" if item.get("plan_status") == "Wait for Deep Pullback" else "",
                "- This is not an active setup." if item.get("plan_status") == "Wait for Deep Pullback" else "",
                "- Wait for price to reset before using the plan." if item.get("plan_status") == "Wait for Deep Pullback" else "",
                "Plan:",
                f"- Entry Zone: {item.get('entry_zone') or 'n/a'}",
                f"- Target 1: {_money(item.get('target_1'))}",
                f"- Target 2: {_money(item.get('target_2'))}",
                f"- Invalidation: {_money(item.get('invalidation'))}",
                f"- Reward/Risk: {item.get('reward_risk') or 'n/a'}",
                f"- Time Horizon: {item.get('time_horizon', 'Manual timing review')}",
                f"- Activation Trigger: {item.get('activation_trigger', 'Validate current price before use.')}",
                "Setup Quality:",
                f"- Setup Quality: {item.get('setup_quality_band', 'n/a')} {item.get('setup_quality_score', 'n/a')}/100",
                f"- ATR Check: {item.get('atr_check', 'Unknown')}",
                f"- Volume: {item.get('volume_confirmation', 'Unknown')}",
                f"- Relative Strength: {item.get('relative_strength', 'Unknown')}",
                "Price vs Entry:",
            ]
        )
        lines.extend(f"- {bullet}" for bullet in (item.get("price_vs_entry_bullets") or [])[:3])
        lines.append("Activation Trigger:")
        lines.extend(f"- {bullet}" for bullet in (item.get("activation_trigger_bullets") or [])[:3])
        lines.extend(
            [
                "Reward/Risk:",
                f"- From entry zone: {item.get('entry_zone_rr_label') or 'Unknown'}, {item.get('reward_risk') or 'n/a'}.",
                f"- From current price: {item.get('current_price_rr_label') or 'Unknown'}, {_rr(item.get('rr_from_current_price_to_target_2'))}.",
                "Why This Made Top 5:",
            ]
        )
        lines.extend(f"- {bullet}" for bullet in (item.get("top5_selection_bullets") or item.get("selection_reason") or [])[:5])
        if item.get("why_watch_not_buy_bullets"):
            lines.append("Why Watch, Not Buy:")
            lines.extend(f"- {bullet}" for bullet in (item.get("why_watch_not_buy_bullets") or [])[:4])
        lines.extend(
            [
                "Review Signals:",
            ]
        )
        lines.extend(f"- {bullet}" for bullet in (item.get("review_signals") or [])[:4])
        lines.append("Event Risk:")
        lines.extend(f"- {bullet}" for bullet in (item.get("event_risk_bullets") or [])[:3])
        lines.append("Relative Strength Context:")
        lines.extend(f"- {bullet}" for bullet in (item.get("relative_strength_bullets") or [])[:3])
        lines.extend(
            [
                "The Thesis:",
            ]
        )
        lines.extend(f"- {bullet}" for bullet in (item.get("thesis_bullets") or item.get("selection_reason") or [])[:4])
        lines.append("Caution:")
        lines.extend(f"- {bullet}" for bullet in (item.get("caution_bullets") or item.get("main_caveat") or ["Confirm latest price before using levels."])[:4])
        lines.append("Data Freshness:")
        lines.extend(f"- {bullet}" for bullet in (item.get("data_freshness_bullets") or [])[:3])
    lines.extend(["", "Pending Watchlist Candidates", "-----------------------------"])
    if pending:
        for item in pending[:5]:
            reasons = ", ".join(str(reason) for reason in (item.get("completion_reasons_display") or item.get("completion_reasons") or [])[:3]) or "Incomplete setup"
            lines.append(f"- {item.get('ticker')} - Core score {item.get('core_watchlist_score', 'n/a')} - {reasons}")
    else:
        lines.append("- None.")
    if sections_by_id.get("broker_readiness"):
        lines.extend(["", * _broker_readiness_lines(sections_by_id.get("broker_readiness"))])
    lines.extend(["", *_source_confidence_lines(bundle, sections_by_id)])
    lines.extend(["", *_safety_status_lines(bundle, sections_by_id)])
    lines.extend(
        [
            "",
            "Attached Reports",
            "----------------",
            "- Interactive Research Console",
            "- S&P 500 Top Setups HTML Report",
            "- Research Plans",
            "Reports are generated locally. Attachments are included so this briefing can be reviewed outside the AlphaHunter folder.",
            "",
            DIGEST_DISCLAIMER,
        ]
    )
    return brand_text("\n".join(lines).strip() + "\n")


def _render_sp500_nightly_text(bundle: DigestDataBundle, sections_by_id: dict[str, DigestSection], config: dict[str, Any]) -> str:
    movers = sections_by_id.get("sp500_movers")
    picks = sections_by_id.get("sp500_top5")
    emerging = sections_by_id.get("emerging_leaders")
    strict_investment = _strict_investment_email(config)
    mover_items = movers.items if movers else []
    pick_items = list(picks.items if picks else [])
    ready_pick_items = [item for item in pick_items if item.get("ready_to_enter")]
    waiting_pick_items = [item for item in pick_items if not item.get("ready_to_enter")]
    emerging_items = list(emerging.items if emerging else [])
    ready_emerging_items = [item for item in emerging_items if item.get("ready_to_enter")]
    waiting_emerging_items = [item for item in emerging_items if not item.get("ready_to_enter")]
    sp500_watch = picks.summary.get("not_ready_candidates", []) if picks and isinstance(picks.summary.get("not_ready_candidates"), list) else []
    emerging_watch = emerging.summary.get("not_ready_candidates", []) if emerging and isinstance(emerging.summary.get("not_ready_candidates"), list) else []
    lines = [
        PRODUCT_BRAND,
        "S&P 500 Nightly Brief",
        f"Generated: {format_generated_timestamp(bundle.generated_at, str(config.get('timezone') or 'America/New_York'))}",
        "",
        "Today's Readout",
        "---------------",
        f"- Movers: {', '.join(str(item.get('ticker')) for item in mover_items[:5]) or 'none'}.",
    ]
    if strict_investment:
        lines.extend(
            [
                f"- S&P 500 Setups: {', '.join(str(item.get('ticker')) for item in pick_items[:5]) or 'none'}.",
                f"- Emerging Leaders: {', '.join(str(item.get('ticker')) for item in emerging_items[:5]) or 'none'}.",
                f"- Readiness mix: S&P 500 {_status_mix_text(pick_items)}; Emerging {_status_mix_text(emerging_items)}.",
                "- Latest news gate is shown on each setup card; sandbox eligibility is blocked when news is unavailable.",
            ]
        )
    else:
        lines.extend(
            [
                f"- S&P 500 Setups: {', '.join(str(item.get('ticker')) for item in pick_items[:5]) or 'none'}.",
                f"- Ready now: {', '.join(str(item.get('ticker')) for item in ready_pick_items[:5]) or 'none'}.",
                f"- Waiting: {', '.join(str(item.get('ticker')) for item in waiting_pick_items[:5]) or 'none'}.",
                f"- Emerging Leaders: {', '.join(str(item.get('ticker')) for item in emerging_items[:5]) or 'none'}.",
                f"- Emerging ready now: {', '.join(str(item.get('ticker')) for item in ready_emerging_items[:5]) or 'none'}.",
                f"- Emerging watch / trigger pending: {', '.join(str(item.get('ticker')) for item in waiting_emerging_items[:5]) or 'none'}.",
            ]
        )
        watch_names = [str(item.get("ticker")) for item in (sp500_watch + emerging_watch)[:8] if item.get("ticker")]
        if watch_names:
            lines.append(f"- Watchlist only: {', '.join(watch_names)}.")
    lines.extend([
        "",
        "S&P 500 Top Movers",
        "-------------------",
    ])
    if not mover_items:
        lines.append("No S&P 500 movers were available from saved local data.")
    for item in mover_items[:5]:
        move = item.get("percent_change_1d")
        move_text = f"{move:+.2f}%" if isinstance(move, (int, float)) else _display(move)
        rel = item.get("relative_volume")
        rel_text = f"{rel:.2f}x" if isinstance(rel, (int, float)) else _display(rel)
        lines.append(f"{item.get('rank')}. {item.get('ticker')} - {item.get('mover_type')} - move {move_text}, relative volume {rel_text}")
        if _selection_text(item):
            lines.append(f"   Selection: {_selection_text(item)}")
        lines.append(f"   {item.get('move_reason') or 'Price and volume action ranked strongly in saved local data.'}")
    setup_title = "S&P 500 Top 5 Setups"
    lines.extend(["", setup_title, "-" * min(38, len(setup_title))])
    if not pick_items:
        lines.append("No valid S&P 500 setup cards were available from saved local data today.")
    for item in pick_items[:5]:
        badge = _investment_badge_text(item)
        lines.append(
            f"{item.get('display_rank') or item.get('rank')}. {item.get('ticker')} - {humanize_signal(item.get('signal'))} - "
            f"{item.get('setup_type', 'Research Setup')} - {badge}"
        )
        lines.append(
            f"   Current: {_money(item.get('current_price'))}; Entry: {item.get('entry_zone')}; "
            f"Target 1: {_money(item.get('target_1'))}; Target 2: {_money(item.get('target_2'))}; "
            f"Invalidation: {_money(item.get('invalidation'))}; Current R/R: {_rr_text(item)}"
        )
        lines.append(
            f"   Horizon: {item.get('time_horizon', 'Manual timing review')}; ATR: {item.get('atr_check', 'Unavailable')}; "
            f"Volume: {item.get('volume_confirmation', 'Unavailable')}; RS: {item.get('relative_strength', 'Unavailable')}; "
            f"Event: {_event_text(item)}"
        )
        lines.append(f"   Latest News: {_news_text(item)}")
        if _quote_text(item):
            lines.append(f"   Quote Source: {_quote_text(item)}")
        if _selection_text(item):
            lines.append(f"   Selection: {_selection_text(item)}")
        lines.append(f"   Readout: {_one_line(item.get('thesis_bullets') or item.get('top5_selection_bullets'))}")
        lines.append(f"   Caution: {_one_line(item.get('caution_bullets') or item.get('why_watch_not_buy_bullets'))}")
        lines.append(f"   Next condition: {_wait_condition(item) if not item.get('ready_to_enter') else 'setup remains active while price stays inside the listed plan window.'}")
    emerging_title = "Emerging Leaders / Pre-Breakout Watch"
    lines.extend(["", emerging_title, "-" * min(38, len(emerging_title))])
    if not emerging_items:
        lines.append("No valid emerging leader cards were available from saved local data today.")
    for item in emerging_items[:5]:
        badge = _investment_badge_text(item)
        lines.append(
            f"{item.get('display_rank') or item.get('rank')}. {item.get('ticker')} - {item.get('theme', 'Unknown / Other')} - {badge}"
        )
        lines.append(
            f"   Current: {_money(item.get('current_price'))}; Breakout: {_money(item.get('breakout_level'))}; Entry: {item.get('entry_zone')}; Trigger: {_money(item.get('trigger_price'))}"
        )
        lines.append(
            f"   Target 1: {_money(item.get('target_1'))}; Target 2: {_money(item.get('target_2'))}; "
            f"Invalidation: {_money(item.get('invalidation_level'))}; Current R/R: {_rr_text(item)}; Horizon: {item.get('time_horizon')}"
        )
        lines.append(f"   Latest News: {_news_text(item)}")
        if _quote_text(item):
            lines.append(f"   Quote Source: {_quote_text(item)}")
        if _selection_text(item):
            lines.append(f"   Selection: {_selection_text(item)}")
        lines.append(f"   Readout: {_one_line(item.get('thesis_bullets') or item.get('why_emerging_bullets'))}")
        lines.append(f"   Caution: {_one_line(item.get('caution_bullets'))}")
        lines.append(f"   Next condition: {_wait_condition(item) if not item.get('ready_to_enter') else 'setup remains active while the listed trigger/entry window stays valid.'}")
    if not strict_investment:
        lines.extend(["", "Common Notes", "------------"])
        lines.append("- Most setup candidates are Watch, not Buy.")
        lines.append("- Latest news/catalyst status is shown on each card; sandbox is blocked by default when news is unavailable.")
        lines.append("- Waiting setups are not ready-to-enter until their listed next condition is met.")
        lines.extend(["", "Watchlist - Not Ready Yet", "--------------------------"])
        if sp500_watch:
            lines.append("S&P 500 Additional Watchlist:")
            for item in sp500_watch[:5]:
                lines.append(f"- {item.get('ticker')} - {item.get('ready_to_enter_status') or item.get('plan_status') or 'Not Ready'} - {_wait_condition(item)}")
        if emerging_watch:
            lines.append("Emerging Additional Watchlist:")
            for item in emerging_watch[:5]:
                lines.append(f"- {item.get('ticker')} - {item.get('ready_to_enter_status') or item.get('pre_breakout_stage') or 'Not Ready'} - {_wait_condition(item)}")
        if not sp500_watch and not emerging_watch:
            lines.append("- None.")
    lines.extend(["", "Risk / Data Notes", "-----------------"])
    lines.append("Fresh price data is not enough for sandbox eligibility; latest news/catalyst gate must pass.")
    if not strict_investment:
        lines.append("Ready-gate diagnostics were generated for rejected setup and emerging candidates.")
    if sections_by_id.get("broker_readiness"):
        lines.extend(["", * _broker_readiness_lines(sections_by_id.get("broker_readiness"))])
    lines.extend(["", *_source_confidence_lines(bundle, sections_by_id)])
    lines.extend(["", *_safety_status_lines(bundle, sections_by_id)])
    lines.extend(
        [
            "",
            "Report Status",
            "-------------",
            "ATTACHMENT_MANIFEST_LIST_START",
            "Report packaging will be finalized before send.",
            "ATTACHMENT_MANIFEST_LIST_END",
            "",
            DIGEST_DISCLAIMER,
        ]
    )
    return brand_text("\n".join(lines).strip() + "\n")


def _rr_text(item: dict[str, Any]) -> str:
    value = item.get("current_price_rr_to_target_2") or item.get("rr_from_current_price_to_target_2") or item.get("reward_risk_from_current") or item.get("reward_risk")
    if isinstance(value, (int, float)):
        return f"{value:.2f}R"
    return str(value or "Available in report")


def _event_text(item: dict[str, Any]) -> str:
    if item.get("latest_news_checked") is False or item.get("news_gate_status") in {"unavailable", "stale", "blocked"}:
        return f"{item.get('catalyst_risk_label') or 'News unavailable'}; {item.get('sandbox_eligibility_impact') or 'sandbox blocked by default'}"
    if item.get("catalyst_risk_label"):
        return f"{item.get('catalyst_risk_label')} ({item.get('news_gate_status') or 'news gate checked'})"
    return str(item.get("event_risk_label") or item.get("event_risk") or "Latest news unavailable; sandbox blocked by default until catalyst gate is checked")


def _news_text(item: dict[str, Any]) -> str:
    checked = "yes" if item.get("latest_news_checked") else "no"
    risk = str(item.get("catalyst_risk_label") or "News Unavailable")
    gate = str(item.get("news_gate_status") or "unavailable")
    headline = _safe_source_text(item.get("latest_material_headline"))
    impact = str(item.get("sandbox_eligibility_impact") or ("sandbox blocked by default" if checked == "no" else "news gate checked"))
    provider_note = _news_provider_note(item)
    if headline:
        return f"checked {checked}; {risk}; gate {gate}; {headline}; {impact}{provider_note}"
    return f"checked {checked}; {risk}; gate {gate}; {impact}{provider_note}"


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


def _quote_text(item: dict[str, Any]) -> str:
    if not (item.get("quote_provider") or item.get("price_provider")):
        return ""
    provider = str(item.get("quote_provider") or item.get("price_provider") or "saved/local")
    status = str(item.get("quote_realtime_status") or item.get("quote_status") or "unknown")
    freshness = str(item.get("quote_freshness_status") or item.get("price_freshness") or "unknown")
    return f"{provider}; {status}; {freshness}"


def _selection_text(item: dict[str, Any]) -> str:
    text = str(item.get("selection_badge") or "").strip()
    if text:
        return text
    evidence = item.get("selection_evidence") if isinstance(item.get("selection_evidence"), dict) else {}
    pool = evidence.get("selected_source_pool") or item.get("selected_source_pool")
    if not pool:
        return ""
    repeat = "Repeated" if evidence.get("is_repeat_pick") or item.get("is_repeat_pick") else "New today"
    quote = "fresh quote yes" if evidence.get("fresh_quote_used") or item.get("fresh_quote_used") else "fresh quote no"
    news = "fresh news yes" if evidence.get("fresh_news_used") or item.get("fresh_news_used") else "fresh news no"
    return f"Source: {pool}; {repeat}; {quote}; {news}"


def _one_line(value: Any) -> str:
    if isinstance(value, list) and value:
        return str(value[0])
    if value:
        return str(value)
    return "Validate latest price, liquidity, and event risk manually."


def _status_mix_text(items: list[dict[str, Any]]) -> str:
    counts: dict[str, int] = {}
    for item in items:
        status = str(item.get("actionability_status") or item.get("readiness_badge") or item.get("ready_to_enter_status") or "Watch-First")
        if status.startswith("Not Ready - "):
            status = status.replace("Not Ready - ", "", 1)
        counts[status] = counts.get(status, 0) + 1
    return ", ".join(f"{count} {status}" for status, count in counts.items() if status) or "statuses shown on each card"


def _wait_condition(item: dict[str, Any]) -> str:
    if item.get("next_action_condition"):
        return str(item.get("next_action_condition"))
    blockers = item.get("ready_to_enter_blockers") if isinstance(item.get("ready_to_enter_blockers"), list) else []
    status = str(item.get("ready_to_enter_status") or "")
    blocker = str(status if status else blockers[0] if blockers else "needs active entry condition")
    if "Pullback" in blocker and item.get("entry_zone"):
        return f"needs price inside {item.get('entry_zone')}"
    trigger = item.get("trigger_price") or item.get("breakout_level")
    if "Breakout Trigger Pending" in blocker and trigger:
        return f"needs close above {_money(trigger)}"
    if "Weak Current R/R" in blocker:
        return "current-price reward/risk must improve"
    return humanize_flag(blocker)


def _readiness_badge_text(item: dict[str, Any]) -> str:
    status = str(item.get("readiness_badge") or item.get("ready_to_enter_status") or "Watch-First")
    if status.startswith("Not Ready - "):
        status = status.replace("Not Ready - ", "", 1)
    return status or "Watch-First"


def _investment_badge_text(item: dict[str, Any]) -> str:
    return str(item.get("actionability_status") or _readiness_badge_text(item) or "Watch-First")


def _strict_investment_email(config: dict[str, Any]) -> bool:
    investment = config.get("investment_ready_email") if isinstance(config.get("investment_ready_email"), dict) else {}
    return bool(investment.get("enabled") and investment.get("strict_requested_count") and not config.get("_allow_partial_ready_email"))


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
    for key in required:
        value = item.get(key)
        if isinstance(value, list):
            if not value:
                return False
            continue
        if value in {None, "", "n/a", "Unknown"}:
            return False
    return True


def _broker_readiness_lines(section: DigestSection | None) -> list[str]:
    if not section:
        return []
    summary = section.summary or {}
    if not summary.get("enabled") and str(summary.get("mode") or "disabled") in {"disabled", "missing"}:
        return []
    lines = ["Broker Readiness", "----------------"]
    lines.append(f"Environment: {summary.get('environment') or 'sandbox'}")
    lines.append(f"Mode: {summary.get('mode') or 'disabled'}")
    lines.append(f"Read-only connected: {summary.get('read_only_connected', False)}")
    lines.append(f"Production preview enabled: {summary.get('production_preview_enabled', False)}")
    lines.append(f"Live placement enabled: {summary.get('live_place_enabled', False)}")
    lines.append(f"Kill switch enabled: {summary.get('kill_switch_enabled', True)}")
    if summary.get("errors"):
        lines.append("Errors: " + "; ".join(_human_broker_message(item) for item in summary.get("errors", [])[:2]))
    return lines


def _source_confidence_lines(bundle: DigestDataBundle, sections_by_id: dict[str, DigestSection]) -> list[str]:
    provider = sections_by_id.get("provider_quality").summary if sections_by_id.get("provider_quality") else {}
    sections = [section for key, section in sections_by_id.items() if key in {"sp500_movers", "sp500_top5", "emerging_leaders"}]
    provider_calls = sum(int((section.summary or {}).get("provider_calls_made") or 0) for section in sections)
    news_calls = sum(int((section.summary or {}).get("news_calls_made") or 0) for section in sections)
    candidate_count = sum(len(section.items or []) for section in sections)
    primary = str(provider.get("primary_provider") or "auto").upper()
    status = provider.get("provider_display_status") or provider_status_to_human(provider.get("status") or bundle.status.provider_status)
    return [
        "Source Confidence",
        "-----------------",
        f"- Quote/data: {status}; primary route {primary}; provider calls recorded {provider_calls}.",
        f"- News/catalyst: latest gate shown on setup cards; news calls recorded {news_calls}.",
        f"- Setup plans: {candidate_count} displayed candidate card(s) carry quote, plan, and selection-source context.",
        "- Broker actions: none for this research digest.",
    ]


def _safety_status_lines(bundle: DigestDataBundle, sections_by_id: dict[str, DigestSection]) -> list[str]:
    broker = sections_by_id.get("broker_readiness").summary if sections_by_id.get("broker_readiness") else {}
    live_enabled = bool(broker.get("live_place_enabled"))
    production_preview = bool(broker.get("production_preview_enabled"))
    return [
        "Safety Status",
        "-------------",
        "- Research workflow only; this digest did not create or release trade tickets.",
        "- No production orders were placed and no live orders were placed.",
        f"- Live trading locked: {'no' if live_enabled else 'yes'}.",
        f"- Production preview status: {'enabled separately' if production_preview else 'not used in this run'}.",
        f"- Broker order count observed today: {broker.get('new_orders_today', 0)}.",
    ]


def _section_lines(section: DigestSection, *, title_override: str | None = None) -> list[str]:
    lines = [title_override or section.title]
    lines.append("-" * min(40, len(section.title)))
    if not section.items and not section.summary:
        lines.append(section.empty_message)
        return lines
    if section.kind == "executive_summary":
        summary = section.summary
        lines.append("Analysis completed successfully.")
        lines.append(f"{_display(summary.get('candidates_scored'))} candidates were scored across {_display(summary.get('universe_scanned'))} universe symbols.")
        lines.append(
            "Directional signals: "
            f"{summary.get('strong_buy_count', 0)} {humanize_signal('STRONG_BUY')}, "
            f"{summary.get('buy_count', 0)} {humanize_signal('BUY')}, "
            f"{summary.get('sell_review_count', 0)} {humanize_signal('SELL_REVIEW')}, "
            f"{summary.get('data_blocked_count', 0)} {humanize_signal('DATA_BLOCKED')}."
        )
        lines.append(f"Provider status: {_display(summary.get('provider_display_status') or _provider_status_label(summary.get('provider_status')))}; report used {data_mode_to_human(summary.get('fmp_usage_mode')).lower()}.")
        lines.append(
            f"Alerts: {_display(summary.get('total_alert_count'))} total; "
            f"{_display(summary.get('critical_or_important_alert_count'))} critical / important; "
            f"{_display(summary.get('watch_info_alert_count'))} watch/info."
        )
        if summary.get("critical_stale_candidate_count") or summary.get("optional_unknown_candidate_count"):
            lines.append(
                f"Data freshness: critical data {'Fresh' if summary.get('critical_stale_candidate_count', 0) == 0 else 'Stale'}; "
                f"optional news/catalyst unknown {summary.get('optional_unknown_candidate_count', 0)}; "
                f"signal-blocking stale data {summary.get('signal_blocking_stale_candidate_count', summary.get('critical_stale_candidate_count', 0))}."
            )
        if (summary.get("backtest_completed_windows") or 0) == 0 and (summary.get("backtest_pending_windows") or 0) > 0:
            lines.append(f"Backtest is warming up. No completed forward windows yet. {summary.get('backtest_pending_windows')} candidate windows are pending.")
    elif section.kind == "alerts":
        summary = section.summary or {}
        lines.append(
            f"Alerts: {summary.get('total', 0)} total; "
            f"{summary.get('critical', 0)} critical / {summary.get('important', 0)} important; "
            f"{summary.get('watch_info', 0)} watch/info."
        )
        if not section.items:
            lines.append(section.empty_message)
        for item in section.items:
            lines.append(f"{item.get('severity', 'info').upper()} {item.get('ticker', '')}: {item.get('title') or item.get('alert_type')} - {item.get('reason') or item.get('summary', '')}")
    elif section.kind == "review_queue":
        if not section.items:
            lines.append(section.empty_message)
        for item in section.items[:5]:
            risk_values = item.get("risk_flags") or ([item.get("key_risk")] if item.get("key_risk") else [])
            risk_summary, _ = risk_reason_to_bullets(risk_values, item.get("why_review_now") or item.get("reason"), max_items=1)
            lines.append(
                f"{item.get('ticker', '')}: Signal {humanize_signal(item.get('directional_signal') or 'n/a')}, "
                f"score {_display(item.get('score'))}, confidence {_display(item.get('confidence_band'))}. "
                f"Why now: {_short_copy(item.get('why_review_now') or item.get('reason', ''))}. Main risk: {risk_summary}."
            )
    elif section.kind == "news_catalysts":
        if not section.items:
            lines.append(section.empty_message)
        for item in section.items:
            kind = "risk" if (item.get("risk_score_impact") or 0) < 0 else item.get("sentiment_label", "unknown")
            lines.append(f"{str(kind).upper()} {item.get('ticker', '')}: {item.get('category', '')} - {_safe_source_text(item.get('title', ''))}")
    elif section.kind == "sector_watchlists":
        if not section.items:
            lines.append(section.empty_message)
        for sector in section.items[:5]:
            lines.append(
                f"{sector.get('sector_group')}: {sector.get('candidate_count', 0)} candidates, "
                f"{sector.get('buy_count', 0)} {humanize_signal('BUY')}, {sector.get('watch_count', 0)} {humanize_signal('WATCH')}, "
                f"{sector.get('needs_review_count', 0)} {humanize_signal('NEEDS_REVIEW')}, {sector.get('sell_review_count', 0)} {humanize_signal('SELL_REVIEW')}, "
                f"{sector.get('news_status') or 'news unknown'}"
            )
            for item in sector.get("items", [])[:2]:
                lines.append(f"  {item.get('ticker')}: {humanize_signal(item.get('directional_signal'))} score {_display(item.get('score'))}")
    elif section.kind == "directional_signals":
        if not section.summary.get("enabled"):
            lines.append("Directional signals are disabled for this digest.")
        elif not section.items:
            lines.append(section.empty_message)
        else:
            counts = section.summary.get("signal_counts", {}) or {}
            lines.append(f"Signals: {counts.get('STRONG_BUY', 0)} {humanize_signal('STRONG_BUY')}, {counts.get('BUY', 0)} {humanize_signal('BUY')}, {counts.get('SELL_REVIEW', 0)} {humanize_signal('SELL_REVIEW')}, {counts.get('DATA_BLOCKED', 0)} {humanize_signal('DATA_BLOCKED')}")
            calibration = section.summary.get("calibration_v2", {}) if isinstance(section.summary.get("calibration_v2"), dict) else {}
            if calibration:
                warnings = ", ".join(calibration.get("distribution", {}).get("warning_flags", []) or [])
                if warnings:
                    lines.append(f"Calibration note: {warnings}")
            groups = section.summary.get("compact_groups", {}) if isinstance(section.summary.get("compact_groups"), dict) else {}
            for key, title in [("STRONG_BUY", humanize_signal("STRONG_BUY")), ("BUY", humanize_signal("BUY")), ("SELL_REVIEW", humanize_signal("SELL_REVIEW")), ("SELL", humanize_signal("SELL")), ("WATCH", humanize_signal("WATCH"))]:
                rows = [row for row in groups.get(key, []) if isinstance(row, dict)]
                if not rows:
                    continue
                lines.append(f"{title}:")
                for item in rows:
                    lines.append(f"  {item.get('ticker', '')}: score {_display(item.get('score'))}; {humanize_flag(item.get('context') or 'current signal context')}; Confidence: {_confidence_text(item.get('confidence_explanation'))}")
    elif section.kind == "data_quality_blocked":
        count = section.summary.get("data_blocked_count", 0)
        if not count:
            lines.append(section.empty_message)
        else:
            reasons = section.summary.get("top_blocked_reasons", {}) or {}
            reason_text = "; ".join(f"{key} ({value})" for key, value in list(reasons.items())[:3]) or "critical scanner input missing"
            tickers = ", ".join(str(item.get("ticker")) for item in section.items if item.get("ticker"))
            lines.append(f"{count} records were data-blocked. Top reasons: {reason_text}.")
            lines.append(f"Affected tickers: {tickers or 'see diagnostics'}.")
            lines.append(f"Diagnostics: {section.summary.get('diagnostics_path') or 'n/a'}")
    elif section.kind == "directional_signal_note":
        lines.append(str(section.summary.get("message") or "Directional signals generated locally but omitted from email."))
    elif section.kind == "candidates":
        if not section.items:
            lines.append(section.empty_message)
        for item in section.items:
            score = item.get("brain_v2_score") or item.get("score")
            risk_summary, _ = risk_reason_to_bullets(item.get("risk_flags") or [item.get("main_risk")], item.get("main_reason"), max_items=1)
            lines.append(f"{item.get('ticker', '')}: score {_display(score)}, confidence {_confidence_text(item.get('confidence_explanation'))}. {_short_copy(item.get('main_reason', ''))} Risk: {risk_summary}.")
    elif section.kind == "backtest":
        summary = section.summary
        if not summary.get("strategy_count"):
            lines.append(section.empty_message)
        else:
            lines.append(f"Completed windows: {_display(summary.get('completed_candidate_windows'))}; pending windows: {_display(summary.get('pending_candidate_windows'))}")
            if (summary.get("completed_candidate_windows") or 0) == 0 and (summary.get("pending_candidate_windows") or 0) > 0:
                lines.append(f"Backtest is warming up. No completed forward windows yet. {summary.get('pending_candidate_windows')} candidate windows are pending.")
            else:
                lines.append(f"Best 5-day rule: {_display(summary.get('best_strategy_5d'))}")
                lines.append(f"Best 21-day rule: {_display(summary.get('best_strategy_21d'))}")
    elif section.kind == "provider_quality":
        summary = section.summary
        lines.append(f"Primary provider: {_display(summary.get('primary_provider'))}; FMP: {_display(summary.get('fmp_status'))}")
        lines.append(f"Fallback count: {_display(summary.get('fallback_count'))}; conflicts: {_display(summary.get('provider_conflict_count'))}")
    elif section.kind == "freshness_provider_quality":
        summary = section.summary
        lines.append(f"Provider: {_display(summary.get('provider_display_status') or provider_status_to_human(summary.get('status')))}; primary: {_display(summary.get('primary_provider')).upper()}; data mode: {data_mode_to_human(summary.get('fmp_mode'))}")
        lines.append(f"Critical data: {freshness_status_to_human(summary.get('critical_data_status'))}; optional news/catalyst: {freshness_status_to_human(summary.get('optional_data_status'))}; signal-blocking stale data: {_display(summary.get('signal_blocking_stale_candidate_count'))}")
        lines.append(f"Partial data warnings: {_display(summary.get('partial_data_warning_count'))}; fallbacks: {_display(summary.get('fallback_count'))}; conflicts: {_display(summary.get('provider_conflict_count'))}")
    elif section.kind == "technical_confirmation":
        summary = section.summary
        if not summary.get("enabled"):
            lines.append(section.empty_message)
        else:
            lines.append(
                f"Mode: {_display(summary.get('mode'))}; strong clean {summary.get('strong_clean_confirmation_count', 0)}, "
                f"positive with risk {summary.get('positive_with_risk_count', 0)}, "
                f"overextended risk {summary.get('overextended_risk_count', 0)}, "
                f"signal conflicts {summary.get('technical_directional_conflict_count', 0)}."
            )
            lines.append("Technical details are available in the research console.")
            clean = summary.get("top_clean_confirmations", []) if isinstance(summary.get("top_clean_confirmations"), list) else []
            if clean:
                lines.append("Top clean confirmations: " + ", ".join(str(item.get("ticker")) for item in clean if item.get("ticker")))
            risks = summary.get("top_technical_risks", []) if isinstance(summary.get("top_technical_risks"), list) else []
            for item in risks[:3]:
                lines.append(
                    f"{item.get('ticker', '')}: {item.get('technical_confirmation_label', '')}, "
                    f"score {_display(item.get('technical_composite_score'))}. "
                    + " ".join(technical_reason_to_bullets(item.get("technical_signal_summary"), max_items=2))
                )
    elif section.kind == "technical_performance":
        summary = section.summary
        if not summary.get("enabled"):
            lines.append(section.empty_message)
        elif (summary.get("completed_windows") or 0) == 0:
            lines.append(f"Technical performance tracking is warming up. Events tracked: {summary.get('events_total', 0)}. Pending windows: {summary.get('pending_windows', 0)}.")
        else:
            lines.append(f"Events tracked: {summary.get('events_total', 0)}; completed windows: {summary.get('completed_windows', 0)}; pending windows: {summary.get('pending_windows', 0)}.")
            lines.append(f"Strongest cohort: {_display(summary.get('strongest_completed_cohort'))}; largest drawdown cohort: {_display(summary.get('largest_drawdown_cohort'))}.")
    elif section.kind == "research_plans":
        if not section.items:
            lines.append(section.empty_message)
        else:
            lines.append("Quick Reference - Today's Setups")
            for index, item in enumerate(section.summary.get("quick_reference", [])[:8], start=1):
                lines.append(
                    f"{index}. {item.get('ticker', '')} - {humanize_signal(item.get('signal'))} - "
                    f"{item.get('setup_type', 'n/a')} - {item.get('plan_actionability_label') or item.get('plan_status_detail', 'Plan Unavailable')}"
                )
                lines.append(
                    f"   Entry: {_price_zone(item)} | Target 2: {_money(item.get('target_2'))} | "
                    f"Current R/R: {item.get('current_price_rr_label', 'Unknown')} | Entry R/R: {item.get('entry_zone_rr_label', 'Unknown')}"
                )
            for index, item in enumerate(section.items[:5], start=1):
                lines.append("")
                lines.append(f"Research Setup {index:02d} - {item.get('setup_type', 'Research Setup')}")
                lines.append(f"{item.get('ticker', '')} - {item.get('company_name') or item.get('ticker', '')}")
                lines.append(f"Signal: {humanize_signal(item.get('signal'))}; Actionability: {item.get('plan_actionability_label') or item.get('plan_status_detail', 'Plan Unavailable')}; Current Price: {_money(item.get('current_price'))}")
                if item.get("plan_status_detail") == "Risk Review Only" or item.get("signal") == "SELL_REVIEW":
                    lines.append(f"Recovery Trigger: {_money(item.get('recovery_trigger'))}; Deterioration Trigger: {_money(item.get('deterioration_trigger'))}")
                else:
                    lines.append(f"Entry Zone: {_price_zone(item)}; Target 1: {_money(item.get('target_1'))}; Target 2: {_money(item.get('target_2'))}; Invalidation: {_money(item.get('invalidation_level'))}")
                if item.get("plan_geometry_note"):
                    lines.append(f"Plan note: {item.get('plan_geometry_note')}")
                lines.append("Setup Snapshot:")
                lines.append(f"- ATR check: {item.get('atr_check_label', 'Unknown')}")
                lines.append(f"- Volume confirmation: {item.get('volume_confirmation_label', 'Unknown')}")
                lines.append(f"- Relative strength: {item.get('relative_strength_label', 'Unknown')}")
                lines.append("Trend Support:")
                lines.extend(f"- {bullet}" for bullet in (item.get("trend_support_bullets") or [])[:3])
                lines.append("Entry Support:")
                lines.extend(f"- {bullet}" for bullet in (item.get("entry_support_bullets") or [])[:3])
                lines.append("Confirmation:")
                lines.extend(f"- {bullet}" for bullet in (item.get("confirmation_bullets") or [])[:4])
                lines.append("Reward/Risk:")
                lines.extend(f"- {bullet}" for bullet in (item.get("reward_risk_bullets") or [])[:4])
                lines.append("The Thesis:")
                lines.extend(f"- {bullet}" for bullet in (item.get("thesis_bullets") or [])[:3])
                lines.append("Caution:")
                lines.extend(f"- {bullet}" for bullet in (item.get("caution_bullets") or ["Confirm latest price before using levels."])[:3])
    elif section.kind == "core_watchlist":
        if not section.items:
            lines.append(section.empty_message)
        else:
            lines.append(
                f"Mode: Enabled; selected {section.summary.get('selected_count', 0)}; "
                f"sectors represented {section.summary.get('sector_coverage_count', 0)}; "
                f"provider calls {section.summary.get('provider_calls_made', 0)}."
            )
            top_liq = section.summary.get("top_liquidity", [])
            if isinstance(top_liq, list):
                lines.append(f"Highest liquidity: {', '.join(str(item) for item in top_liq[:5]) or 'n/a'}")
            additions = section.summary.get("additions", [])
            removals = section.summary.get("review_for_removal", [])
            lines.append(f"New additions: {len(additions) if isinstance(additions, list) else 0}; review for removal: {len(removals) if isinstance(removals, list) else 0}.")
            for item in section.items[:5]:
                lines.append(f"{item.get('ticker', '')}: sector {item.get('sector', 'Unknown')}; core score {_display(item.get('core_watchlist_score'))}; liquidity {_display(item.get('liquidity_score'))}.")
            if section.summary.get("report_path"):
                lines.append(f"Full Core 50 report: {_relative_path(str(section.summary.get('report_path')))}")
    elif section.kind == "links":
        if not section.items:
            lines.append(section.empty_message)
        for item in section.items:
            lines.append(f"{item.get('label')}: {_relative_path(str(item.get('path') or ''))}")
    else:
        if not section.items:
            lines.append(section.empty_message)
        for item in section.items:
            if isinstance(item, dict):
                lines.append(f"{item.get('ticker', '')}: {item.get('reason') or item.get('summary', '')}")
    return lines


def _interactive_report_lines(config: dict[str, Any]) -> list[str]:
    output = config.get("output", {})
    inputs = config.get("input_files", {})
    return [
        "Open Research Console",
        "---------------------",
        f"Interactive report: {_relative_path(str(output.get('latest_interactive_report') or 'projects/alphahunter/output/automation/digests/latest_interactive_report.html'))}",
        f"Main Markdown report: {_relative_path(str(inputs.get('latest_report_md') or 'projects/alphahunter/output/nightly/latest_report.md'))}",
        f"Technical report: {_relative_path(str(inputs.get('technical_report_md') or 'projects/alphahunter/output/nightly/technical_indicators/latest_technical_report.md'))}",
        f"Signal report: {_relative_path(str(inputs.get('directional_signal_report_md') or 'projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md'))}",
    ]


def _events_ahead_lines(bundle: DigestDataBundle, sections_by_id: dict[str, DigestSection]) -> list[str]:
    items: list[str] = []
    review = sections_by_id.get("review_queue").items if sections_by_id.get("review_queue") else []
    candidate_rows = [candidate.to_dict() for candidate in bundle.candidates]
    seen: set[str] = set()
    for item in review + candidate_rows:
        text = " ".join(str(value) for value in item.get("bucket_names", [])) + " " + str(item.get("reason") or item.get("main_reason") or "")
        if "earnings" not in text.lower():
            continue
        ticker = str(item.get("ticker") or "").upper()
        if ticker and ticker not in seen:
            seen.add(ticker)
            items.append(f"- {ticker}: Upcoming earnings watch.")
    lines = ["Events Ahead", "------------"]
    if items:
        lines.extend(items[:5])
    else:
        lines.extend(
            [
                "No major candidate events found in saved data.",
                "- Earnings data is unavailable or not refreshed.",
                "- Review the full report before relying on event timing.",
            ]
        )
    return lines


def _feedback_lines() -> list[str]:
    return [
        "Was this briefing useful?",
        "------------------------",
        "Options: Useful | Too noisy | Missed something | Bad signal",
        "Feedback note: add comments to projects/alphahunter/output/feedback/latest_feedback_notes.md",
    ]


def _top_theme_name(section: DigestSection | None) -> str:
    if not section or not section.items:
        return ""
    return str(section.items[0].get("sector_group") or "")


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


def _pct_text(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"{numeric:.1f}%"


def _price_zone(item: dict[str, Any]) -> str:
    low = _money(item.get("ideal_entry_low"))
    high = _money(item.get("ideal_entry_high"))
    return "n/a" if low == "n/a" or high == "n/a" else f"{low} - {high}"


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _confidence_text(value: Any) -> str:
    if isinstance(value, dict):
        return confidence_to_short_text(value)
    return "n/a"


def _provider_status_label(status: Any) -> str:
    return provider_status_to_human(status)


def _safe_source_text(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"\bstrong\s+buy\b", "positive rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bstrong\s+sell\b", "negative rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bbuy\b", "positive rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bsell\b", "negative rating action", text, flags=re.IGNORECASE)
    return text


def _human_broker_message(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    lower = text.lower()
    if "oauth_problem" in lower or "token_expired" in lower:
        return "Broker OAuth token expired; run the OAuth renewal assistant before broker sync."
    if "request token" in lower:
        return "Broker OAuth is at request-token stage; complete verifier exchange before broker sync."
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\b[a-z]+(?:_[a-z0-9]+){1,}\b", lambda m: m.group(0).replace("_", " ").capitalize(), text)
    return _short_copy(text or "Broker readiness needs attention.", limit=140)


def _relative_path(path: str) -> str:
    marker = "projects/alphahunter/"
    if marker in path:
        return marker + path.split(marker, 1)[1]
    return path


def _short_copy(value: Any, limit: int = 90) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "..."
