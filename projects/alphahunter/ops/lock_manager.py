"""File lock handling for local AlphaHunter runs."""

from __future__ import annotations

import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .ops_config import lock_file_path
from .ops_types import LockStatus


def acquire_lock(config: dict[str, Any], *, command: str = "", ignore_lock: bool = False, clear_stale: bool = False) -> LockStatus:
    path = lock_file_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    if ignore_lock or not config.get("lock", {}).get("enabled", True):
        return LockStatus(status="ignored", lock_file=str(path), acquired=False)
    if path.exists():
        existing = _read_lock(path)
        pid = _pid(existing)
        active = bool(pid and _process_exists(pid))
        stale = _is_stale(existing, config)
        if active and not stale and not clear_stale:
            return LockStatus(status="already_running", lock_file=str(path), acquired=False, active_pid=pid, warnings=["active lock exists"])
        backup = path.with_suffix(path.suffix + f".stale.{_stamp()}")
        path.replace(backup)
        warning = "stale lock cleared" if stale or clear_stale else "inactive lock replaced"
        status = LockStatus(status="stale_cleared", lock_file=str(path), acquired=False, active_pid=pid, warnings=[warning])
    else:
        status = LockStatus(status="acquired", lock_file=str(path), acquired=True)
    payload = {
        "pid": os.getpid(),
        "started_at": _utc_now(),
        "command": command,
        "hostname": socket.gethostname(),
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    status.acquired = True
    if status.status == "stale_cleared":
        return status
    return LockStatus(status="acquired", lock_file=str(path), acquired=True, active_pid=os.getpid(), warnings=status.warnings)


def release_lock(config: dict[str, Any], lock_status: LockStatus | dict[str, Any] | None = None) -> LockStatus:
    path = lock_file_path(config)
    if not path.exists():
        return LockStatus(status="missing", lock_file=str(path), acquired=False)
    data = _read_lock(path)
    if _pid(data) not in {None, os.getpid()}:
        return LockStatus(status="not_owner", lock_file=str(path), acquired=False, active_pid=_pid(data), warnings=["lock belongs to another process"])
    path.unlink()
    return LockStatus(status="released", lock_file=str(path), acquired=False)


def clear_stale_lock(config: dict[str, Any]) -> LockStatus:
    path = lock_file_path(config)
    if not path.exists():
        return LockStatus(status="missing", lock_file=str(path), acquired=False)
    data = _read_lock(path)
    pid = _pid(data)
    if pid and _process_exists(pid) and not _is_stale(data, config):
        return LockStatus(status="active", lock_file=str(path), acquired=False, active_pid=pid, warnings=["lock is active"])
    backup = path.with_suffix(path.suffix + f".cleared.{_stamp()}")
    path.replace(backup)
    return LockStatus(status="cleared", lock_file=str(path), acquired=False, active_pid=pid, warnings=[f"lock backed up to {backup}"])


def current_lock_status(config: dict[str, Any]) -> LockStatus:
    path = lock_file_path(config)
    if not path.exists():
        return LockStatus(status="not_present", lock_file=str(path), acquired=False)
    data = _read_lock(path)
    pid = _pid(data)
    active = bool(pid and _process_exists(pid))
    stale = _is_stale(data, config)
    if active and not stale:
        return LockStatus(status="active", lock_file=str(path), active_pid=pid)
    if stale:
        return LockStatus(status="stale", lock_file=str(path), active_pid=pid, warnings=["stale lock exists"])
    return LockStatus(status="inactive", lock_file=str(path), active_pid=pid, warnings=["lock pid is not active"])


def _read_lock(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _pid(data: dict[str, Any]) -> int | None:
    try:
        return int(data.get("pid"))
    except (TypeError, ValueError):
        return None


def _process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _is_stale(data: dict[str, Any], config: dict[str, Any]) -> bool:
    started = data.get("started_at")
    try:
        started_dt = datetime.fromisoformat(str(started).replace("Z", "+00:00"))
    except ValueError:
        return True
    age_minutes = (datetime.now(timezone.utc) - started_dt).total_seconds() / 60
    return age_minutes >= float(config.get("lock", {}).get("stale_lock_minutes", 90))


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
