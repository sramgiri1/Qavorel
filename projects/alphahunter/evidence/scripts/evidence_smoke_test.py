"""Smoke test for AlphaHunter evidence package generation."""

from __future__ import annotations

import sys
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parents[1]
if str(EVIDENCE_DIR) not in sys.path:
    sys.path.insert(0, str(EVIDENCE_DIR))

from claim_builder import ClaimBuilder
from evidence_builder import EvidenceBuilder
from evidence_config import DEFAULT_EVIDENCE_CONFIG_PATH


def main() -> int:
    result = EvidenceBuilder(
        config_path=DEFAULT_EVIDENCE_CONFIG_PATH,
        generated_at="2026-05-30T17:00:00Z",
    ).build()
    packages = {package["ticker"]: package for package in result.evidence_packages}
    checks = {
        "TEST package created": "TEST" in packages,
        "source references present": bool(packages.get("TEST", {}).get("source_references")),
        "score evidence present": any("Alpha Score was" in item["claim"] for item in packages.get("TEST", {}).get("neutral_evidence", [])),
        "growth evidence present": any("revenue growth yoy" in item["claim"].lower() for item in packages.get("TEST", {}).get("positive_evidence", [])),
        "acceleration evidence present": any("acceleration" in item["claim"].lower() for item in packages.get("TEST", {}).get("positive_evidence", [])),
        "profitability evidence present": any("margin" in item["claim"].lower() or "return on equity" in item["claim"].lower() for item in packages.get("TEST", {}).get("positive_evidence", [])),
        "technical evidence present": any("technical momentum" in item["claim"].lower() for item in packages.get("TEST", {}).get("positive_evidence", [])),
        "volume evidence present": any("volume behavior" in item["claim"].lower() for item in packages.get("TEST", {}).get("positive_evidence", [])),
        "valuation evidence present": any("valuation reasonableness" in item["claim"].lower() for item in packages.get("TEST", {}).get("positive_evidence", [])),
        "tailwind evidence present": any("tailwind" in item["claim"].lower() for item in packages.get("TEST", {}).get("positive_evidence", []) + packages.get("TEST", {}).get("neutral_evidence", [])),
        "risk evidence present": bool(packages.get("TEST", {}).get("negative_evidence") or packages.get("TEST", {}).get("neutral_evidence")),
        "missing data captured for weak fixture": bool(packages.get("MOCKA", {}).get("missing_data")),
    }
    builder = ClaimBuilder()
    all_claims = [
        item["claim"]
        for package in packages.values()
        for section in ["positive_evidence", "negative_evidence", "neutral_evidence"]
        for item in package.get(section, [])
    ]
    checks["no recommendation language"] = not any(builder.banned_language_hits(claim) for claim in all_claims)
    checks["no package failures"] = result.packages_failed == 0

    print("AlphaHunter Evidence Smoke Test")
    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'} - {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
