from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def history(days: int = 160, start: float = 100.0) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx in range(days):
        price = start + idx * 0.5
        rows.append(
            {
                "date": f"2026-01-{(idx % 28) + 1:02d}" if idx < 28 else f"2026-{((idx // 28) % 12) + 1:02d}-{(idx % 28) + 1:02d}",
                "open": price - 0.2,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price,
                "adjusted_close": price,
                "volume": 1000000 + idx,
            }
        )
    return rows


def write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def sample_signal(ticker: str = "ABC", signal: str = "BUY") -> dict[str, Any]:
    return {
        "ticker": ticker,
        "company_name": "ABC Inc.",
        "signal": signal,
        "brain_v2_score": 76.0,
        "confidence": 0.72,
        "risk_flags": ["partial_data_fetch_warning"],
        "moderate_risks": [],
        "positive_drivers": ["breakout confirmation", "volume surge confirmation"],
    }


def sample_technical(ticker: str = "ABC", label: str = "Positive Technical Confirmation") -> dict[str, Any]:
    return {
        "ticker": ticker,
        "company_name": "ABC Inc.",
        "technical_confirmation_label": label,
        "technical_confirmation_subtype": "Clean" if "Risk" not in label else "With Risk",
        "technical_composite_score": 78.0,
        "trend_score": 80.0,
        "volume_confirmation_score": 70.0,
        "top_positive_technical_factors": ["price_above_sma_50", "volume_confirmed"],
        "top_negative_technical_factors": [],
    }


def config(root: Path) -> dict[str, Any]:
    cache = root / "cache"
    return {
        "enabled": True,
        "mode": "local_outputs_only",
        "input_files": {
            "directional_signals_json": str(root / "directional.json"),
            "technical_signals_json": str(root / "technical.json"),
            "sector_watchlists_json": str(root / "sectors.json"),
            "freshness_json": str(root / "freshness.json"),
            "news_catalysts_json": str(root / "catalysts.json"),
            "provider_cache_dir": str(cache),
        },
        "output": {
            "research_plans_json": str(root / "plans.json"),
            "research_plans_md": str(root / "plans.md"),
            "research_plan_summary_json": str(root / "summary.json"),
        },
        "price_levels": {"minimum_price_history_days": 120, "require_fresh_price": True, "use_adjusted_close": True, "fallback_to_close": True, "atr_window": 14, "round_price_decimals": 2},
        "entry_rules": {"breakout_buffer_atr": 0.1, "entry_zone_width_atr": 0.5, "pullback_zone_atr": 1.0, "retest_zone_width_atr": 0.25, "allow_breakout_entry": True, "allow_pullback_entry": True, "allow_retest_entry": True},
        "target_rules": {"target_1_r_multiple": 1.0, "target_2_r_multiple": 2.0, "stretch_target_r_multiple": 3.0, "prefer_resistance_targets": True},
        "invalidation_rules": {"default_atr_multiple": 1.5, "overextended_atr_multiple": 2.0, "support_buffer_atr": 0.25, "wide_risk_range_threshold_atr": 3.0},
        "plan_generation": {"generate_for_signals": ["STRONG_BUY", "BUY", "WATCH", "SELL_REVIEW", "NEEDS_REVIEW"], "skip_signals": ["DATA_BLOCKED"], "risk_only_for_signals": ["AVOID"]},
    }


def write_minimal_inputs(root: Path, ticker: str = "ABC", signal: str = "BUY") -> dict[str, Any]:
    cfg = config(root)
    write_json(Path(cfg["input_files"]["directional_signals_json"]), {"signals": [sample_signal(ticker, signal)]})
    write_json(Path(cfg["input_files"]["technical_signals_json"]), {"signals": [], "composites": [sample_technical(ticker)]})
    write_json(Path(cfg["input_files"]["sector_watchlists_json"]), {"sectors": [{"sector_group": "Software", "candidate_count": 1, "items": [{"ticker": ticker, "sector_group": "Software"}]}]})
    write_json(Path(cfg["input_files"]["freshness_json"]), {"candidate_freshness": [{"ticker": ticker, "price_stale": False, "stale_critical_data": False}]})
    write_json(Path(cfg["input_files"]["news_catalysts_json"]), {"catalysts": []})
    write_json(Path(cfg["input_files"]["provider_cache_dir"]) / f"yfinance_{ticker}_all_1y.json", {"ticker": ticker, "data": {"price_history": history()}})
    return cfg

