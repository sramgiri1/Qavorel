"""Shared contracts between the operational nightly path and phase packages."""

from __future__ import annotations

from typing import Any

CONTRACT_VERSION = "qavorel.research.v1"
ALLOWED_SIGNALS = {"STRONG_BUY", "BUY", "WATCH", "HOLD", "SELL_REVIEW", "SELL", "AVOID", "NEEDS_REVIEW", "DATA_BLOCKED"}


def _ticker(value: Any) -> str:
    ticker = str(value or "").upper().strip()
    if not ticker:
        raise ValueError("contract record requires ticker")
    return ticker


def normalize_score_record(payload: dict[str, Any], *, source: str) -> dict[str, Any]:
    score = payload.get("final_score", payload.get("score", payload.get("alpha_score")))
    return {
        "contract_version": CONTRACT_VERSION,
        "source": source,
        "ticker": _ticker(payload.get("ticker") or payload.get("symbol") or "UNKNOWN"),
        "final_score": float(score if score is not None else 0),
        "confidence": float(payload.get("confidence") or 0),
        "score_name": str(payload.get("score_name") or payload.get("scoring_name") or source),
    }


def validate_score_record(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    try:
        record = normalize_score_record(payload, source=str(payload.get("source") or "unknown"))
    except (TypeError, ValueError) as exc:
        return [str(exc)]
    if not 0 <= record["final_score"] <= 100:
        errors.append("final_score must be between 0 and 100")
    if not 0 <= record["confidence"] <= 1:
        errors.append("confidence must be between 0 and 1")
    return errors


def normalize_signal_record(payload: dict[str, Any], *, source: str) -> dict[str, Any]:
    signal = str(payload.get("signal") or payload.get("directional_signal") or "NEEDS_REVIEW").upper()
    return {
        "contract_version": CONTRACT_VERSION,
        "source": source,
        "ticker": _ticker(payload.get("ticker")),
        "signal": signal,
        "score": payload.get("score", payload.get("final_score")),
    }


def validate_signal_record(payload: dict[str, Any]) -> list[str]:
    try:
        record = normalize_signal_record(payload, source=str(payload.get("source") or "unknown"))
    except (TypeError, ValueError) as exc:
        return [str(exc)]
    if record["signal"] not in ALLOWED_SIGNALS:
        return [f"unsupported signal: {record['signal']}"]
    return []


def normalize_universe_record(payload: dict[str, Any], *, source: str) -> dict[str, Any]:
    return {
        "contract_version": CONTRACT_VERSION,
        "source": source,
        "ticker": _ticker(payload.get("ticker") or payload.get("symbol")),
        "investable": bool(payload.get("investable", payload.get("in_universe", True))),
        "universe_name": str(payload.get("universe_name") or payload.get("universe") or source),
    }


def validate_universe_record(payload: dict[str, Any]) -> list[str]:
    try:
        normalize_universe_record(payload, source=str(payload.get("source") or "unknown"))
    except (TypeError, ValueError) as exc:
        return [str(exc)]
    return []


def validate_backtest_summary(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["backtest summary must be an object"]
    if not (payload.get("backtest_name") or payload.get("strategy_name") or payload.get("summary")):
        errors.append("backtest summary requires a name or summary block")
    engine = str(payload.get("engine") or payload.get("backtest_engine") or "")
    if engine and engine not in {"nightly_lightweight", "phase10_portfolio"}:
        errors.append("backtest engine must be nightly_lightweight or phase10_portfolio")
    return errors
