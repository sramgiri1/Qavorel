#!/usr/bin/env python3
"""Offline smoke test for the AlphaHunter signal engine."""

from __future__ import annotations

import sys
from pathlib import Path

SIGNALS_DIR = Path(__file__).resolve().parents[1]
ALPHAHUNTER_DIR = SIGNALS_DIR.parent
UNIVERSE_DIR = ALPHAHUNTER_DIR / "universe"

for path in [SIGNALS_DIR, UNIVERSE_DIR]:
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from signal_config import DEFAULT_SIGNAL_CONFIG_PATH
from signal_engine import calculate_signals

REQUIRED_TEST_SIGNALS = {
    "revenue_growth_yoy",
    "revenue_growth_acceleration_3q",
    "price_above_50dma",
    "relative_volume_30d",
    "price_to_sales_ttm",
    "gross_margin",
    "debt_to_equity",
    "negative_free_cash_flow_flag",
}


def main() -> int:
    result = calculate_signals(
        DEFAULT_SIGNAL_CONFIG_PATH,
        generated_at="2026-05-30T15:00:00Z",
    )
    by_name = {
        signal["signal_name"]: signal
        for signal in result.signals
        if signal["ticker"] == "TEST"
    }
    missing = sorted(REQUIRED_TEST_SIGNALS - set(by_name))
    errored = sorted(
        name
        for name in REQUIRED_TEST_SIGNALS
        if name in by_name and by_name[name]["error_state"].get("has_error")
    )

    print("AlphaHunter Signal Smoke Test")
    print(f"Generated at: {result.generated_at}")
    print(f"Signals generated: {len(result.signals)}")
    print(f"Output files: {len(result.output_paths)}")
    if missing:
        print(f"FAIL missing representative TEST signals: {missing}")
        return 1
    if errored:
        print(f"FAIL representative TEST signals returned errors: {errored}")
        return 1
    print("PASS representative TEST signals exist and validate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

