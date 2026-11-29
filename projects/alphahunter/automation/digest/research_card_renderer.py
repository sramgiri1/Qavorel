"""Shared Qavorel research card renderer."""

from __future__ import annotations

from html import escape
import re
from typing import Any

from projects.alphahunter.reporting.copy_labels import humanize_signal

from .research_card_types import QavorelResearchCard


def research_card_from_sp500_setup(item: dict[str, Any]) -> QavorelResearchCard:
    signal = str(item.get("signal") or "")
    plan_status = str(item.get("plan_status") or "Plan Unavailable")
    reward_risk = str(item.get("reward_risk") or "")
    card = QavorelResearchCard(
        card_kind="sp500_setup",
        rank=_int(item.get("rank")),
        ticker=str(item.get("ticker") or ""),
        company_name=str(item.get("company_name") or ""),
        sector=str(item.get("sector") or "Unknown"),
        industry=str(item.get("industry") or ""),
        signal=signal,
        setup_type=str(item.get("setup_type") or "Research Setup"),
        setup_stage=str(item.get("setup_stage") or ""),
        plan_status=plan_status,
        current_price=item.get("current_price"),
        ideal_entry_low=item.get("ideal_entry_low"),
        ideal_entry_high=item.get("ideal_entry_high"),
        entry_zone=str(item.get("entry_zone") or ""),
        trigger_price=item.get("trigger_price"),
        target_1=item.get("target_1"),
        target_2=item.get("target_2"),
        invalidation_level=item.get("invalidation") or item.get("invalidation_level"),
        reward_risk_from_entry=item.get("reward_risk_from_entry") or reward_risk,
        reward_risk_from_current=item.get("rr_from_current_price_to_target_2"),
        reward_risk=reward_risk,
        time_horizon=str(item.get("time_horizon") or "Manual timing review"),
        activation_trigger=str(item.get("activation_trigger") or ""),
        activation_trigger_bullets=_list(item.get("activation_trigger_bullets")),
        atr_check=str(item.get("atr_check") or ""),
        volume_confirmation=str(item.get("volume_confirmation") or ""),
        relative_strength=str(item.get("relative_strength") or ""),
        setup_quality=_setup_quality_text(item),
        setup_quality_score=item.get("setup_quality_score"),
        setup_quality_band=str(item.get("setup_quality_band") or ""),
        event_risk=_news_event_risk_text(item),
        data_freshness=_news_data_freshness_text(item, fallback=str(item.get("price_freshness") or item.get("data_freshness") or "Saved local data")),
        price_vs_entry_bullets=_list(item.get("price_vs_entry_bullets")) or _price_vs_entry_fallback(item),
        reward_risk_bullets=_list(item.get("reward_risk_bullets")) or _sp500_reward_risk_bullets(item),
        setup_quality_bullets=_list(item.get("setup_quality_bullets")) or _setup_quality_fallback(item),
        why_selected_bullets=_list(item.get("top5_selection_bullets") or item.get("selection_reason")) or ["Complete research plan available in saved outputs."],
        thesis_bullets=_list(item.get("thesis_bullets")) or ["Setup passed the saved-output completeness gate."],
        watch_first_bullets=_list(item.get("why_watch_not_buy_bullets")) or _watch_not_buy_fallback(signal),
        review_signal_bullets=_list(item.get("review_signals")),
        caution_bullets=_list(item.get("caution_bullets") or item.get("main_caveat")) or ["Confirm latest price before using this research plan."],
        event_risk_bullets=_news_bullets(item) or _list(item.get("event_risk_bullets")) or [_news_event_risk_text(item)],
        data_freshness_bullets=_list(item.get("data_freshness_bullets")) or _news_freshness_bullets(item) or _data_freshness_fallback(item),
        next_check_bullets=_list(item.get("next_check_bullets")) or ["Confirm latest price.", "Review risk context.", "Use attached reports for full detail."],
    )
    return card


