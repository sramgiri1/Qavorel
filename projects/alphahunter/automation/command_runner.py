"""Safe command execution for Qavorel automation."""

from __future__ import annotations

import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .types import CommandResult


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_command(
    command: str,
    *,
    timeout_seconds: int,
    cwd: str | None = None,
    max_runtime_seconds: int | None = None,
    heartbeat_path: str | Path | None = None,
    child_heartbeat_path: str | Path | None = None,
    heartbeat_stale_seconds: int | None = None,
    kill_after_stale_seconds: int | None = None,
    progress: bool = False,
    progress_interval_seconds: int = 15,
    heartbeat_extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    started = datetime.now(timezone.utc)
    effective_timeout = int(max_runtime_seconds or timeout_seconds or 0) or None
    try:
        command_parts = _resolve_python_command(shlex.split(command))
        if child_heartbeat_path:
            try:
                Path(child_heartbeat_path).unlink(missing_ok=True)
            except Exception:
                pass
        process = subprocess.Popen(
            command_parts,
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        _write_heartbeat(
            heartbeat_path,
            {
                "status": "running",
                "current_stage": "running_scanner",
                "command": command,
                "child_pid": process.pid,
                "started_at": _iso(started),
                **(heartbeat_extra or {}),
            },
        )
        timed_out = False
        stale_killed = False
        stale_warning_printed = False
        last_progress = 0.0
        stdout = ""
        stderr = ""
        while True:
            return_code = process.poll()
            now = datetime.now(timezone.utc)
            elapsed = (now - started).total_seconds()
            child_hb = _read_json(child_heartbeat_path)
            stage = child_hb.get("current_stage") or "running_scanner"
            payload = {
                "status": "running",
                "current_stage": stage,
                "command": command,
                "child_pid": process.pid,
                "started_at": _iso(started),
                "heartbeat_at": _iso(now),
                "elapsed_seconds": round(elapsed, 3),
                **_child_progress_fields(child_hb),
                **(heartbeat_extra or {}),
            }
            _write_heartbeat(heartbeat_path, payload)
            if progress and elapsed - last_progress >= max(1, int(progress_interval_seconds or 15)):
                last_progress = elapsed
                print(_progress_line(payload), flush=True)
            if return_code is not None:
                stdout, stderr = process.communicate()
                break
            if effective_timeout and elapsed >= effective_timeout:
                timed_out = True
                stdout, stderr = _terminate_process(process)
                break
            stale_age = _heartbeat_age_seconds(child_hb, now)
            if heartbeat_stale_seconds and stale_age is not None and stale_age >= heartbeat_stale_seconds and not stale_warning_printed:
                stale_warning_printed = True
                if progress:
                    print(f"[{PRODUCT_BRAND}] Scanner heartbeat stale for {int(stale_age)}s at stage {stage}.", flush=True)
            if kill_after_stale_seconds and stale_age is not None and stale_age >= kill_after_stale_seconds:
                stale_killed = True
                stdout, stderr = _terminate_process(process)
                break
            time.sleep(1)
        finished = datetime.now(timezone.utc)
        success = process.returncode == 0 and not timed_out and not stale_killed
        error_message = None
        if timed_out:
            error_message = f"command timed out after {int(effective_timeout or timeout_seconds)} seconds"
        elif stale_killed:
            error_message = f"child heartbeat stale for at least {kill_after_stale_seconds} seconds"
        elif process.returncode != 0:
            error_message = f"command exited with {process.returncode}"
        _write_heartbeat(
            heartbeat_path,
            {
                "status": "completed" if success else "failed",
                "current_stage": "completed" if success else "failed",
                "command": command,
                "child_pid": process.pid,
                "started_at": _iso(started),
                "heartbeat_at": _iso(finished),
                "elapsed_seconds": round((finished - started).total_seconds(), 3),
                "error_message": error_message,
                **(heartbeat_extra or {}),
            },
        )
        return CommandResult(
            success=success,
            exit_code=process.returncode,
            stdout=_sanitize(stdout or ""),
            stderr=_sanitize(stderr or ""),
            started_at=_iso(started),
            finished_at=_iso(finished),
            duration_seconds=round((finished - started).total_seconds(), 3),
            error_message=error_message,
        ).to_dict()
    except subprocess.TimeoutExpired as exc:
        finished = datetime.now(timezone.utc)
        return CommandResult(
            success=False,
            exit_code=None,
            stdout=_sanitize(exc.stdout or ""),
            stderr=_sanitize(exc.stderr or ""),
            started_at=_iso(started),
            finished_at=_iso(finished),
            duration_seconds=round((finished - started).total_seconds(), 3),
            error_message=f"command timed out after {timeout_seconds} seconds",
        ).to_dict()
    except Exception as exc:
        finished = datetime.now(timezone.utc)
        return CommandResult(
            success=False,
            exit_code=None,
            stdout="",
            stderr="",
            started_at=_iso(started),
            finished_at=_iso(finished),
            duration_seconds=round((finished - started).total_seconds(), 3),
            error_message=f"{type(exc).__name__}: {exc}",
        ).to_dict()


def _iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sanitize(text: str) -> str:
    return (
        str(text)
        .replace("ALPHAHUNTER_SMTP_PASSWORD", "[REDACTED_SMTP_PASSWORD]")
        .replace("apikey=", "apikey=[REDACTED]")
        .replace("token=", "token=[REDACTED]")
    )


def _resolve_python_command(command_parts: list[str]) -> list[str]:
    if command_parts and command_parts[0] in {"python", "python3"}:
        return [sys.executable, *command_parts[1:]]
    return command_parts


def _write_heartbeat(path: str | Path | None, payload: dict[str, Any]) -> None:
    if not path:
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    import json

    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _read_json(path: str | Path | None) -> dict[str, Any]:
    if not path:
        return {}
    target = Path(path)
    if not target.exists():
        return {}
    try:
        import json

        value = json.loads(target.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _child_progress_fields(payload: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "current_ticker",
        "completed_tickers",
        "total_tickers",
        "provider_attempts",
        "provider_failures",
        "fmp_calls_attempted",
        "fmp_calls_succeeded",
        "fmp_budget_max_live_calls",
        "provider_mode",
    ]
    return {key: payload.get(key) for key in keys if key in payload}


def _heartbeat_age_seconds(payload: dict[str, Any], now: datetime) -> float | None:
    value = payload.get("heartbeat_at")
    if not value:
        return None
    try:
        then = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return max(0.0, (now - then).total_seconds())
    except Exception:
        return None


def _terminate_process(process: subprocess.Popen[str]) -> tuple[str, str]:
    try:
        process.terminate()
        return process.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        return process.communicate(timeout=5)


def _progress_line(payload: dict[str, Any]) -> str:
    completed = payload.get("completed_tickers")
    total = payload.get("total_tickers")
    ticker_part = f" | {completed}/{total} tickers" if completed is not None and total is not None else ""
    fmp_attempted = payload.get("fmp_calls_attempted")
    fmp_budget = payload.get("fmp_budget_max_live_calls")
    fmp_part = f" | FMP calls {fmp_attempted}/{fmp_budget}" if fmp_attempted is not None and fmp_budget is not None else ""
    elapsed = int(float(payload.get("elapsed_seconds") or 0))
    return f"[{PRODUCT_BRAND}] Stage: {payload.get('current_stage', 'running')} {ticker_part}{fmp_part} | elapsed {elapsed // 60:02d}:{elapsed % 60:02d}"
