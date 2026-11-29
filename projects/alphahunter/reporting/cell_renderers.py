"""Small HTML/Markdown cell renderers for scannable reports."""

from __future__ import annotations

from html import escape
from typing import Any

from .copy_labels import humanize_flag
from .copy_simplifier import (
    caveats_to_bullets,
    confidence_detail_bullets,
    confidence_to_short_text,
    manual_checks_to_bullets,
    reason_to_bullets,
    review_reason_to_groups,
    risk_reason_to_bullets,
    summarize_reason,
    technical_reason_to_bullets,
)


def html_bullets(items: list[str], *, muted: bool = False, limit: int | None = None) -> str:
    rows = [item for item in items if item]
    if limit is not None:
        rows = rows[:limit]
    color = "#6b7280" if muted else "#374151"
    if not rows:
        return ""
    return '<ul style="margin:4px 0 0;padding-left:18px;line-height:1.45;color:%s;">%s</ul>' % (
        color,
        "".join(f"<li>{escape(item)}</li>" for item in rows),
    )


def html_details(summary: str, bullets: list[str]) -> str:
    if not bullets:
        return ""
    return (
        '<details style="margin-top:5px;">'
        f'<summary style="cursor:pointer;color:#2563eb;">{escape(summary)}</summary>'
        f"{html_bullets(bullets, muted=True)}"
        "</details>"
    )


def signal_reason_html(item: dict[str, Any]) -> str:
    summary = summarize_reason(item.get("signal_reason") or item.get("signal_change_reason"), item)
    reason_bullets = reason_to_bullets(item.get("signal_reason") or item.get("signal_change_reason"), item, max_items=4)
    confidence = item.get("confidence_explanation") if isinstance(item.get("confidence_explanation"), dict) else {}
    caveat_source = confidence.get("summary") or item.get("negative_drivers") or item.get("risk_flags") or item.get("missing_data")
    data_bullets = caveats_to_bullets(caveat_source, max_items=4)
    manual_bullets = manual_checks_to_bullets(item.get("manual_checks_required"), max_items=3)
    return (
        f'<div><strong>{escape(summary)}</strong></div>'
        + html_bullets(reason_bullets)
        + (f'<div style="font-size:12px;font-weight:700;margin-top:6px;color:#6b7280;">Data notes</div>{html_bullets(data_bullets, muted=True)}' if data_bullets else "")
        + (f'<div style="font-size:12px;font-weight:700;margin-top:6px;color:#6b7280;">Manual checks</div>{html_bullets(manual_bullets, muted=True)}' if manual_bullets else "")
    )


def confidence_html(confidence_context: Any, fallback: Any = None, *, details: bool = True) -> str:
    text = confidence_to_short_text(confidence_context, fallback)
    context = confidence_context if isinstance(confidence_context, dict) else {}
    lines = [f"<strong>{escape(text)}</strong>"]
    data_quality = context.get("data_quality_percent")
    reliability = context.get("signal_reliability_percent")
    if data_quality is not None:
        lines.append(f'<div class="muted">Data quality: {escape(_percent(data_quality))}</div>')
    if reliability is not None:
        lines.append(f'<div class="muted">Reliability: {escape(_percent(reliability))}</div>')
    if details:
        bullets = confidence_detail_bullets(context, max_items=4)
        if bullets:
            lines.append(html_details("Why confidence is medium", bullets))
    return "".join(lines)


def risk_cell_html(item: dict[str, Any]) -> str:
    summary, bullets = risk_reason_to_bullets(item.get("risk_flags") or item.get("negative_drivers"), item.get("main_reason") or item.get("signal_reason"))
    tags = item.get("risk_flags") or item.get("negative_drivers") or []
    return (
        f"<strong>{escape(summary)}</strong>"
        + html_bullets(bullets)
        + _muted_tags(tags)
    )


def review_cell_html(item: dict[str, Any]) -> str:
    groups = review_reason_to_groups(item)
    return (
        '<div style="font-weight:700;color:#374151;">Why now</div>'
        + html_bullets(groups["why"])
        + '<div style="font-weight:700;color:#6b7280;margin-top:6px;">Watch-outs</div>'
        + html_bullets(groups["watchouts"], muted=True)
        + '<div style="font-weight:700;color:#6b7280;margin-top:6px;">Next checks</div>'
        + html_bullets(groups["checks"], muted=True)
    )


def sector_context_html(item: dict[str, Any], *, include_news: bool = True) -> str:
    bullets = []
    if item.get("context_summary"):
        for part in str(item.get("context_summary")).split("·"):
            label = part.strip()
            if label and not label.upper() in {"BUY", "WATCH", "SELL_REVIEW", "NEEDS_REVIEW", "STRONG_BUY"}:
                bullets.append(_sentence_label(label))
    if include_news and item.get("news_status") and not any("news" in bullet.lower() for bullet in bullets):
        bullets.append(_sentence_label(str(item.get("news_status"))))
    if not bullets:
        bullets.append("Current sector candidate.")
    return html_bullets(bullets[:4])


def technical_cell_html(item: dict[str, Any]) -> str:
    summary = str(item.get("technical_confirmation_label") or "Technical setup")
    subtype = item.get("technical_confirmation_subtype")
    if subtype:
        summary = f"{summary} - {subtype}"
    bullets = technical_reason_to_bullets(item.get("technical_signal_summary") or item.get("technical_conflict_summary"), max_items=5)
    return f"<strong>{escape(summary)}</strong>" + html_bullets(bullets)


def markdown_bullets(items: list[str], *, indent: str = "- ") -> list[str]:
    return [f"{indent}{item}" for item in items if item]


def markdown_signal_reason(item: dict[str, Any]) -> list[str]:
    lines = [f"- {item.get('ticker')}: {summarize_reason(item.get('signal_reason') or item.get('signal_change_reason'), item)}"]
    lines.extend(markdown_bullets(reason_to_bullets(item.get("signal_reason") or item.get("signal_change_reason"), item), indent="  - "))
    confidence = item.get("confidence_explanation") if isinstance(item.get("confidence_explanation"), dict) else {}
    caveats = caveats_to_bullets(confidence.get("summary") or item.get("negative_drivers") or item.get("risk_flags"))
    if caveats:
        lines.append("  - Data notes:")
        lines.extend(markdown_bullets(caveats, indent="    - "))
    return lines


def _muted_tags(tags: Any) -> str:
    if not isinstance(tags, list) or not tags:
        return ""
    labels = ", ".join(humanize_flag(tag) for tag in tags[:4])
    return f'<div class="muted" style="font-size:11px;margin-top:5px;">Technical tags: {escape(labels)}</div>'


def _sentence_label(value: str) -> str:
    text = humanize_flag(value.strip().replace("/", " "))
    return text if text.endswith(".") else text + "."


def _percent(value: Any) -> str:
    try:
        return f"{float(value):.0f}%"
    except (TypeError, ValueError):
        return "n/a"

