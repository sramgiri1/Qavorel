from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path

BACKTESTING_DIR = Path(__file__).resolve().parents[1]
for path in [BACKTESTING_DIR]:
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from backtest_config import DEFAULT_BACKTEST_CONFIG_PATH, load_backtest_config, load_strategy_definitions, resolve_path

GENERATED_AT = "2026-05-30T18:00:00Z"
FIXTURES_DIR = BACKTESTING_DIR / "fixtures"


def fixture(name: str):
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def config() -> dict:
    return load_backtest_config(DEFAULT_BACKTEST_CONFIG_PATH)


def strategy_definitions() -> dict:
    return load_strategy_definitions()


def universe_snapshots() -> list[dict]:
    return fixture("mock_historical_universe_snapshots.json")


def signal_snapshots() -> list[dict]:
    return fixture("mock_historical_signal_snapshots.json")


def score_snapshots() -> list[dict]:
    return fixture("mock_historical_score_snapshots.json")


def price_history() -> dict[str, list[dict]]:
    return fixture("mock_historical_price_history.json")


def benchmark_prices() -> list[dict]:
    return fixture("mock_benchmark_price_history.json")


def make_temp_config(temp_dir: str | Path) -> Path:
    temp = Path(temp_dir)
    cfg = deepcopy(config())
    for key, filename in [
        ("universe_snapshots_file", "mock_historical_universe_snapshots.json"),
        ("signal_snapshots_file", "mock_historical_signal_snapshots.json"),
        ("score_snapshots_file", "mock_historical_score_snapshots.json"),
        ("price_history_file", "mock_historical_price_history.json"),
        ("benchmark_price_file", "mock_benchmark_price_history.json"),
    ]:
        destination = temp / filename
        destination.write_text((FIXTURES_DIR / filename).read_text(encoding="utf-8"), encoding="utf-8")
        cfg[key] = str(destination)
    path = temp / "backtest_config.json"
    path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return path
