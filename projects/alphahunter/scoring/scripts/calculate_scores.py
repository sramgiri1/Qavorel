#!/usr/bin/env python3
"""Calculate AlphaHunter Alpha Score v1."""

from __future__ import annotations

import sys
from pathlib import Path

SCORING_DIR = Path(__file__).resolve().parents[1]
if str(SCORING_DIR) not in sys.path:
    sys.path.insert(0, str(SCORING_DIR))

from scoring_config import DEFAULT_SCORING_CONFIG_PATH
from scoring_engine import calculate_scores


def main() -> int:
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SCORING_CONFIG_PATH
    result = calculate_scores(config_path)
    print(f"Score run generated at: {result.generated_at}")
    print(f"Universe: {result.universe_name}")
    print(f"Total tickers: {result.total_tickers}")
    print(f"Scored tickers: {result.scored_tickers}")
    print(f"Partial tickers: {result.partial_tickers}")
    print(f"Failed tickers: {result.failed_tickers}")
    print("Output files:")
    for name, path in sorted(result.output_paths.items()):
        print(f"  {name}: {path}")
    return 0 if not result.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

