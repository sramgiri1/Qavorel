"""Plan status and geometry validation for research setup cards."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.branding.brand import brand_metadata, brand_text


PULLBACK_STATUSES = {"Wait for Pullback", "Wait for Deep Pullback", "Wait for Retest"}
REVIEW_SIGNALS = {"SELL_REVIEW", "SELL", "AVOID"}


def apply_plan_math_guardrails(card: dict[str, Any], atr: float | None, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Add user-facing plan status fields and validate plan geometry."""

    updated = dict(card)
    internal_status = str(updated.get("plan_status") or "")
    if internal_status != "generated":
        updated["plan_status_detail"] = _non_generated_status(internal_status)
        updated["plan_status_reason"] = updated.get("plan_status_reason") or "Plan levels are unavailable from local data."
        updated["plan_validation_status"] = "invalid" if internal_status in {"unavailable", "stale", "data_blocked"} else "valid"
        updated["caution_bullets"] = _caution_bullets(updated)
        return updated

    _apply_current_price_relationship(updated, atr)
    _apply_status_detail(updated, atr)
    warnings, errors = _validate_geometry(updated)
    if warnings:
        updated["warnings"] = _dedupe(list(updated.get("warnings") or []) + warnings)
    if errors:
        updated["errors"] = _dedupe(list(updated.get("errors") or []) + errors)
        updated["plan_status"] = "invalid"
        updated["plan_status_detail"] = "Invalid Plan Geometry"
        updated["plan_status_reason"] = "One or more entry, target, invalidation, or current-price relationships failed validation."
        updated["plan_validation_status"] = "invalid"
    else:
        updated["plan_validation_status"] = "valid_with_warnings" if warnings else "valid"
    updated["caution_bullets"] = _caution_bullets(updated)
    return updated


def validation_record(card: dict[str, Any]) -> dict[str, Any]:
    return {
        "ticker": card.get("ticker"),
        "signal": card.get("signal"),
        "plan_status": card.get("plan_status"),
        "plan_status_detail": card.get("plan_status_detail"),
        "validation_status": card.get("plan_validation_status"),
        "current_price": card.get("current_price"),
        "ideal_entry_low": card.get("ideal_entry_low"),
        "ideal_entry_high": card.get("ideal_entry_high"),
        "target_1": card.get("target_1"),
        "target_2": card.get("target_2"),
        "invalidation_level": card.get("invalidation_level"),
        "reward_risk_target_2": card.get("reward_risk_target_2"),
        "distance_from_entry_pct": card.get("plan_distance_from_entry_pct"),
        "distance_from_entry_atr": card.get("plan_distance_from_entry_atr"),
        "geometry_note": card.get("plan_geometry_note"),
        "warnings": list(card.get("warnings") or []),
        "errors": list(card.get("errors") or []),
    }


def build_validation_payload(cards: list[dict[str, Any]], generated_at: str) -> dict[str, Any]:
    records = [validation_record(card) for card in cards]
    invalid = [record for record in records if record.get("validation_status") == "invalid"]
    warned = [record for record in records if record.get("validation_status") == "valid_with_warnings"]
    return {
        **brand_metadata(),
        "generated_at": generated_at,
        "validation_status": "invalid" if invalid else "valid_with_warnings" if warned else "valid",
        "records_checked": len(records),
        "valid_count": sum(1 for record in records if record.get("validation_status") == "valid"),
        "valid_with_warnings_count": len(warned),
        "invalid_count": len(invalid),
        "email_excluded_invalid_count": len(invalid),
        "records": records,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
    }