def research_card_from_emerging_leader(item: dict[str, Any]) -> QavorelResearchCard:
    card = QavorelResearchCard(
        card_kind="emerging_leader",
        rank=_int(item.get("rank")),
        ticker=str(item.get("ticker") or ""),
        company_name=str(item.get("company_name") or ""),
        sector=str(item.get("sector") or "Unknown"),
        industry=str(item.get("industry") or ""),
        theme=str(item.get("theme") or "Unknown / Other"),
        signal=str(item.get("signal") or "Watch"),
        setup_type=str(item.get("setup_type") or "Pre-Breakout Base"),
        setup_stage=str(item.get("pre_breakout_stage") or item.get("setup_stage") or "Watch only"),
        plan_status=str(item.get("plan_status") or "Watch-First"),
        current_price=item.get("current_price"),
        breakout_level=item.get("breakout_level"),
        distance_to_breakout_pct=item.get("distance_to_breakout_pct"),
        ideal_entry_low=item.get("ideal_entry_low"),
        ideal_entry_high=item.get("ideal_entry_high"),
        entry_zone=str(item.get("entry_zone") or ""),
        trigger_price=item.get("trigger_price"),
        target_1=item.get("target_1"),
        target_2=item.get("target_2"),
        stretch_target=item.get("stretch_target"),
        invalidation_level=item.get("invalidation_level") or item.get("invalidation"),
        reward_risk_from_entry=item.get("reward_risk_from_entry") or item.get("reward_risk"),
        reward_risk_from_current=item.get("reward_risk_from_current"),
        reward_risk=str(item.get("reward_risk") or ""),
        time_horizon=str(item.get("time_horizon") or "Manual timing review"),
        activation_trigger=str(item.get("activation_trigger") or ""),
        activation_trigger_bullets=_list(item.get("activation_trigger_bullets")),
        atr_check=str(item.get("atr_check") or ""),
        volume_confirmation=str(item.get("volume_confirmation") or ""),
        accumulation_label=str(item.get("accumulation_label") or ""),
        relative_strength=str(item.get("relative_strength") or ""),
        setup_quality=_emerging_quality_text(item),
        setup_quality_score=item.get("setup_quality_score") or item.get("emerging_score"),
        setup_quality_band=str(item.get("setup_quality_band") or ""),
        event_risk=_news_event_risk_text(item),
        data_freshness=_news_data_freshness_text(item, fallback=str(item.get("data_freshness") or "Saved local data")),
        price_vs_breakout_bullets=_list(item.get("price_vs_breakout_bullets")) or _price_vs_breakout_fallback(item),
        reward_risk_bullets=_list(item.get("reward_risk_bullets")) or _emerging_reward_risk_bullets(item),
        setup_quality_bullets=_list(item.get("setup_quality_bullets")) or _emerging_quality_bullets(item),
        why_selected_bullets=_list(item.get("why_emerging_bullets")) or ["Pre-breakout evidence surfaced in saved local outputs."],
        thesis_bullets=_list(item.get("thesis_bullets")) or ["Candidate is watch-first until breakout or entry criteria confirm."],
        watch_first_bullets=_list(item.get("watch_first_bullets")) or _watch_first_fallback(item),
        review_signal_bullets=_list(item.get("review_signals")),
        caution_bullets=_list(item.get("caution_bullets")) or ["Setup has not triggered yet.", "Confirm latest price before using levels."],
        event_risk_bullets=_news_bullets(item) or _list(item.get("event_risk_bullets")) or [_news_event_risk_text(item)],
        data_freshness_bullets=_list(item.get("data_freshness_bullets")) or _news_freshness_bullets(item) or [f"Source data: {item.get('data_freshness') or 'saved local data'}."],
        next_check_bullets=_list(item.get("next_check_bullets")) or ["Watch breakout level.", "Check volume confirmation.", "Review risk before treating as active."],
    )
    return card


def render_research_card_email_html(card: QavorelResearchCard) -> str:
    return _render_card(card, compact=True)


