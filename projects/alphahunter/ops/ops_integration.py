"""Integration helpers for automation runner and ops monitoring."""

from __future__ import annotations

from argparse import Namespace
from typing import Any

from .failure_notifier import send_failure_notification
from .health_check import run_health_check
from .lock_manager import acquire_lock, clear_stale_lock, release_lock
from .log_rotation import rotate_logs
from .ops_config import load_ops_config, ops_enabled
from .ops_report import write_ops_report
from .statuses import SUCCESS_STATUSES


def configure_ops_context(automation_config: dict[str, Any], args: Namespace) -> dict[str, Any]:
    ops_path = getattr(args, "ops_config", None) or automation_config.get("ops_monitoring", {}).get("config_file")
    ops_config = load_ops_config(ops_path)
    enabled = ops_enabled(automation_config, ops_config) and not bool(getattr(args, "disable_ops_monitoring", False))
    return {
        "enabled": enabled,
        "ops_config": ops_config,
        "lock_status": None,
        "no_failure_email": bool(getattr(args, "no_failure_email", False)),
    }


def run_health_check_only(automation_config: dict[str, Any], args: Namespace) -> dict[str, Any]:
    context = configure_ops_context(automation_config, args)
    health = run_health_check(context["ops_config"])
    paths = write_ops_report(context["ops_config"], health)
    return {"health": health, "paths": paths}


def run_clear_stale_lock(automation_config: dict[str, Any], args: Namespace) -> dict[str, Any]:
    context = configure_ops_context(automation_config, args)
    status = clear_stale_lock(context["ops_config"])
    return status.to_dict()


def run_log_rotation(automation_config: dict[str, Any], args: Namespace) -> dict[str, Any]:
    context = configure_ops_context(automation_config, args)
    return rotate_logs(context["ops_config"])


def maybe_acquire_lock(automation_config: dict[str, Any], args: Namespace, command: str) -> dict[str, Any]:
    context = automation_config.get("_ops_context") or configure_ops_context(automation_config, args)
    automation_config["_ops_context"] = context
    if not context.get("enabled") or bool(getattr(args, "ignore_lock", False)):
        return {"status": "ignored", "acquired": False}
    status = acquire_lock(context["ops_config"], command=command, ignore_lock=False)
    context["lock_status"] = status.to_dict()
    return status.to_dict()


def finalize_ops_run(automation_config: dict[str, Any], log_payload: dict[str, Any], status: str) -> dict[str, str]:
    context = automation_config.get("_ops_context")
    if not context or not context.get("enabled"):
        return {}
    ops_config = context["ops_config"]
    release_status = None
    try:
        lock_status = context.get("lock_status") or {}
        if lock_status.get("acquired"):
            release_status = release_lock(ops_config).to_dict()
            context["release_status"] = release_status
        health = run_health_check(ops_config, automation_log_override=log_payload)
        if release_status:
            health["lock_status"] = release_status
        elif context.get("lock_status"):
            health["lock_status"] = context["lock_status"]
        if context.get("retry_status"):
            health["retry_status"] = context["retry_status"]
        paths = write_ops_report(ops_config, health)
        if status not in SUCCESS_STATUSES and not log_payload.get("email_sent") and not context.get("no_failure_email"):
            if ops_config.get("failure_notification", {}).get("enabled", True) and ops_config.get("failure_notification", {}).get("send_failure_email", True):
                notification = send_failure_notification(
                    automation_config,
                    ops_config,
                    status,
                    "; ".join(log_payload.get("errors", [])) or status,
                    paths.get("latest_health_md", ""),
                    dry_run=bool(log_payload.get("email_dry_run")),
                )
                health["failure_notification"] = notification.to_dict()
                paths = write_ops_report(ops_config, health)
        return paths
    finally:
        lock_status = context.get("lock_status") or {}
        if lock_status.get("acquired") and not release_status:
            release = release_lock(ops_config)
            context["release_status"] = release.to_dict()
