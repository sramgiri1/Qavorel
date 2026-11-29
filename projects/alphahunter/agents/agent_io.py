"""I/O helpers for AlphaHunter research agents."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

AGENTS_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = AGENTS_DIR.parent
REPO_ROOT = ALPHAHUNTER_DIR.parents[1]
DEFAULT_OUTPUT_DIR = ALPHAHUNTER_DIR / "output" / "research"
DEFAULT_AGENT_CONFIG_PATH = AGENTS_DIR / "config" / "agent_config.example.json"
DEFAULT_BANNED_LANGUAGE_PATH = AGENTS_DIR / "config" / "banned_language.json"
DEFAULT_HUMAN_REVIEW_RULES_PATH = AGENTS_DIR / "config" / "human_review_rules.json"


def resolve_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else REPO_ROOT / path


def read_json(path: str | Path) -> Any:
    with resolve_path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: str | Path, data: Any) -> Path:
    resolved = Path(path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with resolved.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return resolved


def write_text(path: str | Path, text: str) -> Path:
    resolved = Path(path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with resolved.open("w", encoding="utf-8") as handle:
        handle.write(text)
    return resolved


def ensure_output_dirs(output_dir: str | Path = DEFAULT_OUTPUT_DIR) -> Path:
    path = Path(output_dir)
    for subdir in ["", "candidates", "memos", "audits", "reports", "digests", "review_queue"]:
        (path / subdir).mkdir(parents=True, exist_ok=True)
    return path


def load_agent_config(path: str | Path = DEFAULT_AGENT_CONFIG_PATH) -> dict[str, Any]:
    return read_json(path)


def load_banned_language(path: str | Path = DEFAULT_BANNED_LANGUAGE_PATH) -> dict[str, Any]:
    return read_json(path)


def load_human_review_rules(path: str | Path = DEFAULT_HUMAN_REVIEW_RULES_PATH) -> dict[str, Any]:
    return read_json(path)
