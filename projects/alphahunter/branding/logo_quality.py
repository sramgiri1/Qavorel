"""Quality checks for Qavorel logo assets and generated logo usage."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from projects.alphahunter.nightly.config import resolve_path

from .brand import PRODUCT_BRAND, brand_metadata
from .brand_assets import (
    ASSET_ROLES,
    SOURCE_ASSETS,
    asset_cid,
    favicon_ico_path,
    favicon_path,
    missing_source_assets,
    optimized_asset_path,
)


DEFAULT_OUTPUT_DIR = Path("projects/alphahunter/output/branding")
DEFAULT_DIGEST_DIR = Path("projects/alphahunter/output/automation/digests")


class _ImageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.images: list[dict[str, str]] = []
        self.icons: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "img":
            self.images.append(values)
        if tag.lower() == "link" and values.get("rel", "").lower() == "icon":
            self.icons.append(values)


def check_logo_quality(
    *,
    digest_dir: str | Path = DEFAULT_DIGEST_DIR,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    write_outputs: bool = True,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    details: dict[str, Any] = {
        "source_assets": {},
        "optimized_assets": {},
        "files_scanned": [],
    }

    for missing in missing_source_assets():
        errors.append(str(missing))
    for role, filename in SOURCE_ASSETS.items():
        path = resolve_path(Path("projects/alphahunter/branding/assets/source") / filename)
        details["source_assets"][role] = {"path": str(path), "exists": path.exists(), "size_bytes": path.stat().st_size if path.exists() else 0}

    for role in ASSET_ROLES:
        for channel in ("email", "report"):
            path = optimized_asset_path(role, channel=channel)
            exists = path.exists()
            details["optimized_assets"][f"{role}_{channel}"] = {
                "path": str(path),
                "exists": exists,
                "size_bytes": path.stat().st_size if exists else 0,
            }
            if not exists:
                errors.append(f"optimized {channel} asset missing for {role}: {path}")
    for favicon in (favicon_path(32), favicon_path(16), favicon_ico_path()):
        if not favicon.exists():
            errors.append(f"favicon asset missing: {favicon}")

    digest_path = resolve_path(digest_dir)
    latest_files = _latest_files(digest_path)
    for path in latest_files:
        result = _scan_html_file(path)
        details["files_scanned"].append(result)
        errors.extend(result["errors"])
        warnings.extend(result["warnings"])

    manifest_path = digest_path / "email_attachment_manifest.json"
    if manifest_path.exists():
        manifest_result = _scan_manifest(manifest_path)
        details["manifest"] = manifest_result
        errors.extend(manifest_result["errors"])
        warnings.extend(manifest_result["warnings"])
    else:
        warnings.append(f"attachment manifest not found: {manifest_path}")

    status = "failed" if errors else "passed_with_warnings" if warnings else "passed"
    payload = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "status": status,
        "details": details,
        "errors": errors,
        "warnings": warnings,
    }
    if write_outputs:
        out = resolve_path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        json_path = out / "latest_logo_quality.json"
        html_path = out / "latest_logo_quality.html"
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        html_path.write_text(_render_html(payload), encoding="utf-8")
        payload["output_paths"] = {"json": str(json_path), "html": str(html_path)}
    return payload


def _latest_files(digest_dir: Path) -> list[Path]:
    candidates = [
        digest_dir / "latest_email_digest.html",
        digest_dir / "latest_interactive_report.html",
        digest_dir / "email_attachment_manifest.html",
        Path("projects/alphahunter/output/nightly/sp500_movers/latest_sp500_movers.html"),
        Path("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top5.html"),
        Path("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks.html"),
        Path("projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.html"),
        Path("projects/alphahunter/output/nightly/research_plans/latest_research_plans.html"),
    ]
    manifest = digest_dir / "email_attachment_manifest.json"
    if manifest.exists():
        try:
            payload = json.loads(manifest.read_text(encoding="utf-8"))
        except Exception:
            payload = {}
        for item in payload.get("report_attachments") or payload.get("attachments") or []:
            if not isinstance(item, dict) or not item.get("attached"):
                continue
            path = item.get("packaged_path") or item.get("source_path") or item.get("file_path")
            if isinstance(path, str) and path.lower().endswith(".html"):
                candidates.append(Path(path))
    seen: set[Path] = set()
    files: list[Path] = []
    for candidate in candidates:
        path = resolve_path(candidate)
        if path.exists() and path not in seen:
            files.append(path)
            seen.add(path)
    return files


def _scan_html_file(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    lower = text.lower()
    errors: list[str] = []
    warnings: list[str] = []
    parser = _ImageParser()
    parser.feed(text)

    for image in parser.images:
        src = image.get("src", "")
        alt = image.get("alt", "")
        if not alt.strip():
            errors.append(f"{path.name}: image missing alt text.")
        if _local_image_src(src):
            errors.append(f"{path.name}: local image path used in img src.")
        if src.lower().startswith("file://"):
            errors.append(f"{path.name}: file:// image path used.")

    if "latest_email_digest.html" in str(path):
        if "s&p 500 nightly brief" in lower:
            if f"cid:{asset_cid('sp500_banner')}" not in text:
                errors.append("latest_email_digest.html: S&P 500 email does not reference the Qavorel banner CID.")
            if "Qavorel S&P 500 Nightly Brief" not in text:
                errors.append("latest_email_digest.html: S&P 500 banner fallback text is missing.")
        if "cid:" not in text:
            warnings.append("latest_email_digest.html: no CID logo reference found.")
    elif path.suffix.lower() == ".html" and parser.images:
        if not any((image.get("src") or "").startswith("data:image/") for image in parser.images):
            errors.append(f"{path.name}: HTML report logo is not embedded as a data URI.")

    if "latest_interactive_report.html" in str(path) and parser.icons:
        if not any((icon.get("href") or "").startswith("data:image/") for icon in parser.icons):
            errors.append(f"{path.name}: favicon is not embedded as a data URI.")

    if re.search(r'<img[^>]+src=["\'](?:projects/alphahunter|/users/|file://)', lower):
        errors.append(f"{path.name}: local filesystem image reference detected.")

    return {
        "path": str(path),
        "image_count": len(parser.images),
        "favicon_count": len(parser.icons),
        "errors": errors,
        "warnings": warnings,
    }


def _scan_manifest(path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"path": str(path), "errors": [f"could not parse attachment manifest: {type(exc).__name__}"], "warnings": []}
    inline_images = manifest.get("inline_images", []) if isinstance(manifest.get("inline_images"), list) else []
    if not inline_images:
        errors.append("attachment manifest does not include inline_images.")
    cids = {str(item.get("content_id") or "") for item in inline_images if isinstance(item, dict)}
    if manifest.get("sp500_mode_enabled") or manifest.get("sp500_nightly_mode_enabled"):
        if asset_cid("sp500_banner") not in cids:
            errors.append("S&P 500 attachment manifest is missing the banner inline image.")
    for item in inline_images:
        if not isinstance(item, dict):
            continue
        if item.get("embedded") and not Path(str(item.get("source_path") or "")).exists():
            errors.append(f"inline image source missing: {item.get('source_path')}")
        if not item.get("embedded"):
            warnings.append(f"inline image skipped: {item.get('filename')} - {item.get('skipped_reason')}")
    return {
        "path": str(path),
        "inline_image_count": len(inline_images),
        "content_ids": sorted(cids),
        "errors": errors,
        "warnings": warnings,
    }


def _local_image_src(src: str) -> bool:
    value = src.lower()
    return value.startswith("projects/") or value.startswith("/users/") or "projects/alphahunter" in value


def _render_html(payload: dict[str, Any]) -> str:
    errors = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None.</li>"
    warnings = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None.</li>"
    files = payload.get("details", {}).get("files_scanned", [])
    file_rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('path') or ''))}</td>"
        f"<td>{escape(str(item.get('image_count') or 0))}</td>"
        f"<td>{escape(str(item.get('favicon_count') or 0))}</td>"
        f"<td>{escape(str(len(item.get('errors') or [])))}</td>"
        "</tr>"
        for item in files
    )
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        f"<title>{PRODUCT_BRAND} Logo Quality</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}"
        "main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}"
        "li{margin:6px 0}table{width:100%;border-collapse:collapse}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head><body><main>"
        f"<h1>{PRODUCT_BRAND} Logo Quality - {escape(str(payload.get('status')))}</h1>"
        f"<h2>Errors</h2><ul>{errors}</ul>"
        f"<h2>Warnings</h2><ul>{warnings}</ul>"
        "<h2>Files Scanned</h2><table><thead><tr><th>Path</th><th>Images</th><th>Favicons</th><th>Errors</th></tr></thead>"
        f"<tbody>{file_rows}</tbody></table>"
        "</main></body></html>"
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{PRODUCT_BRAND} logo quality checker")
    parser.add_argument("--check-latest", action="store_true")
    parser.add_argument("--digest-dir", default=str(DEFAULT_DIGEST_DIR))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    args = parser.parse_args(argv)
    payload = check_logo_quality(digest_dir=args.digest_dir, output_dir=args.output_dir, write_outputs=True)
    print(f"{PRODUCT_BRAND} logo quality: {payload['status']}")
    return 0 if payload["status"] != "failed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
