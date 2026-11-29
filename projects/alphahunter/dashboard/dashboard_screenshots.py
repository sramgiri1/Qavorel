"""Screenshot manifest support for the Qavorel dashboard.

Playwright is optional in this workspace. When it is unavailable, this module
writes a clear warning manifest instead of pretending screenshots succeeded.
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dashboard_config import SCREENSHOT_MANIFEST_HTML, SCREENSHOT_MANIFEST_JSON, SCREEN_IDS


def generate_dashboard_screenshots(
    *,
    dashboard_url: str,
    output_dir: str | Path,
    contact_sheet: bool = False,
) -> dict[str, Any]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "generated_at": _utc_now(),
        "dashboard_url": dashboard_url,
        "status": "warning",
        "screenshots_requested": True,
        "contact_sheet_requested": bool(contact_sheet),
        "screens": [{"screen": screen, "status": "not_captured", "path": str(out / f"{screen}.png")} for screen in SCREEN_IDS],
        "contact_sheet": {"status": "not_captured", "path": str(out / "contact_sheet.png")},
        "warnings": [],
        "errors": [],
    }
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except Exception as exc:
        manifest["warnings"].append(f"Screenshot automation unavailable: {type(exc).__name__}: {exc}")
        _write_manifest(manifest)
        return manifest

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            for item in manifest["screens"]:
                screen = item["screen"]
                page.goto(f"{dashboard_url}#{screen}", wait_until="networkidle")
                path = out / f"{screen}.png"
                page.screenshot(path=str(path), full_page=True)
                item["status"] = "captured"
            browser.close()
        manifest["status"] = "passed"
        if contact_sheet:
            manifest["warnings"].append("Contact sheet image assembly is not available without Pillow; individual screenshots were captured.")
    except Exception as exc:
        manifest["status"] = "warning"
        manifest["warnings"].append(f"Screenshot capture failed: {type(exc).__name__}: {exc}")
    _write_manifest(manifest)
    return manifest


def _write_manifest(manifest: dict[str, Any]) -> None:
    SCREENSHOT_MANIFEST_JSON.parent.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_MANIFEST_JSON.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(item.get('screen')))}</td>"
        f"<td>{html.escape(str(item.get('status')))}</td>"
        f"<td><code>{html.escape(str(item.get('path')))}</code></td>"
        "</tr>"
        for item in manifest.get("screens", [])
    )
    warnings = "".join(f"<li>{html.escape(str(w))}</li>" for w in manifest.get("warnings", []))
    SCREENSHOT_MANIFEST_HTML.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>Qavorel Dashboard Screenshot Manifest</title>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}code{font-size:12px}</style>"
        "</head><body>"
        f"<h1>Qavorel Dashboard Screenshot Manifest: {html.escape(str(manifest.get('status')))}</h1>"
        f"<p>URL: <code>{html.escape(str(manifest.get('dashboard_url')))}</code></p>"
        f"<h2>Warnings</h2><ul>{warnings or '<li>None</li>'}</ul>"
        f"<table><thead><tr><th>Screen</th><th>Status</th><th>Path</th></tr></thead><tbody>{rows}</tbody></table>"
        "</body></html>",
        encoding="utf-8",
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
