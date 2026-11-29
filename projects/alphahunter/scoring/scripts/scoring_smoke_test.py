#!/usr/bin/env python3
"""Offline smoke test for Alpha Score v1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCORING_DIR = Path(__file__).resolve().parents[1]
if str(SCORING_DIR) not in sys.path:
    sys.path.insert(0, str(SCORING_DIR))

from score_explanation import contains_disallowed_language
from scoring_config import DEFAULT_SCORING_CONFIG_PATH
from scoring_engine import calculate_scores

REQUIRED_COMPONENTS = {
    "growth",
    "acceleration",
    "profitability",
    "technical_momentum",
    "volume_accumulation",
    "valuation_reasonableness",
    "industry_tailwind",
    "risk_penalty",
}


def main() -> int:
    result = calculate_scores(
        DEFAULT_SCORING_CONFIG_PATH,
        generated_at="2026-05-30T16:00:00Z",
    )
    test_scores = [score for score in result.scores if score["ticker"] == "TEST"]
    if not test_scores:
        print("FAIL no TEST score generated")
        return 1
    test_score = test_scores[0]
    components = {component["component_name"] for component in test_score["component_scores"]}
    missing_components = sorted(REQUIRED_COMPONENTS - components)
    if missing_components:
        print(f"FAIL missing components: {missing_components}")
        return 1
    if not 0 <= test_score["total_score"] <= 100:
        print(f"FAIL total score out of range: {test_score['total_score']}")
        return 1
    text = json.dumps(result.scores) + json.dumps(result.errors)
    if contains_disallowed_language(text):
        print("FAIL disallowed recommendation language detected")
        return 1
    print("AlphaHunter Scoring Smoke Test")
    print(f"Generated at: {result.generated_at}")
    print(f"Scores generated: {len(result.scores)}")
    print(f"TEST score: {test_score['total_score']:.2f}")
    print("PASS Alpha Score v1 smoke test")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

