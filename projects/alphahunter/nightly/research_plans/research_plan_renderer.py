"""Render and write research plan card outputs."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, RESEARCH_PLANS_NAME, brand_metadata, brand_text
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.reporting.copy_labels import humanize_flag, humanize_signal

from ..config import resolve_path
from .plan_math_validator import render_quality_markdown, render_validation_markdown
from .research_setup_quality import render_research_setup_quality_markdown


DISCLAIMER = (
    "These research plan levels are generated from local Qavorel data for research workflow support only. "
    "Technical targets and invalidation levels are not guarantees and do not create transactions or connect to brokers. "
    "Manual review is required before any investment decision."
)


def write_research_plan_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    paths = {
        "research_plans_json": resolve_path(output.get("research_plans_json", "projects/alphahunter/output/nightly/research_plans/latest_research_plans.json")),
        "research_plans_html": resolve_path(output.get("research_plans_html", "projects/alphahunter/output/nightly/research_plans/latest_research_plans.html")),
        "research_plans_md": resolve_path(output.get("research_plans_md", "projects/alphahunter/output/nightly/research_plans/latest_research_plans.md")),
        "research_plan_summary_json": resolve_path(output.get("research_plan_summary_json", "projects/alphahunter/output/nightly/research_plans/latest_research_plan_summary.json")),
        "research_plan_validation_json": resolve_path(output.get("research_plan_validation_json", "projects/alphahunter/output/nightly/research_plans/research_plan_validation.json")),
        "research_plan_validation_html": resolve_path(output.get("research_plan_validation_html", "projects/alphahunter/output/nightly/research_plans/research_plan_validation.html")),
        "research_plan_validation_md": resolve_path(output.get("research_plan_validation_md", "projects/alphahunter/output/nightly/research_plans/research_plan_validation.md")),
        "research_plan_quality_json": resolve_path(output.get("research_plan_quality_json", "projects/alphahunter/output/nightly/research_plans/research_plan_quality.json")),
        "research_plan_quality_html": resolve_path(output.get("research_plan_quality_html", "projects/alphahunter/output/nightly/research_plans/research_plan_quality.html")),
        "research_plan_quality_md": resolve_path(output.get("research_plan_quality_md", "projects/alphahunter/output/nightly/research_plans/research_plan_quality.md")),
        "research_setup_quality_json": resolve_path(output.get("research_setup_quality_json", "projects/alphahunter/output/nightly/research_plans/research_setup_quality.json")),
        "research_setup_quality_html": resolve_path(output.get("research_setup_quality_html", "projects/alphahunter/output/nightly/research_plans/research_setup_quality.html")),
        "research_setup_quality_md": resolve_path(output.get("research_setup_quality_md", "projects/alphahunter/output/nightly/research_plans/research_setup_quality.md")),
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    history_path = paths["research_plans_json"].parent / "history" / f"{_date(payload.get('generated_at'))}_research_plans.json"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    output_paths = {key: str(path) for key, path in paths.items()}
    output_paths["research_plan_history_json"] = str(history_path)
    payload.update({key: value for key, value in brand_metadata().items() if key not in payload})
    payload["output_paths"] = output_paths
    payload.setdefault("summary", {})["output_paths"] = output_paths
    paths["research_plans_json"].write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["research_plan_summary_json"].write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    research_markdown = render_research_plan_markdown(payload)
    paths["research_plans_html"].write_text(_text_report_to_html(research_markdown, RESEARCH_PLANS_NAME), encoding="utf-8")
    paths["research_plans_md"].write_text(research_markdown, encoding="utf-8")
    paths["research_plan_validation_json"].write_text(json.dumps(payload.get("validation", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    validation_markdown = render_validation_markdown(payload.get("validation", {}))
    paths["research_plan_validation_html"].write_text(_text_report_to_html(validation_markdown, "Qavorel Research Plan Validation"), encoding="utf-8")
    paths["research_plan_validation_md"].write_text(validation_markdown, encoding="utf-8")
    paths["research_plan_quality_json"].write_text(json.dumps(payload.get("quality", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    quality_markdown = render_quality_markdown(payload.get("quality", {}))
    paths["research_plan_quality_html"].write_text(_text_report_to_html(quality_markdown, "Qavorel Research Plan Quality"), encoding="utf-8")
    paths["research_plan_quality_md"].write_text(quality_markdown, encoding="utf-8")
    paths["research_setup_quality_json"].write_text(json.dumps(payload.get("research_setup_quality", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    setup_quality_markdown = render_research_setup_quality_markdown(payload.get("research_setup_quality", {}))
    paths["research_setup_quality_html"].write_text(_text_report_to_html(setup_quality_markdown, "Qavorel Research Setup Quality"), encoding="utf-8")
    paths["research_setup_quality_md"].write_text(setup_quality_markdown, encoding="utf-8")
    history_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output_paths


def _text_report_to_html(text: str, title: str) -> str:
    text = brand_text(text)
    title = brand_text(title)
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{escape(title)}</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}.brand-header{text-align:center;border-bottom:1px solid #e5e7eb;margin-bottom:18px;padding-bottom:16px}.brand-header img{max-width:340px;width:70%;height:auto}pre{white-space:pre-wrap;line-height:1.45}</style>"
        "</head><body><main>"
        f"<div class=\"brand-header\">{data_uri_img_tag('horizontal_logo', width=340)}<h1>{escape(title)}</h1><p>{escape(PRODUCT_BRAND)} · Market intelligence. Setup discipline. Trade readiness.</p></div><pre>{escape(text)}</pre>"
        "</main></body></html>"
    )


def render_research_plan_markdown(payload: dict[str, Any]) -> str:
    summary = payload.get("summary", {})
    cards = payload.get("cards", [])
    lines = [
        f"# {RESEARCH_PLANS_NAME}",
        "",
        "## Research Plan Summary",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Mode: {summary.get('mode')}",
        f"- Plans generated: {summary.get('plans_generated', 0)}",
        f"- Plans unavailable: {summary.get('plans_unavailable', 0)}",
        f"- Stale plans: {summary.get('stale_plans', 0)}",
        f"- Risk-only cards: {summary.get('risk_only_cards', 0)}",
        f"- Provider calls made: {summary.get('provider_calls_made', 0)}",
        f"- FMP calls made: {summary.get('fmp_calls_made', 0)}",
        "",
        "## Quick Reference",
        "",
    ]
    generated = [card for card in cards if card.get("plan_status") == "generated"]
    if not generated:
        lines.append("- No generated plans were available.")
    else:
        lines.append("| # | Ticker | Signal | Setup | Plan Status | ATR | Volume | Relative Strength | Current R/R | Entry R/R | Caution |")
        lines.append("| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for index, card in enumerate(generated[:25], start=1):
            actionability = card.get("plan_actionability_label") or card.get("plan_status_detail") or "Plan Unavailable"
            lines.append(
                f"| {index} | {card.get('ticker')} | {humanize_signal(card.get('signal'))} | {card.get('setup_type')} | {actionability} | "
                f"{card.get('atr_check_label', 'Unknown')} | {card.get('volume_confirmation_label', 'Unknown')} | {card.get('relative_strength_label', 'Unknown')} | "
                f"{card.get('current_price_rr_label', 'Unknown')} | {card.get('entry_zone_rr_label', 'Unknown')} | {_bullet(card.get('caution_bullets') or card.get('main_risk_bullets'))} |"
            )
    for title, predicate in [
        ("Buy Plans", lambda card: card.get("signal") in {"STRONG_BUY", "BUY"} and card.get("plan_status") == "generated"),
        ("Watch Plans", lambda card: card.get("signal") == "WATCH" and card.get("plan_status") == "generated"),
        ("Sell Review Plans", lambda card: card.get("signal") == "SELL_REVIEW" and card.get("plan_status") == "generated"),
        ("Needs Review Plans", lambda card: card.get("signal") == "NEEDS_REVIEW" and card.get("plan_status") == "generated"),
        ("Risk-Only Cards", lambda card: card.get("plan_status") == "risk_only"),
        ("Plans Unavailable", lambda card: card.get("plan_status") in {"unavailable", "stale", "data_blocked"}),
    ]:
        _extend_card_section(lines, title, [card for card in cards if predicate(card)])
    lines.extend(
        [
            "",
            "## Methodology",
            "",
            "- Entry zones use local OHLCV, ATR, support, resistance, and setup type.",
            "- Technical targets use R multiples and nearby resistance when available.",
            "- Invalidation levels use support plus an ATR buffer.",
            "- Reward/risk uses the planned entry zone, not current price.",
            "- Deep pullback plans may show targets below current price.",
            "- Plans require fresh price validation before use.",
            "- Sell Review cards use recovery and deterioration review levels instead of downside price objectives.",
            "- Invalidation is a research threshold, not an order.",
            "",
            "## Validation Diagnostics",
            "",
            f"- Validation status: {payload.get('validation', {}).get('validation_status', 'unknown')}",
            f"- Invalid plans: {payload.get('validation', {}).get('invalid_count', 0)}",
            f"- Valid with warnings: {payload.get('validation', {}).get('valid_with_warnings_count', 0)}",
            "",
            "## Data Freshness Warnings",
            "",
        ]
    )
    warnings = payload.get("warnings", [])
    if warnings:
        lines.extend(f"- {warning}" for warning in warnings[:50])
    else:
        lines.append("- None.")
    lines.extend(["", "## No Provider Calls Confirmation", "", f"- Provider calls made: {summary.get('provider_calls_made', 0)}", f"- FMP calls made: {summary.get('fmp_calls_made', 0)}", f"- Local-only mode: {summary.get('local_only_mode', True)}", "", "## Disclaimer", "", DISCLAIMER, ""])
    return brand_text("\n".join(lines))


def _extend_card_section(lines: list[str], title: str, cards: list[dict[str, Any]]) -> None:
    lines.extend(["", f"## {title}", ""])
    if not cards:
        lines.append("- None.")
        return
    for index, card in enumerate(cards[:25], start=1):
        is_review = str(card.get("signal") or "").upper() == "SELL_REVIEW" or card.get("plan_status_detail") == "Risk Review Only"
        lines.extend(
            [
                f"### Research Setup {index:02d} - {card.get('setup_type') or 'Research Setup'}",
                "",
                f"**{card.get('ticker')} - {card.get('company_name') or card.get('ticker')}**",
                "",
                f"- Signal: {humanize_signal(card.get('signal'))}",
                f"- Plan Status: {card.get('plan_actionability_label') or card.get('plan_status_detail') or 'Plan Unavailable'}",
                f"- Setup Type: {card.get('setup_type') or 'n/a'}",
                f"- Setup Family: {card.get('setup_family') or 'n/a'}",
                f"- Current Price: {_money(card.get('current_price'))}",
                f"- Time Horizon: {card.get('time_horizon')}",
                "",
                "#### Research Plan",
            ]
        )
        if is_review:
            lines.extend(
                [
                    f"- Recovery Trigger: {_money(card.get('recovery_trigger'))}",
                    f"- Deterioration Trigger: {_money(card.get('deterioration_trigger'))}",
                    f"- Downside Watch Level: {_money(card.get('downside_watch_level'))}",
                    f"- Main Risk: {_bullet(card.get('main_risk_bullets'))}",
                ]
            )
        else:
            lines.extend(
                [
                    f"- Ideal Entry Zone: {_zone(card)}",
                    f"- Trigger Price: {_money(card.get('trigger_price'))}",
                    f"- Target 1: {_money(card.get('target_1'))}",
                    f"- Target 2: {_money(card.get('target_2'))}",
                    f"- Stretch Target: {_money(card.get('stretch_target'))}",
                    f"- Invalidation Level: {_money(card.get('invalidation_level'))}",
                    f"- Risk per Share: {_money(card.get('risk_per_share'))}",
                    f"- Reward/Risk to Target 2: {_rr(card.get('reward_risk_target_2'))}",
                    f"- Current Price R/R to Target 2: {_rr(card.get('rr_from_current_price_to_target_2'))}",
                    f"- Entry Zone R/R: {card.get('entry_zone_rr_label', 'Unknown')}",
                ]
            )
        if card.get("plan_geometry_note"):
            lines.append(f"- Note: {card.get('plan_geometry_note')}")
        lines.extend(["", "#### Setup Snapshot"])
        lines.extend(f"- {item}" for item in [
            f"Setup type: {card.get('setup_type') or 'n/a'}.",
            f"Actionability: {card.get('plan_actionability_label') or card.get('plan_status_detail') or 'n/a'}.",
            f"ATR check: {card.get('atr_check_label', 'Unknown')}.",
            f"Volume confirmation: {card.get('volume_confirmation_label', 'Unknown')}.",
            f"Relative strength: {card.get('relative_strength_label', 'Unknown')}.",
        ])
        lines.extend(["", "#### Trend Support"])
        lines.extend(f"- {item}" for item in card.get("trend_support_bullets", [])[:5])
        lines.extend(["", "#### Entry Support"])
        lines.extend(f"- {item}" for item in card.get("entry_support_bullets", [])[:5])
        lines.extend(["", "#### Confirmation"])
        lines.extend(f"- {item}" for item in card.get("confirmation_bullets", [])[:6])
        lines.extend(["", "#### Reward/Risk"])
        lines.extend(f"- {item}" for item in card.get("reward_risk_bullets", [])[:6])
        lines.extend(["", "#### Risk"])
        lines.extend(f"- {humanize_flag(item)}" for item in card.get("risk_bullets", [])[:6])
        lines.extend(["", "#### The Thesis"])
        lines.extend(f"- {item}" for item in card.get("thesis_bullets", [])[:5])
        lines.extend(["", "#### Technical Readout"])
        lines.extend(f"- {item}" for item in card.get("technical_readout_bullets", [])[:6])
        lines.extend(["", "#### Caution"])
        lines.extend(f"- {humanize_flag(item)}" for item in (card.get("caution_bullets") or card.get("main_risk_bullets") or [])[:5])
        lines.extend(["", "#### Research Invalidation"])
        lines.extend(f"- {item}" for item in card.get("research_invalidation_bullets", [])[:5])
        lines.extend(["", "#### Next Checks"])
        lines.extend(f"- {item}" for item in card.get("next_check_bullets", [])[:6])
        if card.get("warnings"):
            lines.extend(["", "Warnings:"])
            lines.extend(f"- {item}" for item in card.get("warnings", [])[:5])
        if card.get("errors"):
            lines.extend(["", "Unavailable Reason:"])
            lines.extend(f"- {item}" for item in card.get("errors", [])[:5])
        lines.append("")


def _zone(card: dict[str, Any]) -> str:
    low = _money(card.get("ideal_entry_low"))
    high = _money(card.get("ideal_entry_high"))
    return "n/a" if low == "n/a" or high == "n/a" else f"{low} - {high}"


def _money(value: Any) -> str:
    try:
        if value is None or value == "":
            return "n/a"
        return f"${float(value):.2f}"
    except (TypeError, ValueError):
        return "n/a"


def _rr(value: Any) -> str:
    try:
        if value is None or value == "":
            return "n/a"
        return f"{float(value):.2f}R"
    except (TypeError, ValueError):
        return "n/a"


def _bullet(values: Any) -> str:
    if isinstance(values, list) and values:
        return str(values[0])
    return "n/a"


def _date(value: Any) -> str:
    text = str(value or "")
    if len(text) >= 10:
        return text[:10]
    return datetime.now(timezone.utc).date().isoformat()
