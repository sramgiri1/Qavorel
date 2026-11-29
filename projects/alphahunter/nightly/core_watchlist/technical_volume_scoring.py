"""Technical volume action scoring using local technical outputs."""

from __future__ import annotations

from typing import Any

from .core_watchlist_types import TechnicalVolumeScore


def score_technical_volume(ticker: str, technical_payload: dict[str, Any], liquidity: Any) -> TechnicalVolumeScore:
    record = _find_record(ticker, technical_payload)
    signals = record.get("volume_signals", {}) if isinstance(record, dict) else {}
    if not isinstance(signals, dict):
        signals = {}
    flags = set(record.get("top_positive_technical_factors", []) if isinstance(record, dict) else [])
    flags.update(record.get("technical_risks", []) if isinstance(record, dict) else [])
    obv = bool(signals.get("obv_rising") or "obv_rising" in flags)
    cmf = bool(signals.get("cmf_positive") or "cmf_positive" in flags)
    confirmed = bool(signals.get("volume_confirmed") or "volume_confirmed" in flags)
    vwap = bool(signals.get("vwap_support") or "vwap_support" in flags)
    score = 25 if obv else 0
    score += 20 if cmf else 0
    score += 25 if confirmed else 0
    score += 15 if vwap else 0
    rel = getattr(liquidity, "relative_volume_20d", None)
    if rel is not None:
        score += max(0.0, min(15.0, (rel - 0.8) / 0.7 * 15.0))
    if getattr(liquidity, "abnormal_volume_spike_flag", False) and not confirmed:
        score = max(0.0, score - 10)
    return TechnicalVolumeScore(score=round(max(0.0, min(100.0, score)), 2), obv_rising=obv, cmf_positive=cmf, volume_confirmed=confirmed, vwap_support=vwap, relative_volume_20d=rel)


def _find_record(ticker: str, payload: dict[str, Any]) -> dict[str, Any]:
    ticker = ticker.upper()
    for key in ("signals", "composites"):
        rows = payload.get(key, []) if isinstance(payload, dict) else []
        for row in rows:
            if isinstance(row, dict) and str(row.get("ticker", "")).upper() == ticker:
                return row
    return {}
