#!/usr/bin/env python3
"""Offline provider smoke test for Phase 2."""

from __future__ import annotations

import sys
from pathlib import Path

PROVIDERS_DIR = Path(__file__).resolve().parents[1]
if str(PROVIDERS_DIR) not in sys.path:
    sys.path.insert(0, str(PROVIDERS_DIR))

from provider_registry import build_default_registry
from provider_types import ProviderStatus


def main() -> int:
    registry = build_default_registry()
    provider = registry.get_default_provider()
    symbol = "TEST"
    checks = [
        ("company_profile", provider.get_company_profile(symbol)),
        ("security", provider.get_security(symbol)),
        ("price_history", provider.get_price_history(symbol, "2026-05-28", "2026-05-29")),
        ("quarterly_fundamentals", provider.get_quarterly_fundamentals(symbol)),
        ("annual_fundamentals", provider.get_annual_fundamentals(symbol)),
        ("earnings_events", provider.get_earnings_events(symbol)),
        ("earnings_transcripts", provider.get_earnings_transcripts(symbol)),
        ("news", provider.get_news(symbol, "2026-05-01", "2026-05-30")),
        ("analyst_events", provider.get_analyst_events(symbol)),
        ("institutional_holdings", provider.get_institutional_holdings(symbol)),
        ("insider_transactions", provider.get_insider_transactions(symbol)),
    ]

    failed = False
    print(f"Provider smoke test using default provider: {provider.provider_name}")
    for name, result in checks:
        if result.success and result.status == ProviderStatus.SUCCESS:
            print(
                f"PASS {name}: normalized={result.normalized_record_count} "
                f"raw={result.raw_record_count}"
            )
        else:
            failed = True
            print(f"FAIL {name}: status={result.status.value} errors={result.errors}")

    if failed:
        print("Provider smoke test failed.")
        return 1

    print("Provider smoke test passed without live API calls.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
