from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.universe.universe_config import load_universe_config


def base_record(**overrides: Any) -> dict[str, Any]:
    record = {
        "ticker": "TEST",
        "company_name": "Test Systems",
        "exchange": "NASDAQ",
        "sector": "Technology",
        "industry": "Software",
        "security_type": "Common Stock",
        "latest_price": 20.0,
        "market_cap": 2_000_000_000,
        "average_dollar_volume_30d": 25_000_000,
        "price_history_days": 252,
        "provider_quality_score": 0.85,
        "provider_quality_band": "high",
        "provider_sources": {},
        "missing_fields": [],
        "warnings": [],
        "errors": [],
        "source": "test",
        "notes": "",
        "manually_included": False,
        "manually_excluded": False,
        "persistent_exclusion": False,
    }
    record.update(overrides)
    return record


def mock_enrichment() -> dict[str, dict[str, Any]]:
    return {
        "TEST": base_record(),
        "MOCK": base_record(ticker="MOCK", company_name="Mock Robotics", sector="Industrials"),
        "LOW": base_record(ticker="LOW", average_dollar_volume_30d=1_000_000),
        "ETF": base_record(ticker="ETF", company_name="Example ETF Fund"),
        "FAIL": base_record(ticker="FAIL", errors=["mock provider failure"]),
    }


def write_universe_fixture(temp: Path) -> Path:
    base = temp / "base.csv"
    expanded = temp / "expanded.csv"
    include = temp / "manual_include.csv"
    exclude = temp / "manual_exclude.csv"
    persistent = temp / "persistent_exclusions.csv"
    rules = temp / "universe_rules.json"
    sector = temp / "sector_targets.json"
    run_log = temp / "run_log.json"
    base.write_text("ticker,name_optional\nTEST,Test Systems\nMOCK,Mock Robotics\nTEST,Duplicate\n", encoding="utf-8")
    expanded.write_text("ticker,name_optional,source,notes\nLOW,Low Liquidity,fixture,\nETF,Example ETF Fund,fixture,\n", encoding="utf-8")
    include.write_text("ticker,reason,added_at,notes\nMANUAL,manual,2026-01-01,manual include\n", encoding="utf-8")
    exclude.write_text("ticker,reason,added_at,notes\nEXCL,manual,2026-01-01,manual exclude\n", encoding="utf-8")
    persistent.write_text("ticker,reason,first_excluded_at,last_seen_at,exclusion_count,notes\nPERS,repeat,2026-01-01,2026-01-02,4,persistent\n", encoding="utf-8")
    rules.write_text(json.dumps({
        "excluded_security_keywords": ["ETF", "Fund", "Preferred", "Warrant", "Rights", "Unit", "Acquisition Corp", "SPAC"],
        "excluded_ticker_patterns": [".W", ".U", "-W", "-U"],
        "allowed_exchanges": ["NASDAQ", "NYSE", "AMEX"],
        "excluded_exchanges": ["OTC", "PINK"],
    }), encoding="utf-8")
    sector.write_text(json.dumps({}), encoding="utf-8")
    run_log.write_text(json.dumps({}), encoding="utf-8")
    config = load_universe_config()
    config["input_files"].update({
        "base_seed_csv": str(base),
        "expanded_seed_csv": str(expanded),
        "manual_include_csv": str(include),
        "manual_exclude_csv": str(exclude),
        "persistent_exclusions_csv": str(persistent),
        "universe_rules_json": str(rules),
        "sector_targets_json": str(sector),
        "run_log_json": str(run_log),
    })
    out = temp / "universe"
    config["output"] = {
        "universe_dir": str(out),
        "final_universe_csv": str(out / "final_universe.csv"),
        "final_compat_universe_csv": str(out / "final_universe_compat.csv"),
        "final_universe_json": str(out / "final_universe.json"),
        "eligible_universe_csv": str(out / "eligible_universe.csv"),
        "excluded_universe_json": str(out / "excluded_universe.json"),
        "universe_summary_json": str(out / "universe_summary.json"),
        "universe_report_md": str(out / "universe_report.md"),
        "enriched_candidates_json": str(out / "enriched_candidates.json"),
    }
    config["enrichment"]["enabled"] = True
    config["enrichment"]["use_provider_router"] = False
    path = temp / "universe_config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path
