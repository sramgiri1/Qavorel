"""CLI for building AlphaHunter evidence packages."""

from __future__ import annotations

import sys
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parents[1]
if str(EVIDENCE_DIR) not in sys.path:
    sys.path.insert(0, str(EVIDENCE_DIR))

from evidence_builder import EvidenceBuilder
from evidence_config import DEFAULT_EVIDENCE_CONFIG_PATH


def main() -> int:
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_EVIDENCE_CONFIG_PATH
    result = EvidenceBuilder(config_path=config_path).build()
    print("AlphaHunter Evidence Package Build")
    print(f"Generated at: {result.generated_at}")
    print(f"Tickers requested: {result.total_tickers}")
    print(f"Packages created: {result.packages_created}")
    print(f"Packages failed: {result.packages_failed}")
    print(f"Audit path: {result.audit_path}")
    return 0 if result.packages_failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