def render_research_card_static_html(card: QavorelResearchCard) -> str:
    return _render_card(card, compact=False)


def render_research_card_metric_panel(card: QavorelResearchCard, *, compact: bool = False) -> str:
    rows = _metric_rows(card, compact=compact)
    wrapper_style = "display:grid;grid-template-columns:repeat(auto-fit,minmax(132px,1fr));gap:6px;margin-top:8px" if compact else "display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-top:10px;"
    metric_style = "background:#0f172a;color:#fff;border-radius:8px;padding:8px" if compact else "background:#0f172a;color:#ffffff;border-radius:8px;padding:10px;min-height:48px;"
    label_style = "display:block;color:#cbd5e1;font-size:11px" if compact else "display:block;color:#cbd5e1;font-size:12px;line-height:1.25;"
    value_style = "display:block;margin-top:3px;font-size:12px;line-height:1.25" if compact else "display:block;margin-top:4px;font-size:13px;line-height:1.25;"
    metric_open = '<div style="' if compact else '<div class="metric" style="'
    cells = "".join(
        f'{metric_open}{metric_style}">'
        f'<span style="{label_style}">{escape(label)}</span>'
        f'<strong style="{value_style}">{escape(value)}</strong>'
        "</div>"
        for label, value in rows
    )
    return (
        f'<div class="plan qavorel-metric-panel" style="{wrapper_style}">'
        + cells
        + "</div>"
    )


def render_research_card_plain_text(card: QavorelResearchCard) -> str:
    lines = [
        _title(card),
        f"{card.ticker} - {card.company_name}".strip(" -"),
        f"Sector: {card.sector}",
        "Plan Snapshot:",
    ]
    for label, value in _metric_rows(card):
        lines.append(f"- {label}: {value}")
    for title, bullets in _section_specs(card, compact=True):
        lines.append(f"{title}:")
        lines.extend(f"- {bullet}" for bullet in bullets)
    return "\n".join(lines)


def _render_card(card: QavorelResearchCard, *, compact: bool) -> str:
    title = _title(card)
    subtitle = _subtitle(card)
    section_html = "".join(_section_html(title, bullets, compact=compact) for title, bullets in _section_specs(card, compact=compact))
    important = _important_notice(card)
    article_style = "border:1px solid #e5e7eb;border-radius:10px;padding:12px;margin:10px 0;background:#fbfdff" if compact else "border:1px solid #e5e7eb;border-radius:12px;padding:14px;margin:12px 0;background:#fbfdff;"
    kicker_style = "font-size:12px;font-weight:800;color:#2563eb;text-transform:uppercase" if compact else "font-size:13px;font-weight:800;color:#2563eb;text-transform:uppercase;letter-spacing:.05em;"
    name_style = "font-size:19px;font-weight:800;color:#111827;margin-top:4px" if compact else "font-size:22px;font-weight:800;color:#111827;margin-top:5px;"
    meta_style = "font-size:12px;color:#64748b;margin-top:4px" if compact else "font-size:13px;color:#64748b;margin-top:4px;"
    return (
        '<article class="card qavorel-research-card" data-research-card-kind="'
        + escape(card.card_kind)
        + f'" style="{article_style}">'
        f'<div style="{kicker_style}">{escape(title)}</div>'
        f'<div style="{name_style}">{escape(card.ticker)} '
        f'<span style="font-size:14px;color:#64748b;font-weight:700;">{escape(card.company_name)}</span></div>'
        f'<div style="{meta_style}">{escape(subtitle)}</div>'
        f"{important}"
        '<div style="font-weight:800;color:#0f172a;margin-top:10px">Plan Snapshot</div>'
        f"{render_research_card_metric_panel(card, compact=compact)}"
        f"{section_html}"
        "</article>"
    )


