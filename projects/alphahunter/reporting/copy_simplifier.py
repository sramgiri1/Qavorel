"""Simplify system-style report copy into end-user bullets."""

from __future__ import annotations

import re
from typing import Any

from .copy_labels import humanize_flag, humanize_signal, provider_status_to_human, freshness_status_to_human


LONG_REPEATED_CAVEAT = "partial data warning, no completed outcome windows, provider data fresh, no high-confidence catalyst available"


def humanize_reason(reason: Any) -> str:
    text = _clean_text(reason)
    lower = text.lower()
    if not text:
        return "Current signal context."
    if "prior sell_review is preserved" in lower or "deterioration context remains" in lower:
        return "Signal stayed SELL_REVIEW."
    if "calibrated buy" in lower or "meet the local-output threshold" in lower:
        return "Positive signal confirmed."
    if "valid candidate with enough evidence to monitor" in lower:
        return "Worth monitoring."
    if "evidence is mixed" in lower or "data reliability is not high enough" in lower:
        return "Manual review needed."
    if "critical data" in lower and ("missing" in lower or "blocked" in lower):
        return "Signal blocked."
    if "negative free cash flow" in lower:
        return "Cash-flow risk needs review."
    if "high debt" in lower or "debt-to-equity" in lower:
        return "Debt level needs review."
    if "partial data" in lower:
        return "Some data fields are incomplete."
    return _short_sentence(text, 90)


def summarize_reason(reason: Any, context: dict[str, Any] | None = None) -> str:
    context = context or {}
    signal = str(context.get("signal") or context.get("calibrated_signal") or "").upper()
    if signal == "SELL_REVIEW":
        return "Signal stayed SELL_REVIEW."
    if signal in {"BUY", "STRONG_BUY"}:
        return "Positive signal confirmed."
    if signal == "WATCH":
        return "Worth monitoring."
    if signal == "NEEDS_REVIEW":
        return "Manual review needed."
    if signal == "DATA_BLOCKED":
        return "Signal blocked."
    return humanize_reason(reason)


def reason_to_bullets(reason: Any, context: dict[str, Any] | None = None, *, max_items: int = 4) -> list[str]:
    context = context or {}
    signal = str(context.get("signal") or context.get("calibrated_signal") or "").upper()
    lower = _clean_text(reason).lower()
    if signal == "SELL_REVIEW" or "prior sell_review" in lower or "deterioration context remains" in lower:
        return _limit(["Deterioration risk remains.", "Positive evidence has not offset the warning.", "Manual review is still needed."], max_items)
    if signal in {"BUY", "STRONG_BUY"} or "calibrated buy" in lower:
        return _limit(["Score and evidence cleared the threshold.", "Data reliability is acceptable.", "Only moderate caveats were found."], max_items)
    if signal == "WATCH" or "valid candidate with enough evidence to monitor" in lower:
        return _limit(["Setup is valid.", "Evidence is not strong enough for BUY.", "Wait for stronger confirmation."], max_items)
    if signal == "NEEDS_REVIEW" or "evidence is mixed" in lower:
        return _limit(["Positive and risk evidence are mixed.", "Data reliability is acceptable but not decisive.", "Review before upgrading or removing."], max_items)
    if signal == "DATA_BLOCKED":
        return _limit(["Critical data is missing.", "No reliable signal should be assigned.", "Rerun after data is fixed."], max_items)
    return _bullets_from_text(reason, max_items=max_items)


def caveats_to_bullets(caveats: Any, *, max_items: int = 4) -> list[str]:
    values = _split_values(caveats)
    bullets: list[str] = []
    for value in values:
        lower = value.lower()
        if "partial data" in lower or "partial_data" in lower:
            bullets.append("Some fields are incomplete.")
        elif "outcome" in lower and ("warming" in lower or "no completed" in lower):
            bullets.append("Outcome tracking is still warming up.")
        elif "provider data fresh" in lower or "provider_data_fresh" in lower:
            bullets.append("Provider data is fresh.")
        elif "no high-confidence catalyst" in lower or "no_high_confidence_catalyst" in lower:
            bullets.append("No strong catalyst was found.")
        elif value:
            bullets.append(_sentence(humanize_flag(value)))
    return _dedupe(_limit(bullets, max_items))


