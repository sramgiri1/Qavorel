"""Compare shadow technical confirmation with directional signal outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import resolve_path


def build_technical_directional_alignment(
    composites: list[dict[str, Any]],
    config: dict[str, Any],
    generated_at: str,
) -> dict[str, Any]:
    directional = _load_directional_signals(config)
    directional_by_ticker = {
        str(item.get("ticker", "")).upper(): item
        for item in directional
        if isinstance(item, dict) and item.get("ticker")
    }
    rows: list[dict[str, Any]] = []
    category_counts: dict[str, int] = {}
    for composite in composites:
        ticker = str(composite.get("ticker", "")).upper()
        direction = directional_by_ticker.get(ticker, {})
        category = classify_alignment(direction.get("signal"), composite)
        category_counts[category] = category_counts.get(category, 0) + 1
        row = {
            "ticker": ticker,
            "company_name": composite.get("company_name") or direction.get("company_name") or "",
            "directional_signal": direction.get("signal"),
            "technical_label": composite.get("technical_confirmation_label"),
            "technical_subtype": composite.get("technical_confirmation_subtype"),
            "technical_composite_score": composite.get("technical_composite_score"),
            "volatility_risk_score": composite.get("volatility_risk_score"),
            "alignment_category": category,
            "technical_conflicts": composite.get("technical_conflicts", []),
            "technical_conflict_summary": composite.get("technical_conflict_summary", ""),
            "technical_signal_summary": composite.get("technical_signal_summary", ""),
            "provider_calls_made": 0,
            "local_only_mode": True,
        }
        if category == "directional_positive_technical_risk":
            row["alignment_note"] = "Directional signal is positive, but technical confirmation includes risk."
        elif category == "directional_negative_technical_positive":
            row["alignment_note"] = "Directional signal is negative/review-oriented, but technical confirmation remains constructive."
        elif category == "sell_review_with_positive_technicals":
            row["alignment_note"] = "SELL_REVIEW needs manual review because technical confirmation is still constructive."
        elif category == "needs_review_with_strong_technicals":
            row["alignment_note"] = "NEEDS_REVIEW has strong/positive technical confirmation worth inspecting."
        elif category == "watch_with_strong_technicals":
            row["alignment_note"] = "WATCH has strong/positive technical confirmation."
        else:
            row["alignment_note"] = category.replace("_", " ")
        rows.append(row)
    return {
        "generated_at": generated_at,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "alignment_count": len(rows),
        "category_counts": category_counts,
        "technical_directional_conflict_count": sum(
            category_counts.get(key, 0)
            for key in [
                "directional_positive_technical_risk",
                "directional_negative_technical_positive",
                "sell_review_with_positive_technicals",
                "buy_with_overextended_risk",
            ]
        ),
        "alignments": rows,
    }


def classify_alignment(directional_signal: Any, composite: dict[str, Any]) -> str:
    signal = str(directional_signal or "").upper()
    label = str(composite.get("technical_confirmation_label") or "")
    subtype = str(composite.get("technical_confirmation_subtype") or "")
    risk = _technical_risk(composite)
    positive = label in {"Strong Technical Confirmation", "Positive Technical Confirmation"}
    if not signal or not label:
        return "insufficient_alignment_data"
    if signal in {"BUY", "STRONG_BUY", "HOLD"} and label == "Overextended Risk":
        return "buy_with_overextended_risk" if signal in {"BUY", "STRONG_BUY"} else "directional_positive_technical_risk"
    if signal in {"BUY", "STRONG_BUY", "HOLD"} and risk:
        return "directional_positive_technical_risk"
    if signal in {"BUY", "STRONG_BUY", "HOLD"} and positive:
        return "aligned_positive"
    if signal in {"SELL", "SELL_REVIEW", "AVOID"} and positive:
        if signal == "SELL_REVIEW":
            return "sell_review_with_positive_technicals"
        return "directional_negative_technical_positive"
    if signal in {"SELL", "SELL_REVIEW", "AVOID"} and label in {"Overextended Risk", "Deterioration Risk", "Weak Technical Setup"}:
        return "aligned_negative"
    if signal == "WATCH" and positive:
        return "watch_with_strong_technicals"
    if signal == "NEEDS_REVIEW" and positive:
        return "needs_review_with_strong_technicals"
    if signal in {"DATA_BLOCKED"}:
        return "insufficient_alignment_data"
    return "aligned_positive_with_caveat" if positive and subtype == "With Risk" else "insufficient_alignment_data"


def render_alignment_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# AlphaHunter Technical vs Directional Alignment",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Provider calls made: {payload.get('provider_calls_made', 0)}",
        f"- Local-only mode: {payload.get('local_only_mode', True)}",
        f"- Alignment rows: {payload.get('alignment_count', 0)}",
        f"- Technical/directional conflicts: {payload.get('technical_directional_conflict_count', 0)}",
        "",
        "## Category Counts",
        "",
    ]
    for category, count in sorted(payload.get("category_counts", {}).items()):
        lines.append(f"- {category}: {count}")
    lines.extend(["", "## Alignment Detail", ""])
    for row in payload.get("alignments", []):
        lines.append(
            f"- {row.get('ticker')}: {row.get('directional_signal')} + "
            f"{row.get('technical_label')} {row.get('technical_subtype') or ''} = "
            f"{row.get('alignment_category')}. {row.get('alignment_note')}"
        )
    lines.append("")
    return "\n".join(lines)


def write_alignment_outputs(payload: dict[str, Any], config: dict[str, Any]) -> dict[str, str]:
    output = config.get("output", {})
    json_path = resolve_path(
        output.get(
            "technical_directional_alignment_json",
            "projects/alphahunter/output/nightly/technical_indicators/latest_technical_directional_alignment.json",
        )
    )
    md_path = resolve_path(
        output.get(
            "technical_directional_alignment_md",
            "projects/alphahunter/output/nightly/technical_indicators/latest_technical_directional_alignment.md",
        )
    )
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(render_alignment_markdown(payload), encoding="utf-8")
    return {
        "technical_directional_alignment_json": str(json_path),
        "technical_directional_alignment_md": str(md_path),
    }


def _load_directional_signals(config: dict[str, Any]) -> list[dict[str, Any]]:
    path = resolve_path(
        config.get("input_files", {}).get(
            "directional_signals_json",
            "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.json",
        )
    )
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    rows = payload.get("signals", []) if isinstance(payload, dict) else payload if isinstance(payload, list) else []
    return [item for item in rows if isinstance(item, dict)]


def _technical_risk(composite: dict[str, Any]) -> bool:
    return (
        str(composite.get("technical_confirmation_subtype") or "") == "With Risk"
        or str(composite.get("technical_confirmation_label") or "") in {"Overextended Risk", "Deterioration Risk", "Weak Technical Setup"}
        or bool(composite.get("technical_conflicts"))
    )