def build_quality_payload(cards: list[dict[str, Any]], generated_at: str) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    forbidden = ["stop-loss order", "buy now", "sell now", "execute", "place order", "submit order", "copy trade"]
    for card in cards:
        joined = " ".join(str(value) for value in _visible_values(card)).lower()
        for phrase in forbidden:
            if phrase in joined:
                errors.append(f"{card.get('ticker')}: forbidden phrase visible in research plan copy: {phrase}")
        if card.get("high_rr_sanity_warning") and not card.get("plan_geometry_note"):
            warnings.append(f"{card.get('ticker')}: high reward/risk requires explanatory note.")
        if (card.get("plan_distance_from_entry_pct") or 0) < -10 and not str(card.get("plan_status_detail") or "").startswith("Wait"):
            warnings.append(f"{card.get('ticker')}: entry zone is far below current price without a waiting status.")
        if card.get("plan_validation_status") == "invalid" and card.get("plan_status") != "invalid":
            errors.append(f"{card.get('ticker')}: invalid geometry was not marked invalid.")
    return {
        **brand_metadata(),
        "generated_at": generated_at,
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "warnings": warnings,
        "errors": errors,
        "cards_checked": len(cards),
        "invalid_plan_count": sum(1 for card in cards if card.get("plan_status") == "invalid"),
        "high_rr_warning_count": sum(1 for card in cards if card.get("high_rr_sanity_warning")),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
    }


def render_validation_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Qavorel Research Plan Validation",
        "",
        f"- Status: {payload.get('validation_status')}",
        f"- Records checked: {payload.get('records_checked', 0)}",
        f"- Valid with warnings: {payload.get('valid_with_warnings_count', 0)}",
        f"- Invalid: {payload.get('invalid_count', 0)}",
        f"- Provider calls made: {payload.get('provider_calls_made', 0)}",
        f"- FMP calls made: {payload.get('fmp_calls_made', 0)}",
        "",
        "## Validation Records",
        "",
        "| Ticker | Plan Status | Validation | Entry Zone | Target 1 | Current | Notes |",
        "| --- | --- | --- | --- | ---: | ---: | --- |",
    ]
    for record in payload.get("records", [])[:100]:
        notes = "; ".join((record.get("errors") or [])[:2] + (record.get("warnings") or [])[:2]) or record.get("geometry_note") or ""
        lines.append(
            f"| {record.get('ticker')} | {record.get('plan_status_detail')} | {record.get('validation_status')} | "
            f"{_money(record.get('ideal_entry_low'))} - {_money(record.get('ideal_entry_high'))} | {_money(record.get('target_1'))} | "
            f"{_money(record.get('current_price'))} | {notes} |"
        )
    lines.append("")
    return brand_text("\n".join(lines))


def render_quality_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Qavorel Research Plan Quality",
        "",
        f"- Status: {payload.get('status')}",
        f"- Cards checked: {payload.get('cards_checked', 0)}",
        f"- Invalid plan count: {payload.get('invalid_plan_count', 0)}",
        f"- High R/R warnings: {payload.get('high_rr_warning_count', 0)}",
        "",
        "## Warnings",
        "",
    ]
    lines.extend([f"- {item}" for item in payload.get("warnings", [])] or ["- None."])
    lines.extend(["", "## Errors", ""])
    lines.extend([f"- {item}" for item in payload.get("errors", [])] or ["- None."])
    lines.append("")
    return brand_text("\n".join(lines))


def _apply_current_price_relationship(card: dict[str, Any], atr: float | None) -> None:
    current = _num(card.get("current_price"))
    low = _num(card.get("ideal_entry_low"))
    high = _num(card.get("ideal_entry_high"))
    if current is None or low is None or high is None:
        return
    card["is_current_price_inside_entry_zone"] = low <= current <= high
    card["is_current_price_above_entry_zone"] = current > high
    card["is_current_price_below_entry_zone"] = current < low
    anchor = high if current > high else low if current < low else current
    pct = ((anchor - current) / current) * 100 if current else None
    card["plan_distance_from_entry_pct"] = _round(pct)
    card["plan_distance_from_entry_atr"] = _round((anchor - current) / atr) if atr and atr > 0 else None


