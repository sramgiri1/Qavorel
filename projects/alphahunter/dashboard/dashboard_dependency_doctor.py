"""Dependency doctor for Qavorel dashboard screenshot tooling."""

from __future__ import annotations

import html
import importlib.util
import json
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

from .dashboard_action_store import utc_now
from .dashboard_config import DASHBOARD_DEPENDENCY_DOCTOR_HTML, DASHBOARD_DEPENDENCY_DOCTOR_JSON, LATEST_SCREENSHOT_DIR


def run_dashboard_dependency_doctor(*, server_url: str = "http://127.0.0.1:8766/dashboard/latest_dashboard.html", check_server: bool = False, write: bool = True) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    warnings: list[str] = []
    playwright_found = importlib.util.find_spec("playwright") is not None
    _check(checks, "python_playwright_importable", playwright_found, "Install with: python3 -m pip install playwright")
    chromium_launchable = False
    if playwright_found:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                browser.close()
                chromium_launchable = True
        except Exception as exc:
            warnings.append(f"Chromium is not launchable: {exc}")
    _check(checks, "chromium_launchable", chromium_launchable, "Install with: python3 -m playwright install chromium")
    try:
        LATEST_SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        probe = LATEST_SCREENSHOT_DIR / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        writable = True
    except Exception as exc:
        writable = False
        warnings.append(f"Screenshot output directory is not writable: {exc}")
    _check(checks, "screenshot_output_dir_writable", writable, str(LATEST_SCREENSHOT_DIR))
    server_reachable = False
    if check_server:
        try:
            with urllib.request.urlopen(server_url, timeout=3) as response:
                server_reachable = response.status == 200
        except Exception as exc:
            warnings.append(f"Local dashboard server is not reachable: {exc}")
    else:
        warnings.append("Local server reachability was not checked; pass --serve-check with screenshot generation.")
    _check(checks, "local_server_reachable", server_reachable if check_server else True, server_url)
    failures = [item for item in checks if item["status"] == "failed"]
    payload = {
        "generated_at": utc_now(),
        "status": "passed" if not failures else "warnings",
        "checks": checks,
        "warnings": warnings,
        "failures": failures,
        "remediation": [
            "python3 -m pip install playwright",
            "python3 -m playwright install chromium",
        ],
    }
    if write:
        _write(payload)
    return payload


def install_dashboard_screenshot_deps(*, confirm: bool = False) -> dict[str, Any]:
    if not confirm:
        payload = {
            "generated_at": utc_now(),
            "status": "blocked",
            "errors": ["Installer requires --confirm-install-dashboard-screenshot-deps."],
            "commands": ["python3 -m pip install playwright", "python3 -m playwright install chromium"],
        }
        _write(payload)
        return payload
    results = []
    for args in ([sys.executable, "-m", "pip", "install", "playwright"], [sys.executable, "-m", "playwright", "install", "chromium"]):
        completed = subprocess.run(args, capture_output=True, text=True, timeout=600)
        results.append({"args": args, "returncode": completed.returncode, "stdout_tail": completed.stdout[-2000:], "stderr_tail": completed.stderr[-2000:]})
        if completed.returncode != 0:
            break
    payload = {"generated_at": utc_now(), "status": "completed" if all(item["returncode"] == 0 for item in results) else "failed", "results": results}
    _write(payload)
    return payload


def _check(checks: list[dict[str, Any]], name: str, passed: bool, detail: str = "") -> None:
    checks.append({"name": name, "status": "passed" if passed else "failed", "detail": detail})


def _write(payload: dict[str, Any]) -> None:
    DASHBOARD_DEPENDENCY_DOCTOR_JSON.parent.mkdir(parents=True, exist_ok=True)
    DASHBOARD_DEPENDENCY_DOCTOR_JSON.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('name')))}</td>"
        f"<td>{html.escape(str(item.get('status')))}</td>"
        f"<td>{html.escape(str(item.get('detail') or ''))}</td>"
        "</tr>"
        for item in payload.get("checks", [])
    )
    remediation = "".join(f"<li><code>{html.escape(str(cmd))}</code></li>" for cmd in payload.get("remediation", []))
    warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in payload.get("warnings", []))
    DASHBOARD_DEPENDENCY_DOCTOR_HTML.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Dashboard Dependency Doctor</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}code{background:#f3f4f6;padding:2px 4px;border-radius:4px}</style>"
        "</head><body>"
        f"<h1>Qavorel Dashboard Dependency Doctor: {html.escape(str(payload.get('status')))}</h1>"
        f"<h2>Checks</h2><table><thead><tr><th>Check</th><th>Status</th><th>Detail</th></tr></thead><tbody>{rows}</tbody></table>"
        f"<h2>Remediation</h2><ul>{remediation or '<li>None</li>'}</ul>"
        f"<h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul>"
        "</body></html>",
        encoding="utf-8",
    )


def main() -> None:
    payload = run_dashboard_dependency_doctor()
    print(json.dumps({"status": payload["status"], "failures": len(payload.get("failures", [])), "report": str(DASHBOARD_DEPENDENCY_DOCTOR_HTML)}, indent=2))


if __name__ == "__main__":
    main()