def _section_specs(card: QavorelResearchCard, *, compact: bool) -> list[tuple[str, list[str]]]:
    price_title = "Price vs Breakout / Entry" if card.card_kind == "emerging_leader" else "Price vs Entry"
    selection_title = "Why This Surfaced" if card.card_kind == "emerging_leader" else "Why This Made Top 5"
    watch_title = "Why Watch-First" if card.card_kind == "emerging_leader" else "Why Watch, Not Buy"
    price_bullets = card.price_vs_breakout_bullets if card.card_kind == "emerging_leader" else card.price_vs_entry_bullets
    sections = [
        (price_title, price_bullets),
        ("Activation Trigger", _list(card.activation_trigger_bullets) or _list(card.activation_trigger)),
        ("Reward/Risk", card.reward_risk_bullets),
        ("Setup Quality", card.setup_quality_bullets),
        (selection_title, card.why_selected_bullets),
        ("The Thesis", card.thesis_bullets),
        (watch_title, card.watch_first_bullets),
        ("Review Signals", card.review_signal_bullets),
        ("Caution", card.caution_bullets),
        ("Event Risk", card.event_risk_bullets or [card.event_risk]),
        ("Data Freshness", card.data_freshness_bullets or [card.data_freshness]),
        ("Next Checks", card.next_check_bullets),
    ]
    limit = 1 if compact else 6
    output: list[tuple[str, list[str]]] = []
    for title, bullets in sections:
        clean = _list(bullets)[:limit]
        if not clean:
            clean = [_fallback_for_section(title)]
        output.append((title, clean))
    return output


def _section_html(title: str, bullets: list[str], *, compact: bool) -> str:
    limit = 1 if compact else 6
    title_style = "font-weight:800;margin-top:8px" if compact else "font-size:15px;font-weight:800;color:#0f172a;margin-top:12px;"
    return (
        f'<div style="{title_style}">{escape(title)}</div>'
        + _bullets(bullets[:limit], compact=compact)
    )


def _metric_rows(card: QavorelResearchCard, *, compact: bool = False) -> list[tuple[str, str]]:
    rows = [("Current Price", _money(card.current_price))]
    if card.card_kind == "emerging_leader":
        rows.extend(
            [
                ("Stage", _safe(card.setup_stage)),
                ("Breakout Level", _money(card.breakout_level)),
                ("Distance to Breakout", _pct(card.distance_to_breakout_pct)),
            ]
        )
    else:
        rows.append(("Plan Status", _safe(card.plan_status)))
    rows.extend(
        [
            ("Entry Zone", _entry_zone(card)),
            ("Trigger Price", _money(card.trigger_price)),
            ("Target 1", _money(card.target_1)),
            ("Target 2", _money(card.target_2)),
        ]
    )
    if _present(card.stretch_target):
        rows.append(("Stretch Target", _money(card.stretch_target)))
    rows.extend(
        [
            ("Invalidation", _money(card.invalidation_level)),
            ("Reward/Risk", _safe(card.reward_risk or card.reward_risk_from_entry)),
            ("Time Horizon", _safe(card.time_horizon)),
            ("Activation Trigger", _safe(card.activation_trigger)),
            ("ATR Check", _safe(card.atr_check)),
            ("Volume / Accumulation" if card.card_kind == "emerging_leader" else "Volume Confirmation", _safe(card.accumulation_label or card.volume_confirmation)),
            ("Relative Strength", _safe(card.relative_strength)),
            ("Setup Quality", _safe(card.setup_quality)),
            ("Event Risk", _safe(card.event_risk)),
            ("Data Freshness", _safe(card.data_freshness)),
        ]
    )
    if compact:
        keep = {
            "Current Price",
            "Stage",
            "Plan Status",
            "Breakout Level",
            "Distance to Breakout",
            "Entry Zone",
            "Trigger Price",
            "Target 1",
            "Target 2",
            "Invalidation",
            "Reward/Risk",
            "Time Horizon",
            "ATR Check",
            "Volume / Accumulation",
            "Volume Confirmation",
            "Relative Strength",
            "Setup Quality",
        }
        rows = [(label, value) for label, value in rows if label in keep]
        if card.card_kind != "emerging_leader":
            rows = [(label, value) for label, value in rows if label != "Trigger Price"]
    return [(label, value) for label, value in rows if value]


