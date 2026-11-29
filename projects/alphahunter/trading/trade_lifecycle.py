"""Persist AlphaHunter trade lifecycle state."""

from __future__ import annotations

import json
from pathlib import Path

from .trade_types import TradeLifecycleState

LIFECYCLE_PATH = Path("projects/alphahunter/output/trading/positions/alphahunter_position_lifecycle.json")


def load_lifecycle(path: str | Path = LIFECYCLE_PATH) -> dict[str, dict]:
    lifecycle_path = Path(path)
    if not lifecycle_path.exists():
        return {}
    payload = json.loads(lifecycle_path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def save_lifecycle(states: dict[str, dict], path: str | Path = LIFECYCLE_PATH) -> Path:
    lifecycle_path = Path(path)
    lifecycle_path.parent.mkdir(parents=True, exist_ok=True)
    lifecycle_path.write_text(json.dumps(states, indent=2, sort_keys=True), encoding="utf-8")
    return lifecycle_path


def transition_state(state: TradeLifecycleState, new_state: str, path: str | Path = LIFECYCLE_PATH) -> TradeLifecycleState:
    state.state = new_state
    states = load_lifecycle(path)
    states[state.ticker] = state.to_dict()
    save_lifecycle(states, path)
    return state

