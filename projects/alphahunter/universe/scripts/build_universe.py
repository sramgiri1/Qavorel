#!/usr/bin/env python3
"""Build the AlphaHunter eligible stock universe."""

from __future__ import annotations

import sys
from pathlib import Path

UNIVERSE_DIR = Path(__file__).resolve().parents[1]
if str(UNIVERSE_DIR) not in sys.path:
    sys.path.insert(0, str(UNIVERSE_DIR))

from universe_builder import build_universe
from universe_config import DEFAULT_CONFIG_PATH


def main() -> int:
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CONFIG_PATH
    result = build_universe(config_path)
    print(f"Universe: {result.universe_name}")
    print(f"Generated at: {result.generated_at}")
    print(f"Provider: {result.provider_name}")
    print(f"Total candidates: {result.total_candidates}")
    print(f"Included: {result.included_count}")
    print(f"Excluded: {result.excluded_count}")
    print("Output files:")
    for name, path in sorted(result.output_paths.items()):
        print(f"  {name}: {path}")
    return 0 if not result.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