def _title(card: QavorelResearchCard) -> str:
    rank = f"{card.rank or 0:02d}"
    if card.card_kind == "emerging_leader":
        return f"Emerging Leader {rank} - {card.setup_type or 'Pre-Breakout Base'}"
    if card.card_kind == "market_setup":
        return f"Market Setup {rank} - {card.setup_type or 'Research Setup'}"
    if card.card_kind == "broker_preview":
        return f"Broker Preview {rank} - {card.setup_type or 'Limit Preview'}"
    return f"S&P 500 Setup {rank} - {card.setup_type or 'Research Setup'}"


def _subtitle(card: QavorelResearchCard) -> str:
    parts = []
    if card.card_kind == "emerging_leader":
        parts.extend([f"Theme: {card.theme or 'Unknown / Other'}", f"Sector: {card.sector}", f"Stage: {card.setup_stage or 'Watch only'}"])
    else:
        parts.extend([f"Sector: {card.sector}", f"Signal: {humanize_signal(card.signal)}", f"Plan Status: {card.plan_status or 'Plan Unavailable'}"])
    return " • ".join(part for part in parts if part)


def _important_notice(card: QavorelResearchCard) -> str:
    bullets: list[str] = []
    if card.plan_status == "Wait for Deep Pullback":
        bullets.extend(["This is not an active setup.", "Current price is above the preferred entry zone.", "Wait for price to reset before using the plan."])
    if _number(card.target_1) is not None and _number(card.current_price) is not None and (_number(card.target_1) or 0) < (_number(card.current_price) or 0):
        bullets.append("Targets are measured from the planned entry zone, not from current price.")
    if not bullets:
        return ""
    return (
        '<div style="border-left:4px solid #b45309;background:#fffbeb;color:#92400e;padding:10px 12px;border-radius:8px;margin-top:10px;">'
        "<strong>Important</strong>"
        + _bullets(bullets)
        + "</div>"
    )


def _bullets(values: list[Any], *, compact: bool = False) -> str:
    clean = _list(values)
    if not clean:
        clean = ["No additional saved-output detail is available."]
    if compact:
        return "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in clean) + "</ul>"
    style = "margin:4px 0 0;padding-left:17px;line-height:1.35;color:#374151" if compact else "margin:6px 0 0;padding-left:18px;line-height:1.45;color:#374151;"
    return f'<ul style="{style}">' + "".join(f"<li>{escape(item)}</li>" for item in clean) + "</ul>"


def _sp500_reward_risk_bullets(item: dict[str, Any]) -> list[str]:
    return [
        f"From entry zone: {item.get('entry_zone_rr_label') or 'Unknown'}, {item.get('reward_risk') or 'unavailable'}.",
        f"From current price: {item.get('current_price_rr_label') or 'Unknown'}, {_rr(item.get('rr_from_current_price_to_target_2'))}.",
        _best_plan_text(str(item.get("plan_status") or "")),
    ]


def _emerging_reward_risk_bullets(item: dict[str, Any]) -> list[str]:
    return [
        f"From entry zone: {item.get('reward_risk') or item.get('reward_risk_from_entry') or 'unavailable'}.",
        f"From current price: {_rr(item.get('reward_risk_from_current'))}.",
        "Best plan: treat as watch-first until breakout or entry criteria confirm.",
    ]


def _price_vs_entry_fallback(item: dict[str, Any]) -> list[str]:
    status = str(item.get("plan_status") or "Plan Unavailable")
    current = _money(item.get("current_price"))
    entry = str(item.get("entry_zone") or "the saved entry zone")
    if "Pullback" in status:
        return [f"Current price is above {entry}.", "Reward/risk improves if price resets into the planned zone."]
    if "Breakout" in status:
        return [f"Current price is below the trigger area near {entry}.", "Wait for breakout confirmation before treating the setup as active."]
    return [f"Current price is {current}.", f"Compare it with the preferred entry zone: {entry}."]


