from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.nightly.signal_calibration.calibration_config import load_signal_calibration_config


def calibration_config(overrides: dict | None = None) -> dict:
    config = load_signal_calibration_config()
    if overrides:
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(config.get(key), dict):
                config[key].update(value)
            else:
                config[key] = value
    return config


def calibration_record(
    ticker: str = "AAA",
    *,
    signal: str = "WATCH",
    score: float | None = 82.0,
    confidence: float | None = 0.76,
    data_quality: float | None = 0.82,
    risk_flags: list[str] | None = None,
    missing_data: list[str] | None = None,
    buckets: list[str] | None = None,
    catalysts: list[dict] | None = None,
    outcome: dict | None = None,
    freshness_flags: list[str] | None = None,
    price_above_200dma: bool | None = True,
    price_above_50dma: bool | None = True,
) -> dict:
    return {
        "ticker": ticker,
        "company_name": f"{ticker} Systems",
        "signal": signal,
        "brain_v2_score": score,
        "confidence": confidence,
        "data_quality": data_quality,
        "risk_flags": risk_flags or [],
        "missing_data": missing_data or [],
        "triage_context": {"bucket_names": buckets or ["breakout_watch"]},
        "news_catalyst_context": {"catalysts": catalysts or []},
        "outcome_context": outcome or {},
        "backtest_context": {"completed_candidate_windows": 5, "best_strategy_5d": "top_10_brain_v2"},
        "provider_quality_context": {
            "signals": {
                "price_above_50dma": price_above_50dma,
                "price_above_200dma": price_above_200dma,
            },
            "provider_conflict_count": 0,
            "provider_validation_status": "passed",
        },
        "freshness_context": {"stale_flags": freshness_flags or []},
        "source_paths": {"fixture": "test"},
    }


def positive_catalyst() -> dict:
    return {
        "category": "customer_win_contract",
        "sentiment_label": "positive",
        "catalyst_score_impact": 5,
        "risk_score_impact": 0,
    }


def severe_risk_catalyst(category: str = "legal_regulatory_risk") -> dict:
    return {
        "category": category,
        "sentiment_label": "negative",
        "catalyst_score_impact": 0,
        "risk_score_impact": -7,
    }


def write_calibration_config(temp: Path) -> Path:
    config = calibration_config()
    output_dir = temp / "signal_calibration"
    config["output"] = {
        "calibrated_signals_json": str(output_dir / "latest_calibrated_signals.json"),
        "calibrated_signals_md": str(output_dir / "latest_calibrated_signals.md"),
        "calibration_summary_json": str(output_dir / "latest_signal_calibration_summary.json"),
        "calibration_report_md": str(output_dir / "latest_signal_calibration_report.md"),
        "signal_distribution_diagnostics_json": str(output_dir / "signal_distribution_diagnostics.json"),
        "threshold_suggestions_json": str(output_dir / "threshold_suggestions.json"),
        "threshold_suggestions_md": str(output_dir / "threshold_suggestions.md"),
    }
    path = temp / "directional_signal_calibration_config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path
