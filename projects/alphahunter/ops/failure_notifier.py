"""Failure and recovery notification helpers."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path
from projects.alphahunter.automation.email_system.email_cards import failure_card
from projects.alphahunter.automation.email_system.email_contract import build_contract
from projects.alphahunter.automation.email_system.email_context import report_status_from_payload
from projects.alphahunter.automation.email_system.email_subjects import build_subject
from projects.alphahunter.automation.email_system.email_types import EmailSection
from projects.alphahunter.automation.emailer import Emailer
from projects.alphahunter.branding.brand import PRODUCT_BRAND

from .ops_types import FailureNotification


def build_failure_email(stage: str, error_summary: str, health_report_path: str, automation_log_path: str, recent_log_tail: str = "") -> tuple[str, str]:
    date = datetime.now(timezone.utc).date().isoformat()
    subject = f"{PRODUCT_BRAND} Failure - {stage} - {date}"
    body = "\n".join(
        [
            f"{PRODUCT_BRAND} local operations detected a failure.",
            "",
            f"Stage: {stage}",
            f"Timestamp: {datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')}",
            f"Summary: {error_summary}",
            f"Automation log: {automation_log_path}",
            f"Health report: {health_report_path}",
            "",
            "Manual checks:",
            "- Open the health report.",
            "- Inspect the latest automation log.",
            "- Check provider health if scanner timeout occurred.",
            "",
            recent_log_tail[-4000:],
        ]
    ).strip() + "\n"
    return subject, body


def send_failure_notification(automation_config: dict[str, Any], ops_config: dict[str, Any], stage: str, error_summary: str, health_report_path: str, *, dry_run: bool = False) -> FailureNotification:
    automation_log_path = str(resolve_path(automation_config.get("automation_output_dir", "projects/alphahunter/output/automation")) / "latest_automation_log.json")
    subject, body = build_failure_email(stage, error_summary, health_report_path, automation_log_path)
    contract = _failure_contract(stage=stage, error_summary=error_summary, health_report_path=health_report_path, automation_log_path=automation_log_path, subject=subject, body=body)
    result = Emailer(automation_config).send_email(contract.subject, contract.plain_text_body, dry_run=dry_run, html_body=contract.html_body, plain_text=contract.plain_text_body, inline_images=contract.inline_images)
    _write_failure_record(ops_config, stage, error_summary, result)
    return FailureNotification(sent=bool(result.get("sent")), subject=contract.subject, dry_run=bool(result.get("dry_run")), error_message=result.get("error_message"))


def _failure_contract(*, stage: str, error_summary: str, health_report_path: str, automation_log_path: str, subject: str, body: str) -> Any:
    payload = {
        "profile": "local-ops",
        "stage": stage,
        "error_summary": error_summary,
        "scanner_ran": "unknown",
        "preview_occurred": False,
        "place_occurred": False,
        "production_endpoint_used": False,
        "live_orders_placed": 0,
        "next_command": "python3 -m projects.alphahunter.automation.run_premarket --profile-doctor",
        "warnings": [],
        "errors": [error_summary] if error_summary else [],
    }
    sections = [
        EmailSection("Failure Details", failure_card(payload), text=body, section_id="failure_details"),
        EmailSection(
            "Remediation",
            (
                "<p>Run the profile doctor, then inspect the latest automation log and health report.</p>"
                "<pre>python3 -m projects.alphahunter.automation.run_premarket --profile-doctor</pre>"
            ),
            text="Run: python3 -m projects.alphahunter.automation.run_premarket --profile-doctor",
            section_id="remediation",
        ),
    ]
    return build_contract(
        email_kind="failure_alert",
        subject=build_subject("failure_alert", profile_name="local-ops", failure_stage=stage),
        hero_title="Qavorel Alert",
        hero_subtitle=f"Failed closed at stage: {stage}",
        generated_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        summary_metrics=[
            {"label": "Stage", "value": stage},
            {"label": "Scanner Ran", "value": "unknown"},
            {"label": "Broker Place", "value": "false"},
            {"label": "Live Orders", "value": 0},
        ],
        main_sections=sections,
        source_confidence={
            "quote": {"provider": "not evaluated", "freshness": "not evaluated", "fetched_at": "not evaluated"},
            "news": {"provider": "not evaluated", "status": "not evaluated", "gate_impact": "not evaluated"},
            "setup": {"source": "not evaluated", "plan_source": "not evaluated"},
            "broker": {"production_endpoint_used": False, "live_orders_placed": 0},
        },
        safety_status={"failed_closed": True, "production_endpoint_used": False, "live_orders_placed": 0, "broker_place_ran": False},
        report_status={**report_status_from_payload(payload, attachments_enabled=False), "health_report": health_report_path, "automation_log": automation_log_path},
        attachments_enabled=False,
    )


def _write_failure_record(config: dict[str, Any], stage: str, error_summary: str, email_result: dict[str, Any]) -> None:
    directory = resolve_path("projects/alphahunter/output/ops/failures")
    directory.mkdir(parents=True, exist_ok=True)
    date = datetime.now(timezone.utc).date().isoformat()
    path = directory / f"{date}_failure.json"
    payload = {"stage": stage, "error_summary": error_summary, "email_sent": bool(email_result.get("sent")), "email_error": email_result.get("error_message")}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
