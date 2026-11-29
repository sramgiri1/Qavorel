"""Validate ticker-analysis attachment packages."""

from __future__ import annotations

import argparse
import html
import json
import re
import zipfile
from pathlib import Path
from typing import Any


def validate_ticker_attachments(*, ticker: str, base_dir: Path | None = None) -> dict[str, Any]:
    symbol = _safe_symbol(ticker)
    root = base_dir or Path("projects/alphahunter/output/analysis/ticker") / symbol
    manifest_path = root / "latest_ticker_attachment_manifest.json"
    errors: list[str] = []
    warnings: list[str] = []
    if not manifest_path.exists():
        return _write_result(root, symbol, {"status": "failed", "errors": ["attachment_manifest_missing"], "warnings": []})
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    policy = manifest.get("policy", {})
    attachments = manifest.get("attachments", [])
    roles = [item.get("role") for item in attachments]
    if policy.get("attachments_enabled"):
        if policy.get("attach_combined_tearsheet") and "combined_tearsheet" not in roles:
            errors.append("combined_tearsheet_attachment_missing")
        if policy.get("attach_pdf_report") and "pdf_report" not in roles:
            errors.append("pdf_report_attachment_missing")
        if policy.get("attach_self_contained_html") and "self_contained_html" not in roles:
            errors.append("self_contained_html_attachment_missing")
        if not policy.get("attach_individual_chart_images") and "individual_chart" in roles:
            errors.append("individual_chart_attached_by_default")
    for item in attachments:
        path = Path(str(item.get("path") or ""))
        filename = str(item.get("filename") or "")
        if not path.exists():
            errors.append(f"{item.get('role')}:attachment_file_missing")
            continue
        if path.name != filename:
            errors.append(f"{item.get('role')}:filename_manifest_mismatch")
        if not _safe_attachment_name(filename, symbol):
            errors.append(f"{item.get('role')}:unsafe_attachment_filename")
        if item.get("role") == "self_contained_html":
            text = path.read_text(encoding="utf-8", errors="ignore")
            lower = text.lower()
            if "src=\"charts/" in lower or "src='charts/" in lower:
                errors.append("self_contained_html_has_relative_chart_path")
            if "file://" in lower or "/users/" in lower:
                errors.append("self_contained_html_has_local_path")
            if "data:image/png;base64," not in lower:
                errors.append("self_contained_html_missing_embedded_images")
        if item.get("role") == "pdf_report":
            if path.suffix.lower() != ".pdf":
                errors.append("pdf_report_wrong_extension")
            if path.read_bytes()[:5] != b"%PDF-":
                errors.append("pdf_report_invalid_header")
        if item.get("role") == "report_zip":
            errors.extend(_validate_zip(path))
    inline = manifest.get("inline_images", [])
    if policy.get("inline_tearsheet") and policy.get("attachments_enabled"):
        if not any(str(item.get("content_id") or "").startswith(f"qavorel-ticker-tearsheet-{symbol}") for item in inline):
            errors.append("inline_tearsheet_cid_missing")
    return _write_result(root, symbol, {"status": "failed" if errors else "warnings" if warnings else "passed", "errors": errors, "warnings": warnings, "manifest": manifest})


def _validate_zip(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if not any(name.endswith("/index.html") for name in names):
                errors.append("report_zip_missing_index_html")
            if not any("/charts/" in name and name.endswith(".png") for name in names):
                errors.append("report_zip_missing_charts")
            if not any(name.endswith("/README.txt") for name in names):
                errors.append("report_zip_missing_readme")
    except Exception as exc:
        errors.append(f"report_zip_invalid:{type(exc).__name__}")
    return errors


def _write_result(root: Path, symbol: str, payload: dict[str, Any]) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=True)
    json_path = root / "latest_ticker_attachment_validation.json"
    html_path = root / "latest_ticker_attachment_validation.html"
    payload = {"ticker": symbol, **payload, "json": str(json_path), "html": str(html_path)}
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_html(payload), encoding="utf-8")
    return payload


def _html(payload: dict[str, Any]) -> str:
    errors = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None</li>"
    warnings = "".join(f"<li>{html.escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None</li>"
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Ticker Attachment Validation</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}.bad{color:#b91c1c}.warn{color:#92400e}</style></head><body>"
        f"<h1>Qavorel Ticker Attachment Validation - {html.escape(str(payload.get('ticker')))}</h1>"
        f"<p>Status: <strong>{html.escape(str(payload.get('status')))}</strong></p><h2 class='bad'>Errors</h2><ul>{errors}</ul><h2 class='warn'>Warnings</h2><ul>{warnings}</ul></body></html>"
    )


def _safe_attachment_name(filename: str, symbol: str) -> bool:
    return bool(re.match(rf"^Qavorel_{re.escape(symbol)}_Ticker_(Tearsheet|Report|Data)_[0-9]{{8}}\.(png|pdf|html|zip|json|md)$", filename))


def _safe_symbol(value: Any) -> str:
    return "".join(ch for ch in str(value or "UNKNOWN").upper() if ch.isalnum() or ch in {"-", "."}) or "UNKNOWN"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Qavorel ticker-analysis attachment package.")
    parser.add_argument("--ticker", required=True)
    args = parser.parse_args(argv)
    payload = validate_ticker_attachments(ticker=args.ticker)
    print(f"Qavorel ticker attachment validation: {payload.get('status')}")
    print(payload.get("html"))
    return 0 if payload.get("status") in {"passed", "warnings"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