def _price_vs_breakout_fallback(item: dict[str, Any]) -> list[str]:
    distance = _pct(item.get("distance_to_breakout_pct"))
    breakout = _money(item.get("breakout_level"))
    current = _money(item.get("current_price"))
    return [
        f"Current price is {current}; breakout level is {breakout}.",
        f"Distance to breakout is {distance}; this remains watch-first until trigger confirmation.",
    ]


def _setup_quality_fallback(item: dict[str, Any]) -> list[str]:
    return [
        f"ATR check: {item.get('atr_check') or 'unavailable'}.",
        f"Volume confirmation: {item.get('volume_confirmation') or 'unavailable'}.",
        f"Relative strength: {item.get('relative_strength') or 'unavailable'}.",
    ]


def _emerging_quality_bullets(item: dict[str, Any]) -> list[str]:
    return [
        f"ATR check: {item.get('atr_check') or 'unavailable'}.",
        f"Base quality: {item.get('base_quality_score') or 'unavailable'}/100.",
        f"Volume / accumulation: {item.get('accumulation_label') or item.get('volume_confirmation') or 'unavailable'}.",
        f"Relative strength: {item.get('relative_strength') or 'unavailable'}.",
    ]


def _watch_not_buy_fallback(signal: str) -> list[str]:
    if signal.upper() == "WATCH" or not signal:
        return ["Directional evidence is constructive but not decisive.", "Manual confirmation is still required."]
    return ["Manual review is required before any investment decision."]


def _watch_first_fallback(item: dict[str, Any]) -> list[str]:
    return [
        "Emerging Leaders are discovery candidates, not automatic trades.",
        "Wait for breakout, trigger, or entry-zone confirmation before treating the setup as active.",
    ]


def _data_freshness_fallback(item: dict[str, Any]) -> list[str]:
    bullets = []
    if item.get("price_freshness"):
        bullets.append(f"Price data: {item.get('price_freshness')}.")
    if item.get("plan_generated_at"):
        bullets.append(f"Plan generated: {item.get('plan_generated_at')}.")
    bullets.append(f"Provider calls for plan: {item.get('provider_calls_made_for_plan', 0)}.")
    return bullets


def _entry_zone(card: QavorelResearchCard) -> str:
    if card.entry_zone:
        return _safe(card.entry_zone)
    low = _money(card.ideal_entry_low)
    high = _money(card.ideal_entry_high)
    if low != "Unavailable in saved output" and high != "Unavailable in saved output":
        return f"{low} - {high}"
    return "Unavailable in saved output"


def _setup_quality_text(item: dict[str, Any]) -> str:
    text = str(item.get("setup_quality") or "").strip()
    if text:
        return text
    band = str(item.get("setup_quality_band") or "").strip()
    score = item.get("setup_quality_score")
    if score not in {None, ""}:
        return f"{band} {score}/100".strip()
    return "Setup quality unavailable in saved output"


def _emerging_quality_text(item: dict[str, Any]) -> str:
    text = str(item.get("setup_quality") or "").strip()
    if text:
        return text
    score = item.get("setup_quality_score") or item.get("emerging_score")
    if score not in {None, ""}:
        return f"Emerging quality {_fmt_number(score)}/100"
    return "Setup quality unavailable in saved output"


def _best_plan_text(status: str) -> str:
    if "Pullback" in status:
        return "Best plan: wait for pullback."
    if "Breakout" in status:
        return "Best plan: wait for breakout confirmation."
    if "Retest" in status:
        return "Best plan: wait for retest confirmation."
    return "Best plan: validate current price before use."


