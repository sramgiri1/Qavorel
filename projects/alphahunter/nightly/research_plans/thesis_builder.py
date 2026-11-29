"""Human-readable research plan thesis copy."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.reporting.copy_labels import humanize_flag

from .research_plan_types import PriceHistoryBundle, PriceLevelContext, SetupClassification


def build_thesis_bullets(signal: dict[str, Any], setup: SetupClassification, technical: dict[str, Any], sector: dict[str, Any]) -> list[str]:
    directional = str(signal.get("signal") or "").upper()
    bullets: list[str] = []
    if directional in {"BUY", "STRONG_BUY"}:
        bullets.extend(["Positive directional signal confirmed.", "Score and evidence cleared the threshold."])
    elif directional == "WATCH":
        bullets.extend(["Candidate is worth monitoring.", "Evidence is constructive but not decisive."])
    elif directional == "SELL_REVIEW":
        bullets.extend(["Deterioration review remains active.", "Review risk context before any decision."])
    elif directional == "NEEDS_REVIEW":
        bullets.extend(["Setup has both positive and risk evidence.", "Manual review is needed before upgrade."])
    else:
        bullets.append("Research coverage requires manual review.")
    if sector.get("sector_group"):
        bullets.append(f"{sector.get('sector_group')} context is active.")
    if technical.get("technical_confirmation_label") in {"Strong Technical Confirmation", "Positive Technical Confirmation"}:
        bullets.append("Technical confirmation supports the setup.")
    if setup.setup_type:
        bullets.append(f"Setup type: {setup.setup_type}.")
    return _dedupe(bullets)[:5]


def build_technical_readout_bullets(technical: dict[str, Any], levels: PriceLevelContext) -> list[str]:
    label = str(technical.get("technical_confirmation_label") or "")
    signals = " ".join(str(item) for item in technical.get("top_positive_technical_factors", []) + technical.get("top_negative_technical_factors", []))
    bullets: list[str] = []
    if levels.current_price is not None and levels.sma_50 is not None and levels.current_price > levels.sma_50:
        bullets.append("Price is above the 50-day average.")
    if levels.sma_20 is not None and levels.sma_50 is not None and levels.sma_20 > levels.sma_50:
        bullets.append("Short-term trend is constructive.")
    if "Strong" in label or "Positive" in label:
        bullets.append("Trend confirmation is constructive.")
    if "volume_confirmed" in signals or technical.get("volume_confirmation_score", 0) >= 60:
        bullets.append("Volume confirmation is supportive.")
    if "Overextended" in label or "overextension" in signals:
        bullets.extend(["Momentum is stretched.", "Short-term pullback risk may be elevated."])
    if "Deterioration" in label or "macd_negative" in signals:
        bullets.extend(["MACD or trend confirmation needs review.", "Volume flow may be weakening."])
    if not bullets:
        bullets.append("Technical readout needs manual review.")
    return _dedupe(bullets)[:6]


def build_main_risk_bullets(signal: dict[str, Any], technical: dict[str, Any], bundle: PriceHistoryBundle) -> list[str]:
    flags = list(signal.get("risk_flags") or []) + list(signal.get("moderate_risks") or []) + list(technical.get("top_negative_technical_factors") or [])
    bullets: list[str] = []
    for flag in flags:
        text = humanize_flag(flag)
        if text and text.lower() not in {"none", "n/a"}:
            bullets.append(f"{text} requires review.")
    if signal.get("confidence") is not None and float(signal.get("confidence") or 0) < 0.7:
        bullets.append("Signal confidence is moderate.")
    if not bundle.is_fresh:
        bullets.append("Price data must be fresh before using levels.")
    if not bullets:
        bullets.append("No severe caveat was found in local outputs.")
    return _dedupe(bullets)[:5]


def build_research_invalidation_bullets(signal: dict[str, Any], setup: SetupClassification) -> list[str]:
    directional = str(signal.get("signal") or "").upper()
    if directional == "SELL_REVIEW":
        return [
            "Deterioration context clears.",
            "Candidate recovers above the recovery trigger.",
            "Technical confirmation improves.",
        ]
    if directional == "WATCH":
        return [
            "Score weakens materially.",
            "Candidate loses technical confirmation.",
            "Data quality deteriorates.",
        ]
    return [
        "Price breaks below the invalidation level.",
        "Technical confirmation weakens.",
        "Negative catalyst appears.",
        "Critical provider data becomes stale.",
    ]


def build_next_check_bullets(signal: dict[str, Any], technical: dict[str, Any]) -> list[str]:
    checks = [
        "Confirm latest price freshness.",
        "Review candidate details.",
        "Check risk flags.",
        "Review catalyst/news status.",
        "Check technical readout.",
        "Wait for outcome windows to mature.",
    ]
    if signal.get("manual_checks_required"):
        checks.insert(1, "Complete manual signal checks.")
    if technical.get("technical_conflicts"):
        checks.insert(2, "Review technical/directional conflict.")
    return _dedupe(checks)[:6]


def assign_time_horizon(setup: SetupClassification, signal: dict[str, Any]) -> str:
    if setup.setup_type in {"Breakout Watch", "Technical Overextension"}:
        return "1-5 trading days"
    if setup.setup_type in {"Pullback Setup", "Retest Setup", "Balanced Setup", "Technical Confirmation", "Sector Momentum"}:
        return "5-21 trading days"
    if setup.setup_type in {"Watchlist Continuation", "Risk Review"}:
        return "21-63 trading days"
    return "Needs manual timing review"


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

