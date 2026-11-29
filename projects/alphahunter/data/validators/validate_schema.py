#!/usr/bin/env python3
"""Validate AlphaHunter JSON schema files and required audit fields.

This validator intentionally uses only the Python standard library because the
repository does not currently define a dependency management pattern.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DATA_DIR = Path(__file__).resolve().parents[1]
SCHEMAS_DIR = DATA_DIR / "schemas"
EXAMPLES_DIR = DATA_DIR / "examples"

EXPECTED_SCHEMA_FILES = [
    "company.schema.json",
    "security.schema.json",
    "daily_price.schema.json",
    "quarterly_fundamentals.schema.json",
    "annual_fundamentals.schema.json",
    "earnings_event.schema.json",
    "earnings_transcript.schema.json",
    "news_event.schema.json",
    "analyst_event.schema.json",
    "institutional_holding.schema.json",
    "insider_transaction.schema.json",
    "signal.schema.json",
    "score.schema.json",
    "evidence_package.schema.json",
    "research_report.schema.json",
    "data_quality.schema.json",
    "source_reference.schema.json",
]

SUPPORT_SCHEMA_FILES = {
    "data_quality.schema.json",
    "source_reference.schema.json",
}

AUDITED_SCHEMA_FILES = [
    name for name in EXPECTED_SCHEMA_FILES if name not in SUPPORT_SCHEMA_FILES
]

AUDIT_FIELDS = [
    "id",
    "schema_version",
    "created_at",
    "updated_at",
    "source_provider",
    "source_reference",
    "fetched_at",
    "confidence",
    "data_quality",
    "notes",
]


class ValidationError(Exception):
    """Raised when a schema or example violates the Phase 1 contract."""


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def expected_schema_paths() -> list[Path]:
    return [SCHEMAS_DIR / name for name in EXPECTED_SCHEMA_FILES]


def resolve_pointer(document: Any, pointer: str) -> Any:
    if pointer in ("", "#"):
        return document
    if pointer.startswith("#/"):
        pointer = pointer[2:]
    elif pointer.startswith("/"):
        pointer = pointer[1:]
    else:
        raise ValidationError(f"Unsupported JSON pointer: {pointer}")

    current = document
    for raw_part in pointer.split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or part not in current:
            raise ValidationError(f"Unresolvable JSON pointer segment: {raw_part}")
        current = current[part]
    return current


def resolve_ref(ref: str, current_schema: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if ref.startswith("#"):
        return resolve_pointer(current_schema, ref), current_schema

    file_part, _, pointer = ref.partition("#")
    target_path = SCHEMAS_DIR / file_part
    if not target_path.exists():
        raise ValidationError(f"Schema reference target does not exist: {ref}")

    target_schema = load_json(target_path)
    if pointer:
        return resolve_pointer(target_schema, f"#{pointer}"), target_schema
    return target_schema, target_schema


def check_type(instance: Any, expected_type: str, path: str) -> None:
    checks = {
        "object": lambda value: isinstance(value, dict),
        "array": lambda value: isinstance(value, list),
        "string": lambda value: isinstance(value, str),
        "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
        "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
        "boolean": lambda value: isinstance(value, bool),
        "null": lambda value: value is None,
    }
    if expected_type not in checks:
        raise ValidationError(f"{path}: unsupported schema type {expected_type!r}")
    if not checks[expected_type](instance):
        raise ValidationError(f"{path}: expected {expected_type}, got {type(instance).__name__}")


def validate_format(value: str, expected_format: str, path: str) -> None:
    if expected_format == "date-time":
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError(f"{path}: invalid date-time {value!r}") from exc
    elif expected_format == "date":
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValidationError(f"{path}: invalid date {value!r}") from exc
    elif expected_format == "uri":
        parsed = urlparse(value)
        if not parsed.scheme or not parsed.netloc:
            raise ValidationError(f"{path}: invalid uri {value!r}")


def validate_instance(
    instance: Any,
    schema: dict[str, Any],
    *,
    path: str = "$",
    current_schema: dict[str, Any] | None = None,
) -> None:
    current_schema = current_schema or schema

    if "$ref" in schema:
        ref_schema, ref_root = resolve_ref(schema["$ref"], current_schema)
        validate_instance(instance, ref_schema, path=path, current_schema=ref_root)
        return

    expected_type = schema.get("type")
    if isinstance(expected_type, list):
        errors = []
        for option in expected_type:
            try:
                check_type(instance, option, path)
                break
            except ValidationError as exc:
                errors.append(str(exc))
        else:
            raise ValidationError("; ".join(errors))
    elif isinstance(expected_type, str):
        check_type(instance, expected_type, path)

    if "enum" in schema and instance not in schema["enum"]:
        raise ValidationError(f"{path}: value {instance!r} is not in enum {schema['enum']!r}")

    if expected_type == "object" or (expected_type is None and isinstance(instance, dict)):
        properties = schema.get("properties", {})
        for field in schema.get("required", []):
            if field not in instance:
                raise ValidationError(f"{path}: missing required field {field!r}")
        if schema.get("additionalProperties") is False:
            extra = sorted(set(instance) - set(properties))
            if extra:
                raise ValidationError(f"{path}: additional properties not allowed: {extra!r}")
        for field, value in instance.items():
            if field in properties:
                validate_instance(
                    value,
                    properties[field],
                    path=f"{path}.{field}",
                    current_schema=current_schema,
                )

    if expected_type == "array" or (expected_type is None and isinstance(instance, list)):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            raise ValidationError(f"{path}: expected at least {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            raise ValidationError(f"{path}: expected at most {schema['maxItems']} items")
        item_schema = schema.get("items")
        if item_schema is not None:
            for index, item in enumerate(instance):
                validate_instance(
                    item,
                    item_schema,
                    path=f"{path}[{index}]",
                    current_schema=current_schema,
                )

    if expected_type == "string" and isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise ValidationError(f"{path}: string shorter than {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            raise ValidationError(f"{path}: string longer than {schema['maxLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            raise ValidationError(f"{path}: value {instance!r} does not match {schema['pattern']!r}")
        if "format" in schema:
            validate_format(instance, schema["format"], path)

    numeric_expected = (
        isinstance(expected_type, str)
        and expected_type in {"number", "integer"}
    ) or (
        isinstance(expected_type, list)
        and any(option in {"number", "integer"} for option in expected_type)
    )
    if numeric_expected and isinstance(instance, (int, float)):
        if "minimum" in schema and instance < schema["minimum"]:
            raise ValidationError(f"{path}: value is below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            raise ValidationError(f"{path}: value is above maximum {schema['maximum']}")


def iter_refs(schema: Any) -> list[str]:
    refs: list[str] = []
    if isinstance(schema, dict):
        if "$ref" in schema:
            refs.append(schema["$ref"])
        for value in schema.values():
            refs.extend(iter_refs(value))
    elif isinstance(schema, list):
        for value in schema:
            refs.extend(iter_refs(value))
    return refs


def validate_schema_file(path: Path) -> dict[str, Any]:
    schema = load_json(path)
    if not isinstance(schema, dict):
        raise ValidationError(f"{path.name}: schema root must be an object")
    if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
        raise ValidationError(f"{path.name}: missing draft 2020-12 schema declaration")
    if schema.get("type") != "object":
        raise ValidationError(f"{path.name}: root schema type must be object")
    if "properties" not in schema:
        raise ValidationError(f"{path.name}: root schema must define properties")

    for ref in iter_refs(schema):
        resolve_ref(ref, schema)

    return schema


def validate_required_audit_fields(schema_name: str, schema: dict[str, Any]) -> None:
    if schema_name not in AUDITED_SCHEMA_FILES:
        return

    properties = schema.get("properties", {})
    required = set(schema.get("required", []))
    for field in AUDIT_FIELDS:
        if field not in properties:
            raise ValidationError(f"{schema_name}: missing audit property {field}")
        if field not in required:
            raise ValidationError(f"{schema_name}: audit field {field} must be required")


def validate_all_schemas() -> list[str]:
    missing = [path.name for path in expected_schema_paths() if not path.exists()]
    if missing:
        raise ValidationError(f"Missing schema files: {', '.join(missing)}")

    passed: list[str] = []
    for path in expected_schema_paths():
        schema = validate_schema_file(path)
        validate_required_audit_fields(path.name, schema)
        passed.append(path.name)
    return passed


def main() -> int:
    try:
        passed = validate_all_schemas()
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        print(f"FAIL schema validation: {exc}", file=sys.stderr)
        return 1

    for name in passed:
        print(f"PASS {name}")
    print(f"Validated {len(passed)} schema files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