def _apply_status_detail(card: dict[str, Any], atr: float | None) -> None:
    signal = str(card.get("signal") or "").upper()
    setup = str(card.get("setup_type") or "")
    entry_style = str(card.get("entry_style") or "")
    current = _num(card.get("current_price"))
    high = _num(card.get("ideal_entry_high"))
    low = _num(card.get("ideal_entry_low"))
    trigger = _num(card.get("trigger_price"))
    if signal in REVIEW_SIGNALS or setup == "Deterioration Review":
        card["plan_status_detail"] = "Risk Review Only"
        card["plan_status_reason"] = "This card uses recovery and deterioration review levels, not a positive entry setup."
        return
    if current is None or high is None or low is None:
        card["plan_status_detail"] = "Plan Unavailable"
        card["plan_status_reason"] = "Current price or entry-zone data is unavailable."
        return
    if low <= current <= high:
        card["plan_status_detail"] = "Entry Zone Active"
        card["plan_status_reason"] = "Current price is inside the preferred entry zone."
        return
    if "Breakout" in entry_style and trigger is not None and current < trigger:
        card["plan_status_detail"] = "Wait for Breakout"
        card["plan_status_reason"] = "The breakout trigger has not been reached yet."
        return
    if current > high:
        distance_atr = abs(_num(card.get("plan_distance_from_entry_atr")) or 0)
        distance_pct = abs(_num(card.get("plan_distance_from_entry_pct")) or 0)
        if "Retest" in setup or "Retest" in entry_style:
            card["plan_status_detail"] = "Wait for Retest"
            card["plan_status_reason"] = "Price is above the retest zone; wait for the retest before treating the plan as active."
        elif distance_atr > 1.5 or distance_pct > 8:
            card["plan_status_detail"] = "Wait for Deep Pullback"
            card["plan_status_reason"] = "Current price is far above the preferred entry zone."
            card["plan_geometry_note"] = "Targets are measured from the planned entry zone, not current price."
        else:
            card["plan_status_detail"] = "Wait for Pullback"
            card["plan_status_reason"] = "Current price is above the preferred entry zone."
        return
    if current < low:
        card["plan_status_detail"] = "Monitor Only"
        card["plan_status_reason"] = "Price is below the preferred zone; wait for conditions to reset."
        return
    card["plan_status_detail"] = "Monitor Only"
    card["plan_status_reason"] = "Plan requires manual timing review."


def _validate_geometry(card: dict[str, Any]) -> tuple[list[str], list[str]]:
    if str(card.get("signal") or "").upper() in REVIEW_SIGNALS:
        return [], []
    warnings: list[str] = []
    errors: list[str] = []
    current = _num(card.get("current_price"))
    low = _num(card.get("ideal_entry_low"))
    mid = _num(card.get("ideal_entry_mid"))
    high = _num(card.get("ideal_entry_high"))
    inv = _num(card.get("invalidation_level"))
    t1 = _num(card.get("target_1"))
    t2 = _num(card.get("target_2"))
    stretch = _num(card.get("stretch_target"))
    rr1 = _num(card.get("reward_risk_target_1"))
    rr2 = _num(card.get("reward_risk_target_2"))
    status = str(card.get("plan_status_detail") or "")
    if low is None or mid is None or high is None or not (low <= mid <= high):
        errors.append("Entry zone geometry is invalid.")
    if inv is None or low is None or inv >= low:
        errors.append("Invalidation level must be below the entry zone.")
    if _num(card.get("risk_per_share")) is None or (_num(card.get("risk_per_share")) or 0) <= 0:
        errors.append("Risk per share must be positive.")
    if t1 is None or mid is None or t1 <= mid:
        errors.append("Target 1 must be above planned entry.")
    if t2 is None or t1 is None or t2 <= t1:
        errors.append("Target 2 must be above Target 1.")
    if stretch is not None and t2 is not None and stretch < t2:
        errors.append("Stretch target must be at or above Target 2.")
    if rr1 is None or rr1 <= 0:
        errors.append("Reward/risk to Target 1 must be positive.")
    if rr2 is None or rr1 is None or rr2 <= rr1:
        errors.append("Reward/risk to Target 2 must exceed Target 1 reward/risk.")
    if current is not None and t1 is not None and t1 < current:
        if status in PULLBACK_STATUSES:
            card["plan_geometry_note"] = "Targets are measured from the planned entry zone, not current price."
            warnings.append("Target 1 is below current price because this is a waiting plan.")
        else:
            errors.append("Target 1 is below current price without a pullback/retest plan status.")
    if current is not None and high is not None and current > high and status not in PULLBACK_STATUSES:
        warnings.append("Current price is above preferred entry zone.")
    if current is not None and high is not None:
        distance_pct = abs(_num(card.get("plan_distance_from_entry_pct")) or 0)
        distance_atr = abs(_num(card.get("plan_distance_from_entry_atr")) or 0)
        if current > high and (distance_pct > 8 or distance_atr > 1.5) and status != "Wait for Deep Pullback":
            errors.append("Price is far above entry zone but plan is not labeled Wait for Deep Pullback.")
    if rr2 is not None and rr2 > 6:
        card["high_rr_sanity_warning"] = True
        warnings.append("Reward/risk is high; validate the plan manually.")
        if not card.get("plan_geometry_note"):
            card["plan_geometry_note"] = (
                "Reward/risk is high because entry is well below current price."
                if status in PULLBACK_STATUSES
                else "Reward/risk is unusually high; validate target and invalidation levels manually."
            )
    if rr2 is not None and rr2 < 1.0:
        card["low_rr_warning"] = True
        warnings.append("Reward/risk to Target 2 is below 1.0R.")
    return _dedupe(warnings), _dedupe(errors)


