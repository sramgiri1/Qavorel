#!/usr/bin/env python3
"""Calculate AlphaHunter raw signals."""

from __future__ import annotations

import sys
from pathlib import Path

SIGNALS_DIR = Path(__file__).resolve().parents[1]
if str(SIGNALS_DIR) not in sys.path:
    sys.path.insert(0, str(SIGNALS_DIR))

from signal_config import DEFAULT_SIGNAL_CONFIG_PATH
from signal_engine import calculate_signals


def main() -> int:
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SIGNAL_CONFIG_PATH
    result = calculate_signals(config_path)
    print(f"Signal run generated at: {result.generated_at}")
    print(f"Universe: {result.universe_name}")
    print(f"Total tickers: {result.total_tickers}")
    print(f"Successful tickers: {result.successful_tickers}")
    print(f"Partial tickers: {result.partial_tickers}")
    print(f"Failed tickers: {result.failed_tickers}")
    print(f"Signals: {len(result.signals)}")
    print("Output files:")
    for name, path in sorted(result.output_paths.items()):
        print(f"  {name}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

