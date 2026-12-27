"""Mark scanner-failure fallback reports as stale and non-actionable."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_errors import BrokerOrderError

STALE_KEYS = (
    "stale_report",
    "report_stale",
    "latest_report_reused",
    "stale_report_email_sent",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def is_stale_report(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    if any(bool(payload.get(key)) for key in STALE_KEYS):
        return True
    metadata = payload.get("artifact_metadata") if isinstance(payload.get("artifact_metadata"), dict) else {}
    if any(bool(metadata.get(key)) for key in STALE_KEYS + ("non_actionable",)):
        return True
    if str(payload.get("actionability") or "").lower() in {"non_actionable", "stale", "blocked"}:
        return True
    if payload.get("actionable") is False:
        return True
    return False


def mark_payload_stale(payload: dict[str, Any], *, reason: str, source: str = "scanner_failure_fallback") -> dict[str, Any]:
    marked = dict(payload)
    marked["stale_report"] = True
    marked["report_stale"] = True
    marked["actionable"] = False
    marked["actionability"] = "non_actionable"
    marked["order_tickets_allowed"] = False
    marked["stale_reason"] = reason
    marked["stale_source"] = source
    marked["stale_marked_at"] = utc_now()
    metadata = dict(marked.get("artifact_metadata") or {})
    metadata.update(
        {
            "stale_report": True,
            "non_actionable": True,
            "actionable": False,
            "order_tickets_allowed": False,
            "stale_reason": reason,
            "stale_source": source,
        }
    )
    marked["artifact_metadata"] = metadata
    return marked


def mark_digest_artifacts_stale(
    digest_dir: str | Path,
    *,
    reason: str,
    source: str = "scanner_failure_fallback",
) -> dict[str, Any]:
    directory = Path(digest_dir)
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "latest_email_digest.json"
    payload: dict[str, Any] = {}
    if json_path.exists():
        try:
            loaded = json.loads(json_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                payload = loaded
        except json.JSONDecodeError:
            payload = {}
    marked = mark_payload_stale(payload, reason=reason, source=source)
    json_path.write_text(json.dumps(marked, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    sidecar = directory / "latest_email_digest.stale.json"
    sidecar.write_text(json.dumps(marked.get("artifact_metadata"), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for name in ("latest_email_digest.txt", "latest_email_digest.html"):
        path = directory / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        banner = "STALE REPORT — NON-ACTIONABLE. Do not generate order tickets from this report.\n"
        if banner.strip() not in text:
            path.write_text(banner + text, encoding="utf-8")
    return marked


def assert_report_actionable(payload: dict[str, Any] | None, *, path: str | Path | None = None) -> None:
    loaded = payload
    if loaded is None and path is not None:
        source = Path(path)
        if source.exists():
            try:
                parsed = json.loads(source.read_text(encoding="utf-8"))
                loaded = parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                loaded = {}
    if is_stale_report(loaded):
        raise BrokerOrderError("Stale fallback report is non-actionable; order ticket generation is blocked.")


def stale_digest_warning_text() -> str:
    return (
        "STALE REPORT — NON-ACTIONABLE\n\n"
        "- Scanner did not complete.\n"
        "- This email reuses the latest available Qavorel report.\n"
        "- Order tickets must not be generated from this report.\n"
        "- Review provider runtime logs before relying on freshness.\n\n"
    )
