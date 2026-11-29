#!/usr/bin/env python3
"""Offline smoke test for the AlphaHunter universe builder."""

from __future__ import annotations

import sys
from pathlib import Path

UNIVERSE_DIR = Path(__file__).resolve().parents[1]
if str(UNIVERSE_DIR) not in sys.path:
    sys.path.insert(0, str(UNIVERSE_DIR))

from universe_builder import build_universe
from universe_config import DEFAULT_CONFIG_PATH


EXPECTED_EXCLUSIONS = {
    "MOCKETF": "security_type_excluded",
    "MOCKB": "security_type_excluded",
    "MOCKWARRANT": "security_type_excluded",
    "MOCKINACTIVE": "inactive_security",
    "MOCKOTC": "exchange_excluded",
    "MOCKSMALL": "market_cap_below_min",
    "MOCKBIG": "market_cap_above_max",
    "MOCKPENNY": "share_price_below_min",
    "MOCKLOWVOL": "dollar_volume_below_min",
    "MOCKSHORT": "insufficient_price_history",
    "MOCKNOCOMPANY": "missing_company_profile",
    "MOCKNOSECURITY": "missing_security_record",
    "UNKNOWN": "provider_no_data",
}


def main() -> int:
    result = build_universe(DEFAULT_CONFIG_PATH)
    included = {record.ticker for record in result.included_records}
    excluded_reasons = {
        record.ticker: {reason["reason_code"] for reason in record.exclusion_reasons}
        for record in result.excluded_records
    }

    failures: list[str] = []
    if "TEST" not in included:
        failures.append("TEST was expected to be included.")
    if "MOCKA" not in included:
        failures.append("MOCKA was expected to be included.")
    for ticker, expected_reason in EXPECTED_EXCLUSIONS.items():
        if expected_reason not in excluded_reasons.get(ticker, set()):
            failures.append(f"{ticker} missing expected exclusion reason {expected_reason}.")

    if failures:
        print("Universe smoke test failed.")
        for failure in failures:
            print(f"FAIL {failure}")
        return 1

    print("Universe smoke test passed without live API calls.")
    print(f"Included: {sorted(included)}")
    print(f"Excluded: {sorted(excluded_reasons)}")
    print(f"Audit: {result.audit_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
