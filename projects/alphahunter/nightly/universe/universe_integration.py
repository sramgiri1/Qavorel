"""Integration helpers for M9 universe management."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .universe_builder import UniverseBuilder
from .universe_config import load_universe_config


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_universe_build(config_path: str | Path | None = None) -> dict[str, Any]:
    result = UniverseBuilder(config_path).run()
    config = load_universe_config(config_path)
    update_run_log(config, "success", result.get("output_paths", {}), None, result.get("summary", {}))
    return result


def write_universe_error(config_path: str | Path | None, error: Exception) -> Path:
    config = load_universe_config(config_path)
    output_dir = resolve_path(config["output"]["universe_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "universe_error.json"
    path.write_text(json.dumps({"generated_at": utc_now(), "status": "failed", "errors": [f"{type(error).__name__}: {error}"]}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    update_run_log(config, "failed", {"universe_error": str(path)}, str(error), {})
    return path


def apply_m9_universe_to_scanner_config(nightly_config: dict[str, Any], universe_config_path: str | Path | None = None, *, force_use: bool = False, disabled: bool = False) -> tuple[dict[str, Any], str | None]:
    if disabled or not nightly_config.get("use_m9_universe", True):
        fallback = nightly_config.get("fallback_universe_file")
        if fallback:
            nightly_config["universe_file"] = fallback
            return nightly_config, str(resolve_path(fallback))
        return nightly_config, None
    universe_config = load_universe_config(universe_config_path or nightly_config.get("universe_config_file"))
    final_path = resolve_path(universe_config["output"].get("final_compat_universe_csv") or universe_config["output"]["final_universe_csv"])
    fallback = nightly_config.get("fallback_universe_file") or universe_config.get("input_files", {}).get("base_seed_csv")
    if force_use or final_path.exists():
        if final_path.exists():
            nightly_config["universe_file"] = str(final_path)
            return nightly_config, str(final_path)
    if fallback:
        nightly_config["universe_file"] = fallback
        return nightly_config, str(resolve_path(fallback))
    return nightly_config, None


def update_run_log(config: dict[str, Any], status: str, paths: dict[str, str], error: str | None, summary: dict[str, Any]) -> None:
    run_log_path = config.get("input_files", {}).get("run_log_json") or "projects/alphahunter/output/nightly/run_log.json"
    path = resolve_path(run_log_path)
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        payload = {}
    payload["universe"] = {
        "status": status,
        "output_paths": paths,
        "summary": summary,
        "error": error,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
