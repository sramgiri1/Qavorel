"""Persistent JSON store for tracked AlphaHunter selections."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import resolve_path
from .outcome_types import OutcomeStoreState


def utc_now_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


class OutcomeStore:
    def __init__(self, config: dict[str, Any]) -> None:
        output = config["output"]
        self.candidate_outcomes_path = resolve_path(output["candidate_outcomes_file"])
        self.selection_history_path = resolve_path(output["selection_history_file"])
        self.outcome_dir = resolve_path(output["outcome_dir"])
        self.outcome_dir.mkdir(parents=True, exist_ok=True)
        self.warnings: list[str] = []

    def load(self) -> OutcomeStoreState:
        outcomes = self._read_json_file(self.candidate_outcomes_path, [])
        history = self._read_json_file(self.selection_history_path, [])
        return OutcomeStoreState(candidate_outcomes=outcomes if isinstance(outcomes, list) else [], selection_history=history if isinstance(history, list) else [], warnings=self.warnings)

    def write(self, outcomes: list[dict[str, Any]], history: list[dict[str, Any]]) -> None:
        self._atomic_write(self.candidate_outcomes_path, outcomes)
        self._atomic_write(self.selection_history_path, history)

    def reset(self) -> list[str]:
        backups = []
        for path in [self.candidate_outcomes_path, self.selection_history_path]:
            if path.exists():
                backup = path.with_name(f"{path.stem}_backup_{utc_now_compact()}{path.suffix}")
                shutil.copy2(path, backup)
                path.unlink()
                backups.append(str(backup))
        return backups

    def add_or_update_selections(self, state: OutcomeStoreState, selections: list[dict[str, Any]], generated_at: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        outcomes = _dedupe_outcomes(list(state.candidate_outcomes))
        existing_ids = {_record_selection_id(item) for item in outcomes}
        new_selections = []
        for selection in selections:
            if selection["selection_id"] in existing_ids:
                continue
            outcomes.append({"selection": selection, "outcome": None})
            existing_ids.add(selection["selection_id"])
            new_selections.append(selection)
        if selections:
            cohort = {
                "date": selections[0]["selection_date"],
                "generated_at": generated_at,
                "top_25_selection_ids": [item["selection_id"] for item in selections],
                "tickers": [item["ticker"] for item in selections],
                "source_report_path": selections[0].get("source_report_path"),
                "source_brain_v2_path": None,
            }
            history = _dedupe_history(list(state.selection_history), cohort)
        else:
            history = list(state.selection_history)
        return outcomes, history, new_selections

    def _read_json_file(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            backup = path.with_name(f"{path.stem}_corrupt_{utc_now_compact()}{path.suffix}")
            shutil.copy2(path, backup)
            self.warnings.append(f"backed up corrupt outcome store file to {backup}")
            return default

    def _atomic_write(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temp.replace(path)


def _dedupe_history(history: list[dict[str, Any]], cohort: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in history if item.get("date") != cohort.get("date")] + [cohort]


def _record_selection_id(record: dict[str, Any]) -> str | None:
    return record.get("selection_id") or (record.get("selection") or {}).get("selection_id")


def _dedupe_outcomes(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    deduped = []
    for record in records:
        selection_id = _record_selection_id(record)
        if not selection_id or selection_id in seen:
            continue
        seen.add(selection_id)
        deduped.append(record)
    return deduped
