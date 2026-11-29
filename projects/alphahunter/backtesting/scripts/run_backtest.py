"""CLI for running AlphaHunter fixture/file backtests."""

from __future__ import annotations

import sys
from pathlib import Path

BACKTESTING_DIR = Path(__file__).resolve().parents[1]
if str(BACKTESTING_DIR) not in sys.path:
    sys.path.insert(0, str(BACKTESTING_DIR))

from backtest_config import DEFAULT_BACKTEST_CONFIG_PATH
from backtest_engine import run_backtest


def main() -> int:
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_BACKTEST_CONFIG_PATH
    result = run_backtest(config_path=config_path)
    print("AlphaHunter Backtest")
    print(f"Generated at: {result.generated_at}")
    print(f"Backtest: {result.backtest_name}")
    print(f"Strategies: {len(result.strategies)}")
    print(f"Validation status: {result.validation_status}")
    print(f"Audit path: {result.audit_path}")
    return 0 if result.validation_status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
