#!/usr/bin/env python3
"""Validate AlphaHunter example JSON files against their matching schemas."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from validate_schema import EXAMPLES_DIR, SCHEMAS_DIR, ValidationError, load_json, validate_instance


def matching_schema_path(example_path: Path) -> Path:
    schema_name = example_path.name.replace(".example.json", ".schema.json")
    return SCHEMAS_DIR / schema_name


def validate_example_file(example_path: Path) -> None:
    schema_path = matching_schema_path(example_path)
    if not schema_path.exists():
        raise ValidationError(f"{example_path.name}: missing matching schema {schema_path.name}")
    instance = load_json(example_path)
    schema = load_json(schema_path)
    validate_instance(instance, schema, current_schema=schema)


def validate_all_examples() -> list[str]:
    example_paths = sorted(EXAMPLES_DIR.glob("*.example.json"))
    if not example_paths:
        raise ValidationError("No example files found.")

    passed: list[str] = []
    for example_path in example_paths:
        validate_example_file(example_path)
        passed.append(example_path.name)
    return passed


def main() -> int:
    try:
        passed = validate_all_examples()
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        print(f"FAIL example validation: {exc}", file=sys.stderr)
        return 1

    for name in passed:
        print(f"PASS {name}")
    print(f"Validated {len(passed)} example files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
