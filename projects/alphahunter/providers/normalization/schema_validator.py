"""Validate provider-normalized records against Phase 1 schemas."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROVIDERS_DIR = Path(__file__).resolve().parents[1]
ALPHAHUNTER_DIR = PROVIDERS_DIR.parent
DATA_DIR = ALPHAHUNTER_DIR / "data"
DATA_VALIDATORS_DIR = DATA_DIR / "validators"
DATA_SCHEMAS_DIR = DATA_DIR / "schemas"

if str(DATA_VALIDATORS_DIR) not in sys.path:
    sys.path.insert(0, str(DATA_VALIDATORS_DIR))

from validate_schema import ValidationError, validate_instance


def schema_path(schema_name: str) -> Path:
    path = DATA_SCHEMAS_DIR / schema_name
    if not path.exists():
        raise FileNotFoundError(f"Phase 1 schema not found: {schema_name}")
    return path


def load_schema(schema_name: str) -> dict[str, Any]:
    with schema_path(schema_name).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def validate_record(record: dict[str, Any], schema_name: str) -> list[str]:
    schema = load_schema(schema_name)
    try:
        validate_instance(record, schema, current_schema=schema)
    except ValidationError as exc:
        return [str(exc)]
    return []


def validate_records(records: list[dict[str, Any]], schema_name: str) -> list[str]:
    errors: list[str] = []
    for index, record in enumerate(records):
        for error in validate_record(record, schema_name):
            errors.append(f"record[{index}]: {error}")
    return errors
