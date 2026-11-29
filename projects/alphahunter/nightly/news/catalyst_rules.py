"""Catalyst rules loading and lookup helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .news_config import load_catalyst_rules


def load_rules(path: str | Path | None = None) -> dict[str, Any]:
    return load_catalyst_rules(path)


def rules_by_category(rules: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(rule.get("category_name")): rule for rule in rules.get("categories", []) if isinstance(rule, dict) and rule.get("category_name")}


def risk_categories(rules: dict[str, Any]) -> set[str]:
    return {name for name, rule in rules_by_category(rules).items() if bool(rule.get("risk_flag")) or rule.get("positive_or_negative_or_neutral") == "negative"}

