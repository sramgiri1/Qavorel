from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any


def write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def price_history(start: str = "2026-01-01", days: int = 12, start_price: float = 100.0) -> list[dict[str, Any]]:
    current = date.fromisoformat(start)
    rows: list[dict[str, Any]] = []
    for index in range(days):
        close = start_price + index
        rows.append(
            {
                "date": (current + timedelta(days=index)).isoformat(),
                "open": close - 0.5,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "adjusted_close": close,
                "volume": 1_000_000 + index,
            }
        )
    return rows


def make_config(tmp_path: Path, *, windows: dict[str, int] | None = None) -> dict[str, Any]:
    input_dir = tmp_path / "inputs"
    output_dir = tmp_path / "outputs"
    cache_dir = input_dir / "provider_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    config = {
        "schema_version": "1.0.0",
        "technical_performance_system_name": "test_m19",
        "enabled": True,
        "mode": "local_outputs_only",
        "provider_calls_allowed": False,
        "input_files": {
            "technical_summary_json": str(input_dir / "technical_summary.json"),
            "technical_signals_json": str(input_dir / "technical_signals.json"),
            "technical_indicators_json": str(input_dir / "technical_indicators.json"),
            "technical_directional_alignment_json": str(input_dir / "technical_alignment.json"),
            "directional_signals_json": str(input_dir / "directional_signals.json"),
            "directional_signal_summary_json": str(input_dir / "directional_signal_summary.json"),
            "brain_v2_top_25_json": str(input_dir / "brain_v2_top_25.json"),
            "candidate_outcomes_json": str(input_dir / "candidate_outcomes.json"),
            "outcome_summary_json": str(input_dir / "outcome_summary.json"),
            "freshness_json": str(input_dir / "freshness.json"),
            "sector_watchlists_json": str(input_dir / "sector_watchlists.json"),
            "provider_cache_dir": str(cache_dir),
        },
        "output": {
            "technical_event_store_json": str(output_dir / "technical_signal_events.json"),
            "technical_outcome_windows_json": str(output_dir / "technical_outcome_windows.json"),
            "latest_technical_performance_json": str(output_dir / "latest_technical_performance.json"),
            "latest_technical_performance_md": str(output_dir / "latest_technical_performance.md"),
            "latest_technical_performance_summary_json": str(output_dir / "latest_technical_performance_summary.json"),
            "technical_alignment_performance_json": str(output_dir / "technical_alignment_performance.json"),
            "technical_indicator_effectiveness_json": str(output_dir / "technical_indicator_effectiveness.json"),
            "technical_calibration_suggestions_json": str(output_dir / "technical_calibration_suggestions.json"),
            "technical_calibration_suggestions_md": str(output_dir / "technical_calibration_suggestions.md"),
        },
        "windows": windows or {"one_day": 1, "one_week": 5},
        "tracking": {"deduplicate_same_ticker_same_day": True},
        "metrics": {
            "minimum_completed_windows_for_summary": 2,
            "minimum_completed_windows_for_suggestion": 2,
            "show_limited_sample_warning": True,
        },
        "integration": {
            "include_in_nightly_report": True,
            "include_in_email_digest": True,
            "include_in_interactive_report": True,
            "do_not_change_directional_signals": True,
        },
    }
    seed_inputs(config)
    return config


def write_config_file(tmp_path: Path, config: dict[str, Any]) -> Path:
    return write_json(tmp_path / "technical_performance_config.json", config)


