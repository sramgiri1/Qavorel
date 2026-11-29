"""Quality checks for Qavorel user-facing brand output."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, PRODUCT_LEGACY_NAME, brand_metadata
from projects.alphahunter.nightly.config import resolve_path

DEFAULT_OUTPUT_DIR = Path("projects/alphahunter/output/branding")
DEFAULT_DIGEST_DIR = Path("projects/alphahunter/output/automation/digests")


def check_brand_quality(
    *,
    digest_dir: str | Path = DEFAULT_DIGEST_DIR,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    write_outputs: bool = True,
) -> dict[str, Any]:
    digest_path = resolve_path(digest_dir)
    files = _latest_output_files(digest_path)
    errors: list[str] = []
    warnings: list[str] = []
    file_results: list[dict[str, Any]] = []
    for path in files:
        result = _scan_file(path)
        file_results.append(result)
        errors.extend(result["errors"])
        warnings.extend(result["warnings"])
    if not files:
        warnings.append("No polished Qavorel outputs were found to scan.")
    status = "failed" if errors else "passed_with_warnings" if warnings else "passed"
    payload = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "status": status,
        "files_scanned": [str(path) for path in files],
        "file_results": file_results,
        "errors": errors,
        "warnings": warnings,
    }
    if write_outputs:
        out = resolve_path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        json_path = out / "latest_brand_quality.json"
        html_path = out / "latest_brand_quality.html"
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        html_path.write_text(_render_html(payload), encoding="utf-8")
        payload["output_paths"] = {"json": str(json_path), "html": str(html_path)}
    return payload


def _latest_output_files(digest_dir: Path) -> list[Path]:
    candidates = [
        digest_dir / "latest_email_digest.html",
        digest_dir / "latest_email_digest.txt",
        digest_dir / "latest_interactive_report.html",
        digest_dir / "email_attachment_manifest.json",
        digest_dir / "email_attachment_manifest.html",
    ]
    manifest = digest_dir / "email_attachment_manifest.json"
    if manifest.exists():
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
        except Exception:
            payload = {}
        for item in payload.get("attachments", []) if isinstance(payload.get("attachments"), list) else []:
            if not item.get("attached"):
                continue
            source = item.get("packaged_path") or item.get("source_path") or item.get("file_path")
            if isinstance(source, str) and source.lower().endswith((".html", ".json")):
                candidates.append(resolve_path(source))
    seen: set[Path] = set()
    files: list[Path] = []
    for path in candidates:
        resolved = resolve_path(path)
        if resolved.exists() and resolved not in seen:
            files.append(resolved)
            seen.add(resolved)
    return files


def _scan_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    errors: list[str] = []
    warnings: list[str] = []
    if PRODUCT_BRAND not in text and path.suffix.lower() in {".html", ".txt"}:
        warnings.append(f"{path.name}: Qavorel brand was not found.")
    for index, line in enumerate(text.splitlines(), start=1):
        if PRODUCT_LEGACY_NAME not in line:
            continue
        if _legacy_reference_allowed(line):
            continue
        errors.append(f"{path.name}:{index}: legacy brand leak: {_short(line)}")
    if re.search(r"\bAlphaHunter_[A-Za-z0-9_ -]*\.html\b", text):
        errors.append(f"{path.name}: legacy AlphaHunter attachment filename found.")
    if "Generated from saved AlphaHunter data" in text:
        errors.append(f"{path.name}: legacy saved-data phrase found.")
    if "outside the AlphaHunter folder" in text or "AlphaHunter folder" in text:
        errors.append(f"{path.name}: legacy workspace phrase found.")
    return {"path": str(path), "errors": errors, "warnings": warnings}


def _legacy_reference_allowed(line: str) -> bool:
    allowed_fragments = [
        "legacy_project_name",
        "PRODUCT_LEGACY_NAME",
        "projects.alphahunter",
        "projects/alphahunter",
        "ALPHAHUNTER_",
        "Qavorel was previously developed under the AlphaHunter project name",
        "legacy environment variables",
        "legacy namespace",
        "historical archived",
    ]
    return any(fragment in line for fragment in allowed_fragments)


def _short(value: str, limit: int = 220) -> str:
    clean = re.sub(r"\s+", " ", value).strip()
    return clean if len(clean) <= limit else clean[: limit - 3] + "..."


def _render_html(payload: dict[str, Any]) -> str:
    error_rows = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None.</li>"
    warning_rows = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None.</li>"
    files = "".join(f"<li>{escape(str(path))}</li>" for path in payload.get("files_scanned", [])) or "<li>None.</li>"
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        f"<title>{PRODUCT_BRAND} Brand Quality</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}"
        "main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}"
        "li{margin:6px 0}</style></head><body><main>"
        f"<h1>{PRODUCT_BRAND} Brand Quality - {escape(str(payload.get('status')))}</h1>"
        f"<p>Polished output scan for {PRODUCT_BRAND} user-facing surfaces.</p>"
        f"<h2>Errors</h2><ul>{error_rows}</ul>"
        f"<h2>Warnings</h2><ul>{warning_rows}</ul>"
        f"<h2>Files Scanned</h2><ul>{files}</ul>"
        "</main></body></html>"
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PRODUCT_BRAND} brand quality checker")
    parser.add_argument("--check-latest", action="store_true")
    parser.add_argument("--digest-dir", default=str(DEFAULT_DIGEST_DIR))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    args = parser.parse_args(argv)
    payload = check_brand_quality(digest_dir=args.digest_dir, output_dir=args.output_dir, write_outputs=True)
    print(f"{PRODUCT_BRAND} brand quality: {payload['status']}")
    return 0 if payload["status"] != "failed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
