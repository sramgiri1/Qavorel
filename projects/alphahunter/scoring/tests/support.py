from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path

SCORING_DIR = Path(__file__).resolve().parents[1]
ALPHAHUNTER_DIR = SCORING_DIR.parent
PROVIDERS_DIR = ALPHAHUNTER_DIR / "providers"

for path in [SCORING_DIR, PROVIDERS_DIR]:
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from scoring_config import DEFAULT_SCORING_CONFIG_PATH, load_component_definitions, load_industry_tailwind_rules, load_scoring_config
from scoring_types import ScoreInputBundle, ScoringContext

GENERATED_AT = "2026-05-30T16:00:00Z"
FIXTURES_DIR = SCORING_DIR / "fixtures"


def fixture_signals() -> list[dict]:
    return json.loads((FIXTURES_DIR / "mock_scoring_input_signals.json").read_text(encoding="utf-8"))


def fixture_universe() -> list[dict]:
    return json.loads((FIXTURES_DIR / "mock_scoring_input_universe.json").read_text(encoding="utf-8"))


def signals_by_name() -> dict[str, dict]:
    return {signal["signal_name"]: deepcopy(signal) for signal in fixture_signals()}


def context() -> ScoringContext:
    config = load_scoring_config(DEFAULT_SCORING_CONFIG_PATH)
    return ScoringContext(
        generated_at=GENERATED_AT,
        score_name=config["score_name"],
        score_version=config["score_version"],
        calculation_version=config["calculation_version"],
        component_definitions=load_component_definitions(),
        scoring_config=config,
        industry_tailwind_rules=load_industry_tailwind_rules(),
    )


def bundle() -> ScoreInputBundle:
    universe_record = deepcopy(fixture_universe()[0])
    grouped = signals_by_name()
    return ScoreInputBundle(
        ticker=universe_record["ticker"],
        company_id=universe_record["company_id"],
        universe_record=universe_record,
        signals_by_name=grouped,
        signal_quality_summary={
            "total_signals": len(grouped),
            "valid_signals": sum(1 for signal in grouped.values() if not signal.get("error_state", {}).get("has_error")),
            "structured_error_count": sum(1 for signal in grouped.values() if signal.get("error_state", {}).get("has_error")),
        },
        source_references=[signal["source_reference"] for signal in grouped.values()],
    )


def set_signal_value(input_bundle: ScoreInputBundle, signal_name: str, value):
    signal = input_bundle.signals_by_name[signal_name]
    signal["value"]["reported_value"] = value
    signal["value"]["normalized_value"] = value
    signal["error_state"] = {"has_error": False}
    signal["data_quality"]["quality_status"] = "valid"
    signal["data_quality"]["missing_fields"] = []


def remove_signal(input_bundle: ScoreInputBundle, signal_name: str) -> None:
    input_bundle.signals_by_name.pop(signal_name, None)


def make_temp_config(temp_dir: str | Path) -> Path:
    temp_path = Path(temp_dir)
    universe_path = temp_path / "latest_universe.json"
    signals_path = temp_path / "latest_signals.json"
    summary_path = temp_path / "latest_summary.json"
    config_path = temp_path / "scoring_config.json"
    universe_path.write_text(json.dumps(fixture_universe(), indent=2), encoding="utf-8")
    signals_path.write_text(json.dumps(fixture_signals(), indent=2), encoding="utf-8")
    summary_path.write_text(json.dumps({"universe_name": "mock_scoring_universe"}, indent=2), encoding="utf-8")
    config = load_scoring_config(DEFAULT_SCORING_CONFIG_PATH)
    config["universe_file"] = str(universe_path)
    config["signal_file"] = str(signals_path)
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config_path

