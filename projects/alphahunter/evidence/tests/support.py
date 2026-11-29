from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parents[1]
ALPHAHUNTER_DIR = EVIDENCE_DIR.parent
PROVIDERS_DIR = ALPHAHUNTER_DIR / "providers"

for path in [EVIDENCE_DIR, PROVIDERS_DIR]:
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from evidence_config import DEFAULT_EVIDENCE_CONFIG_PATH, load_evidence_config
from evidence_types import EvidenceInputBundle

GENERATED_AT = "2026-05-30T17:00:00Z"
FIXTURES_DIR = EVIDENCE_DIR / "fixtures"


def fixture_scores() -> list[dict]:
    return json.loads((FIXTURES_DIR / "mock_evidence_input_scores.json").read_text(encoding="utf-8"))


def fixture_signals() -> list[dict]:
    return json.loads((FIXTURES_DIR / "mock_evidence_input_signals.json").read_text(encoding="utf-8"))


def fixture_universe() -> list[dict]:
    return json.loads((FIXTURES_DIR / "mock_evidence_input_universe.json").read_text(encoding="utf-8"))


def expected_package() -> dict:
    return json.loads((FIXTURES_DIR / "mock_expected_evidence_package.json").read_text(encoding="utf-8"))


def score_for_ticker(ticker: str = "TEST") -> dict:
    for score in fixture_scores():
        if score["ticker"] == ticker:
            return deepcopy(score)
    raise AssertionError(f"Missing fixture score for {ticker}")


def universe_for_ticker(ticker: str = "TEST") -> dict:
    for record in fixture_universe():
        if record["ticker"] == ticker:
            return deepcopy(record)
    return {}


def signals_by_name(ticker: str = "TEST") -> dict[str, dict]:
    return {
        signal["signal_name"]: deepcopy(signal)
        for signal in fixture_signals()
        if signal["ticker"] == ticker
    }


def bundle(ticker: str = "TEST") -> EvidenceInputBundle:
    signals = signals_by_name(ticker)
    return EvidenceInputBundle(
        ticker=ticker,
        company_id=score_for_ticker(ticker)["company_id"],
        universe_record=universe_for_ticker(ticker),
        score_record=score_for_ticker(ticker),
        signals_by_name=signals,
        source_references=[signal["source_reference"] for signal in signals.values() if signal.get("source_reference")],
    )


def make_temp_config(temp_dir: str | Path) -> Path:
    temp_path = Path(temp_dir)
    score_path = temp_path / "latest_scores.json"
    top_path = temp_path / "top_50.json"
    signal_path = temp_path / "latest_signals.json"
    universe_path = temp_path / "latest_universe.json"
    config_path = temp_path / "evidence_config.json"
    score_path.write_text(json.dumps(fixture_scores(), indent=2), encoding="utf-8")
    top_path.write_text(json.dumps(fixture_scores(), indent=2), encoding="utf-8")
    signal_path.write_text(json.dumps(fixture_signals(), indent=2), encoding="utf-8")
    universe_path.write_text(json.dumps(fixture_universe(), indent=2), encoding="utf-8")
    config = load_evidence_config(DEFAULT_EVIDENCE_CONFIG_PATH)
    config["score_file"] = str(score_path)
    config["top_score_file"] = str(top_path)
    config["signal_file"] = str(signal_path)
    config["universe_file"] = str(universe_path)
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config_path
