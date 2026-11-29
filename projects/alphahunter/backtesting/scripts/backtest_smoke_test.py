"""Smoke test for AlphaHunter Phase 10 backtesting."""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path
from unittest.mock import patch

BACKTESTING_DIR = Path(__file__).resolve().parents[1]
if str(BACKTESTING_DIR) not in sys.path:
    sys.path.insert(0, str(BACKTESTING_DIR))

from backtest_config import DEFAULT_BACKTEST_CONFIG_PATH
from backtest_engine import run_backtest
from result_validator import contains_recommendation_language


def main() -> int:
    with patch.object(socket, "socket", side_effect=AssertionError("network call attempted")):
        result = run_backtest(config_path=DEFAULT_BACKTEST_CONFIG_PATH, generated_at="2026-05-30T18:00:00Z")
    result_dict = result.to_dict()
    checks = {
        "top alpha strategy ran": any(strategy["strategy_name"] == "top_alpha_score" for strategy in result_dict["strategies"]),
        "component strategy ran": any(strategy["strategy_name"] == "top_growth_score" for strategy in result_dict["strategies"]),
        "equity curve exists": all(strategy["equity_curve"] for strategy in result_dict["strategies"]),
        "trades exist": any(strategy["trades"] for strategy in result_dict["strategies"]),
        "benchmark comparison exists": bool(result_dict["benchmark"]),
        "audit file exists": bool(result.audit_path and Path(result.audit_path).exists()),
        "validation passed": result.validation_status == "passed",
        "no recommendation language": not contains_recommendation_language(json.dumps(result_dict)),
    }
    print("AlphaHunter Backtest Smoke Test")
    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'} - {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