def _fallback_for_section(title: str) -> str:
    if title == "Event Risk":
        return "Latest news unavailable; sandbox eligibility is blocked by default until catalyst gate is checked."
    if title == "Data Freshness":
        return "Saved local data used; confirm latest price before acting."
    return "No additional saved-output detail is available."


def _news_event_risk_text(item: dict[str, Any]) -> str:
    if item.get("latest_news_checked") is False or item.get("news_gate_status") in {"unavailable", "stale", "blocked"}:
        return f"{item.get('catalyst_risk_label') or 'News unavailable'}; sandbox impact: {item.get('sandbox_eligibility_impact') or 'sandbox blocked by default'}"
    if item.get("catalyst_risk_label"):
        return f"{item.get('catalyst_risk_label')} ({item.get('news_gate_status') or 'news gate checked'})"
    return str(item.get("event_risk_label") or item.get("event_risk") or "Latest news unavailable; sandbox blocked by default until catalyst gate is checked")


def _news_data_freshness_text(item: dict[str, Any], *, fallback: str) -> str:
    quote = _quote_data_freshness_text(item)
    if item.get("latest_news_checked"):
        return f"{fallback}; {quote}; latest news checked {item.get('latest_news_checked_at') or ''}".strip()
    return f"{fallback}; {quote}; latest news not checked"


def _quote_data_freshness_text(item: dict[str, Any]) -> str:
    provider = str(item.get("quote_provider") or item.get("price_provider") or "saved/local")
    status = str(item.get("quote_realtime_status") or item.get("quote_status") or "unknown")
    freshness = str(item.get("quote_freshness_status") or item.get("price_freshness") or "unknown")
    return f"quote provider {provider}; quote status {status}; price {freshness}"


def _news_bullets(item: dict[str, Any]) -> list[str]:
    checked = "yes" if item.get("latest_news_checked") else "no"
    risk = item.get("catalyst_risk_label") or "News Unavailable"
    gate = item.get("news_gate_status") or "unavailable"
    bullets = [f"Latest news checked: {checked}. Catalyst risk: {risk}. News gate: {gate}."]
    headline = item.get("latest_material_headline")
    if headline:
        bullets.append(f"Top headline: {_safe_source_text(headline)}")
    impact = item.get("sandbox_eligibility_impact")
    if impact:
        bullets.append(f"Sandbox eligibility impact: {impact}")
    return bullets


def _news_freshness_bullets(item: dict[str, Any]) -> list[str]:
    if item.get("latest_news_checked"):
        return [f"Latest news checked at {item.get('latest_news_checked_at') or 'unknown time'} with {item.get('news_provider_used') or 'provider/cache'}."]
    return ["Latest company news was not available; sandbox eligibility is blocked by default."]


def _money(value: Any) -> str:
    number = _number(value)
    return "Unavailable in saved output" if number is None else f"${number:.2f}"


def _pct(value: Any) -> str:
    number = _number(value)
    return "Unavailable in saved output" if number is None else f"{number:.1f}%"


def _rr(value: Any) -> str:
    number = _number(value)
    if number is None:
        text = str(value or "").strip()
        return text if text else "unavailable"
    return f"{number:.2f}R"


def _safe(value: Any) -> str:
    text = str(value or "").strip()
    return text if text and text.lower() != "n/a" else "Unavailable in saved output"


def _safe_source_text(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"\bstrong\s+buy\b", "positive rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bstrong\s+sell\b", "negative rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bbuy\b", "positive rating action", text, flags=re.IGNORECASE)
    text = re.sub(r"\bsell\b", "negative rating action", text, flags=re.IGNORECASE)
    return text


def _present(value: Any) -> bool:
    text = str(value or "").strip().lower()
    return bool(text and text not in {"n/a", "none", "unknown"})


def _list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, tuple):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def _number(value: Any) -> float | None:
    if isinstance(value, str) and value.endswith("R"):
        value = value[:-1]
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _fmt_number(value: Any) -> str:
    number = _number(value)
    if number is None:
        return str(value or "")
    return f"{number:.0f}"
