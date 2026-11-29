from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

SIGNALS_DIR = Path(__file__).resolve().parents[1]
ALPHAHUNTER_DIR = SIGNALS_DIR.parent
PROVIDERS_DIR = ALPHAHUNTER_DIR / "providers"

for path in [SIGNALS_DIR, PROVIDERS_DIR]:
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from adapters.mock_provider import MockProvider
from signal_config import DEFAULT_SIGNAL_CONFIG_PATH, load_signal_config, load_signal_definitions
from signal_types import SignalCalculationContext, SignalInputBundle

GENERATED_AT = "2026-05-30T15:00:00Z"


def mock_provider() -> MockProvider:
    return MockProvider(config={"extra_fixture_dir": str(SIGNALS_DIR / "fixtures")})


def context() -> SignalCalculationContext:
    config = load_signal_config(DEFAULT_SIGNAL_CONFIG_PATH)
    return SignalCalculationContext(
        generated_at=GENERATED_AT,
        calculation_version=config["calculation_version"],
        signal_definitions=load_signal_definitions(),
        price_lookbacks=config["price_lookbacks"],
        fundamental_lookbacks=config["fundamental_lookbacks"],
        risk_thresholds=config["risk_thresholds"],
        provider_name="mock",
    )


def bundle(symbol: str = "TEST") -> SignalInputBundle:
    provider = mock_provider()
    company = provider.get_company_profile(symbol)
    security = provider.get_security(symbol)
    prices = provider.get_price_history(symbol, "1900-01-01", "2999-12-31")
    quarters = provider.get_quarterly_fundamentals(symbol)
    annuals = provider.get_annual_fundamentals(symbol)
    universe_record = {
        "ticker": symbol,
        "company_id": f"company_{symbol}",
        "security_id": f"security_{symbol}_common",
        "included": True,
        "company_name": "Test Systems Inc.",
        "sector": "Technology",
        "market_cap_bucket": "small_cap",
        "source_references": [],
    }
    return SignalInputBundle(
        ticker=symbol,
        company=company.data if company.success else None,
        security=security.data if security.success else None,
        daily_prices=prices.data if prices.success else [],
        quarterly_fundamentals=quarters.data if quarters.success else [],
        annual_fundamentals=annuals.data if annuals.success else [],
        universe_record=universe_record,
        source_references=[],
    )


def cloned_bundle(symbol: str = "TEST") -> SignalInputBundle:
    original = bundle(symbol)
    return SignalInputBundle(
        ticker=original.ticker,
        company=deepcopy(original.company),
        security=deepcopy(original.security),
        daily_prices=deepcopy(original.daily_prices),
        quarterly_fundamentals=deepcopy(original.quarterly_fundamentals),
        annual_fundamentals=deepcopy(original.annual_fundamentals),
        universe_record=deepcopy(original.universe_record),
        source_references=deepcopy(original.source_references),
    )


def metric_set(record: dict[str, Any], field: str, value: Any) -> None:
    record[field]["reported_value"] = value
    record[field]["normalized_value"] = value


def make_temp_signal_config(temp_dir: str | Path) -> Path:
    temp_path = Path(temp_dir)
    universe_path = temp_path / "latest_universe.json"
    summary_path = temp_path / "latest_summary.json"
    config_path = temp_path / "signal_config.json"
    universe_record = {
        "ticker": "TEST",
        "company_id": "company_TEST",
        "security_id": "security_TEST_common",
        "company_name": "Test Systems Inc.",
        "sector": "Technology",
        "market_cap_bucket": "small_cap",
        "included": True,
        "source_references": [],
    }
    universe_path.write_text(json.dumps([universe_record], indent=2), encoding="utf-8")
    summary_path.write_text(json.dumps({"universe_name": "mock_test_universe"}, indent=2), encoding="utf-8")
    config = load_signal_config(DEFAULT_SIGNAL_CONFIG_PATH)
    config["universe_file"] = str(universe_path)
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config_path