def seed_inputs(config: dict[str, Any], tickers: list[str] | None = None) -> None:
    tickers = tickers or ["ABC"]
    input_files = config["input_files"]
    composites = []
    signals = []
    directional = []
    alignments = []
    brain = []
    sectors = []
    for index, ticker in enumerate(tickers):
        label = "Strong Technical Confirmation" if index % 2 == 0 else "Overextended Risk"
        subtype = "Clean" if label.startswith("Strong") else "Momentum"
        composite = make_composite(ticker, label=label, subtype=subtype)
        composites.append(composite)
        signals.append(make_signal(ticker))
        directional.append({"ticker": ticker, "company_name": f"{ticker} Inc.", "signal": "BUY" if index % 2 == 0 else "SELL_REVIEW", "brain_v2_score": 80 - index, "confidence": 0.7, "data_quality": 0.85})
        alignments.append({"ticker": ticker, "alignment_category": "aligned_positive" if index % 2 == 0 else "sell_review_with_positive_technicals", "directional_signal": directional[-1]["signal"]})
        brain.append({"ticker": ticker, "company_name": f"{ticker} Inc.", "score": 80 - index, "confidence": 0.7, "data_quality": 0.85})
        sectors.append({"ticker": ticker, "sector_group": "Semiconductors" if index % 2 == 0 else "AI / Datacenter"})
        write_json(Path(input_files["provider_cache_dir"]) / f"cache_{ticker}_daily.json", {"price_history": price_history()})
    write_json(Path(input_files["technical_summary_json"]), {"enabled": True, "provider_calls_made": 0, "fmp_calls_made": 0, "local_only_mode": True})
    write_json(Path(input_files["technical_signals_json"]), {"generated_at": "2026-01-02T09:00:00Z", "signals": signals, "composites": composites})
    write_json(Path(input_files["technical_indicators_json"]), {"indicators": [{"ticker": row["ticker"], "indicator_name": "rsi", "latest_value": 62} for row in composites]})
    write_json(Path(input_files["technical_directional_alignment_json"]), {"alignments": alignments})
    write_json(Path(input_files["directional_signals_json"]), {"signals": directional})
    write_json(Path(input_files["directional_signal_summary_json"]), {"signal_counts": {"BUY": 1}})
    write_json(Path(input_files["brain_v2_top_25_json"]), brain)
    write_json(Path(input_files["candidate_outcomes_json"]), {"outcomes": []})
    write_json(Path(input_files["outcome_summary_json"]), {"completed": 0})
    write_json(Path(input_files["freshness_json"]), {"candidate_freshness": []})
    write_json(Path(input_files["sector_watchlists_json"]), {"items": sectors})


def make_composite(
    ticker: str = "ABC",
    *,
    label: str = "Strong Technical Confirmation",
    subtype: str = "Clean",
    risks: list[str] | None = None,
    conflicts: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "ticker": ticker,
        "company_name": f"{ticker} Inc.",
        "technical_confirmation_label": label,
        "technical_confirmation_subtype": subtype,
        "technical_composite_score": 82.0,
        "trend_score": 86.0,
        "momentum_score": 78.0,
        "volume_confirmation_score": 72.0,
        "volatility_risk_score": 25.0,
        "top_negative_technical_factors": risks or [],
        "technical_conflicts": conflicts or [],
    }


def make_signal(ticker: str = "ABC") -> dict[str, Any]:
    return {
        "ticker": ticker,
        "trend_signals": ["price_above_sma_50", "macd_positive"],
        "momentum_signals": ["momentum_healthy"],
        "volume_signals": ["cmf_positive"],
        "volatility_signals": [],
        "technical_risks": [],
    }


def completed_window(event_id: str = "2026-01-02:ABC", ticker: str = "ABC", *, forward_return: float = 0.05, max_drawdown: float = -0.02, window_name: str = "one_day") -> dict[str, Any]:
    return {
        "event_id": event_id,
        "ticker": ticker,
        "event_date": "2026-01-02",
        "window_name": window_name,
        "trading_days": 1,
        "entry_price": 101.0,
        "target_price": 106.0,
        "target_date": "2026-01-03",
        "forward_return": forward_return,
        "max_gain": max(forward_return, 0.0),
        "max_drawdown": max_drawdown,
        "status": "completed",
        "source": "test",
    }
