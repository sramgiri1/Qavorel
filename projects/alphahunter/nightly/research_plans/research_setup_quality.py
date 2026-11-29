"""Research setup quality payloads and markdown."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.branding.brand import brand_metadata, brand_text


def apply_beginner_sections(card: dict[str, Any]) -> dict[str, Any]:
    updated = dict(card)
    updated["trend_support_bullets"] = _trend_bullets(updated)
    updated["entry_support_bullets"] = _entry_bullets(updated)
    updated["confirmation_bullets"] = _confirmation_bullets(updated)
    updated["risk_bullets"] = _risk_bullets(updated)
    updated["reward_risk_bullets"] = _reward_bullets(updated)
    return updated


def build_research_setup_quality_payload(cards: list[dict[str, Any]], generated_at: str) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    generated = [card for card in cards if card.get("plan_status") == "generated"]
    for card in generated:
        ticker = card.get("ticker")
        for field, label in [
            ("setup_type", "setup type"),
            ("atr_check_label", "ATR check"),
            ("volume_confirmation_label", "volume confirmation"),
            ("relative_strength_label", "relative strength"),
            ("entry_zone_rr_label", "reward/risk matrix"),
        ]:
            if not card.get(field) or card.get(field) == "Unknown":
                target = warnings if field == "relative_strength_label" else errors
                target.append(f"{ticker}: missing or unknown {label}.")
        if card.get("target_1") and card.get("current_price") and card.get("target_1") < card.get("current_price"):
            detail = str(card.get("plan_status_detail") or "")
            if detail not in {"Wait for Pullback", "Wait for Deep Pullback", "Wait for Retest"} or not card.get("plan_geometry_note"):
                errors.append(f"{ticker}: Target 1 below current price without waiting-plan explanation.")
        if (card.get("plan_distance_from_entry_pct") or 0) < -10 and card.get("plan_status_detail") != "Wait for Deep Pullback":
            errors.append(f"{ticker}: current price far above entry without Wait for Deep Pullback.")
        if card.get("current_price_rr_label") in {"Weak", "Not favorable"} and card.get("entry_zone_rr_label") in {"Attractive", "Acceptable"}:
            warnings.append(f"{ticker}: current price R/R is weaker than entry-zone R/R.")
        if card.get("atr_check_label") == "Unknown":
            warnings.append(f"{ticker}: ATR check is unknown.")
    if generated and all(card.get("relative_strength_label") == "Unknown" for card in generated):
        warnings.append("Relative strength is unknown for all generated plans because local benchmark data is missing.")
    if generated and all(card.get("volume_confirmation_label") == "Unknown" for card in generated):
        warnings.append("Volume confirmation is unknown for all generated plans.")
    return {
        **brand_metadata(),
        "generated_at": generated_at,
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "cards_checked": len(generated),
        "errors": errors,
        "warnings": warnings,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
    }


def render_research_setup_quality_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Qavorel Research Setup Quality",
        "",
        f"- Status: {payload.get('status')}",
        f"- Cards checked: {payload.get('cards_checked', 0)}",
        f"- Provider calls made: {payload.get('provider_calls_made', 0)}",
        f"- FMP calls made: {payload.get('fmp_calls_made', 0)}",
        "",
        "## Warnings",
        "",
    ]
    lines.extend([f"- {item}" for item in payload.get("warnings", [])] or ["- None."])
    lines.extend(["", "## Errors", ""])
    lines.extend([f"- {item}" for item in payload.get("errors", [])] or ["- None."])
    lines.append("")
    return brand_text("\n".join(lines))


def _trend_bullets(card: dict[str, Any]) -> list[str]:
    tech = card.get("technical_context", {}) if isinstance(card.get("technical_context"), dict) else {}
    bullets = []
    if (tech.get("trend_score") or 0) >= 75:
        bullets.append("Trend support is constructive.")
    if any("price_above_sma_50" in str(item) for item in tech.get("top_positive_technical_factors", [])):
        bullets.append("Price is above the 50-day moving average.")
    if not bullets:
        bullets.append("Trend support needs review.")
    return bullets[:3]


def _entry_bullets(card: dict[str, Any]) -> list[str]:
    status = str(card.get("plan_actionability_label") or card.get("plan_status_detail") or "")
    if "Deep Pullback" in status:
        return ["Preferred entry is well below current price.", "This is a waiting plan, not an active entry."]
    if "Pullback" in status:
        return ["Preferred entry is below current price.", "Wait for price to reset toward support."]
    if "Breakout" in status:
        return ["Trigger price is above current price.", "Wait for breakout confirmation."]
    if "Entry Zone Active" in status:
        return ["Current price is inside the entry zone.", "Validate latest price before using levels."]
    return ["Entry timing needs manual review."]


def _confirmation_bullets(card: dict[str, Any]) -> list[str]:
    bullets = [f"Volume confirmation is {str(card.get('volume_confirmation_label') or 'unknown').lower()}."]
    bullets.append(f"Relative strength is {str(card.get('relative_strength_label') or 'unknown').lower()}.")
    if card.get("atr_check_label"):
        bullets.append(f"ATR check: {card.get('atr_check_label')}.")
    return bullets


def _risk_bullets(card: dict[str, Any]) -> list[str]:
    risks = list(card.get("caution_bullets") or card.get("main_risk_bullets") or [])
    risks.extend(card.get("atr_warnings") or [])
    return risks[:4] or ["No major display risk was identified."]


def _reward_bullets(card: dict[str, Any]) -> list[str]:
    bullets = list(card.get("reward_risk_bullets") or [])
    return bullets[:5] or ["Reward/risk matrix is unavailable."]