def manual_checks_to_bullets(checks: Any, *, max_items: int = 3) -> list[str]:
    values = _split_values(checks)
    mapped = []
    for check in values:
        lower = check.lower()
        if "latest report" in lower or "candidate detail" in lower:
            mapped.append("Review candidate details.")
        elif "risk" in lower:
            mapped.append("Check risk flags.")
        elif "provider" in lower or "quality" in lower:
            mapped.append("Confirm provider quality.")
        elif "catalyst" in lower or "news" in lower:
            mapped.append("Check latest catalyst/news.")
        elif check:
            mapped.append(_sentence(humanize_flag(check)))
    return _dedupe(_limit(mapped or ["Review candidate details.", "Check risk flags.", "Confirm provider quality."], max_items))


def confidence_to_short_text(confidence_context: Any, fallback: Any = None) -> str:
    context = confidence_context if isinstance(confidence_context, dict) else {}
    band = context.get("confidence_band")
    percent = context.get("confidence_percent")
    if band or percent is not None:
        return f"{band or 'Confidence'} {_fmt_percent(percent)}".strip()
    if fallback is None:
        return "n/a"
    try:
        number = float(fallback)
    except (TypeError, ValueError):
        return str(fallback)
    band = "High" if number >= 0.85 else "Medium" if number >= 0.65 else "Low" if number >= 0.4 else "Very low"
    return f"{band} {_fmt_percent(number * 100 if number <= 1 else number)}"


def confidence_detail_bullets(confidence_context: Any, *, max_items: int = 4) -> list[str]:
    context = confidence_context if isinstance(confidence_context, dict) else {}
    summary = context.get("summary") or ""
    bullets = caveats_to_bullets(summary, max_items=max_items)
    if not bullets and context:
        bullets.append("Local scanner evidence is available.")
    return bullets[:max_items]


