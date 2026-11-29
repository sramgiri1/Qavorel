"""I/O helpers for AlphaHunter evidence packages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

EVIDENCE_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = EVIDENCE_DIR.parent
DEFAULT_OUTPUT_DIR = ALPHAHUNTER_DIR / "output" / "evidence"


def ensure_output_dir(output_dir: str | Path = DEFAULT_OUTPUT_DIR) -> Path:
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    (path / "packages").mkdir(parents=True, exist_ok=True)
    return path


def read_json(path: str | Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as handle:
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