def _caution_bullets(card: dict[str, Any]) -> list[str]:
    status = str(card.get("plan_status_detail") or "")
    signal = str(card.get("signal") or "").upper()
    risks = [str(item) for item in card.get("main_risk_bullets") or []]
    bullets: list[str] = []
    if status == "Wait for Deep Pullback":
        bullets.extend(["This is not an immediate setup.", "Targets use the planned entry zone."])
    elif status in {"Wait for Pullback", "Wait for Retest"}:
        bullets.append("Wait for the preferred zone before treating the plan as active.")
    elif status == "Wait for Breakout":
        bullets.append("Wait for the breakout trigger before treating the plan as active.")
    elif status == "Risk Review Only":
        bullets.append("This is a review setup, not a positive entry plan.")
    elif status == "Invalid Plan Geometry":
        bullets.append("Plan geometry failed validation.")
    if signal == "WATCH":
        bullets.append("Signal is Watch, not Buy.")
    if signal == "NEEDS_REVIEW":
        bullets.append("Manual review is required before upgrade.")
    if any("partial data" in risk.lower() for risk in risks):
        bullets.append("Some data fields are incomplete.")
    if any("overextended" in risk.lower() or "momentum" in risk.lower() for risk in risks):
        bullets.append("Pullback risk may be elevated.")
    if card.get("high_rr_sanity_warning"):
        bullets.append("Reward/risk is unusually high; validate manually.")
    bullets.append("Confirm latest price before using levels.")
    return _dedupe(bullets)[:4]


def _non_generated_status(status: str) -> str:
    return {
        "risk_only": "Risk Review Only",
        "data_blocked": "Plan Unavailable",
        "stale": "Plan Unavailable",
        "unavailable": "Plan Unavailable",
        "invalid": "Invalid Plan Geometry",
        "skipped": "Plan Unavailable",
    }.get(status, "Plan Unavailable")


def _visible_values(card: dict[str, Any]) -> list[str]:
    keys = [
        "setup_type",
        "plan_status_detail",
        "plan_status_reason",
        "entry_note",
        "target_methodology",
        "invalidation_reason",
        "thesis_headline",
        "thesis_bullets",
        "technical_readout_bullets",
        "main_risk_bullets",
        "research_invalidation_bullets",
        "next_check_bullets",
        "caution_bullets",
        "warnings",
        "errors",
    ]
    values: list[str] = []
    for key in keys:
        value = card.get(key)
        if isinstance(value, list):
            values.extend(str(item) for item in value)
        else:
            values.append(str(value or ""))
    return values


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 2)


def _money(value: Any) -> str:
    number = _num(value)
    return "n/a" if number is None else f"{number:.2f}"


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result