def technical_reason_to_bullets(technical_context: Any, *, max_items: int = 5) -> list[str]:
    text = _clean_text(technical_context)
    lower = text.lower()
    bullets: list[str] = []
    if "trend" in lower and any(word in lower for word in ["strong", "constructive", "positive"]):
        bullets.append("Trend is constructive.")
    if "momentum" in lower and any(word in lower for word in ["stretched", "overextended", "pinned"]):
        bullets.append("Momentum is stretched.")
    if "rsi" in lower and ("above 80" in lower or "very high" in lower):
        match = re.search(r"rsi[^0-9]*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
        bullets.append(f"RSI is very high at {match.group(1)}." if match else "RSI is very high.")
    if "stoch rsi" in lower:
        bullets.append("Stoch RSI is near the top of its range.")
    if "bollinger" in lower:
        bullets.append("Price is above the upper Bollinger band.")
    if "mfi" in lower and "overbought" in lower:
        match = re.search(r"mfi[^0-9]*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
        bullets.append(f"MFI is overbought at {match.group(1)}." if match else "MFI is overbought.")
    if "ulcer" in lower:
        bullets.append("Drawdown risk is elevated.")
    if "volatility" in lower:
        bullets.append("Volatility risk is elevated.")
    if "macd" in lower and any(word in lower for word in ["negative", "deteriorating", "weakening"]):
        bullets.append("MACD is weakening.")
    if "volume" in lower and any(word in lower for word in ["weak", "deteriorating", "weakening"]):
        bullets.append("Volume flow is weakening.")
    if not bullets:
        bullets = _bullets_from_text(text, max_items=max_items)
    return _dedupe(_limit(bullets, max_items))


def risk_reason_to_bullets(flags: Any, reason: Any = None, *, max_items: int = 3) -> tuple[str, list[str]]:
    values = _split_values(flags)
    lower_values = " ".join(values).lower()
    reason_text = _clean_text(reason).lower()
    combined = lower_values + " " + reason_text
    if "negative_free_cash_flow" in combined or "negative free cash flow" in combined:
        return "Cash-flow risk needs review.", _limit(["Free cash flow is negative.", "This weakens signal quality.", "Review financial trend before acting."], max_items)
    if "high_debt" in combined or "debt-to-equity" in combined:
        return "Debt level needs review.", _limit(["Debt-to-equity is elevated.", "Balance-sheet risk may be higher.", "Compare against sector peers."], max_items)
    if "partial_data" in combined or "partial data" in combined:
        return "Some data fields are incomplete.", _limit(["Core data is usable.", "Some optional fields are missing.", "Treat confidence as limited."], max_items)
    if "medium_confidence" in combined or "moderate confidence" in combined:
        return "Confidence is moderate.", _limit(["Signal is not high conviction.", "More confirmation is needed.", "Check catalysts and outcomes."], max_items)
    label = humanize_reason(reason) if reason else "Risk flags need review."
    return label, _limit([_sentence(humanize_flag(value)) for value in values if value] or ["Review risk context."], max_items)


def review_reason_to_groups(item: dict[str, Any]) -> dict[str, list[str]]:
    reason = _clean_text(item.get("why_review_now") or item.get("reason"))
    buckets = " ".join(str(value) for value in item.get("bucket_names", []))
    combined = f"{reason} {buckets}".lower()
    why: list[str] = []
    if "new" in combined:
        why.append("New Top 25 entrant.")
    if "breakout" in combined or "volume" in combined:
        why.append("Breakout and volume confirmation.")
    if "strong base score" in combined or (_number(item.get("score")) or 0) >= 75:
        why.append("Strong base score.")
    elif (_number(item.get("score")) or 0) >= 65:
        why.append("Moderate score.")
    if "deterioration" in combined or str(item.get("directional_signal")) == "SELL_REVIEW":
        why.append("Deterioration review signal.")
    watchouts = caveats_to_bullets(item.get("risk_flags") or [item.get("key_risk")], max_items=3)
    checks = manual_checks_to_bullets(["risk flags", "latest catalyst/news", "provider quality"], max_items=3)
    return {
        "why": _dedupe(why or ["Review queue priority."]),
        "watchouts": _dedupe(watchouts or ["No major watch-out listed."]),
        "checks": checks,
    }


def provider_status_to_human_text(status: Any) -> str:
    return provider_status_to_human(status)


def freshness_status_to_human_text(status: Any) -> str:
    return freshness_status_to_human(status)


def _split_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        raw = [str(item) for item in value if item]
    else:
        raw = re.split(r"[,;]\s*", str(value))
    return [item.strip().strip(".") for item in raw if item and item.strip()]


def _bullets_from_text(value: Any, *, max_items: int) -> list[str]:
    text = _clean_text(value)
    if not text:
        return []
    parts = re.split(r"(?:\.\s+|;\s+|,\s+(?=[a-zA-Z]))", text)
    return _limit([_sentence(_short_sentence(part, 85)) for part in parts if part.strip()], max_items)


def _clean_text(value: Any) -> str:
    text = str(value or "").strip()
    text = text.replace("DATA_BLOCKED", "DATA_BLOCKED").replace("_", " ")
    return re.sub(r"\s+", " ", text).strip()


def _short_sentence(text: str, limit: int) -> str:
    value = text.strip()
    if len(value) <= limit:
        return _sentence(value)
    return _sentence(value[: limit - 1].rsplit(" ", 1)[0] + "...")


def _sentence(text: str) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    value = value[:1].upper() + value[1:]
    return value if value.endswith((".", "!", "?")) else value + "."


def _limit(values: list[str], max_items: int) -> list[str]:
    return [value for value in values if value][:max_items]


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output = []
    for value in values:
        key = value.lower()
        if key not in seen:
            seen.add(key)
            output.append(value)
    return output


def _fmt_percent(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    return f"{number:.0f}%"


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

