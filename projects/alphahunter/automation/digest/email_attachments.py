"""Email attachment packaging for local Qavorel reports."""

from __future__ import annotations

import json
import mimetypes
import re
import shutil
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path
from projects.alphahunter.branding.brand import (
    CORE_50_NAME,
    PRODUCT_BRAND,
    RESEARCH_CONSOLE_NAME,
    RESEARCH_PLANS_NAME,
    brand_metadata,
    brand_text,
)
from projects.alphahunter.branding.brand_assets import asset_cid, asset_data_uri, data_uri_img_tag, favicon_data_uri, inline_image_records

ATTACHMENT_HTML_PLACEHOLDER = '<div data-attachment-manifest-list="true">'
ATTACHMENT_TEXT_START = "ATTACHMENT_MANIFEST_LIST_START"
ATTACHMENT_TEXT_END = "ATTACHMENT_MANIFEST_LIST_END"


def build_attachment_manifest(
    digest_config: dict[str, Any],
    *,
    sp500_mode: bool = False,
    sp500_nightly_mode: bool = False,
    attach_reports: bool = False,
    attach_interactive_report: bool | None = None,
    attach_markdown_report: bool | None = None,
    attach_json_summary: bool | None = None,
    run_date: str | None = None,
) -> dict[str, Any]:
    output_dir = resolve_path(digest_config.get("output", {}).get("digest_dir", "projects/alphahunter/output/automation/digests"))
    package_dir = output_dir / "attachments"
    package_dir.mkdir(parents=True, exist_ok=True)
    for stale in package_dir.iterdir():
        if stale.is_file():
            try:
                stale.unlink()
            except OSError:
                pass
    config = digest_config.get("email_attachments", {}) if isinstance(digest_config.get("email_attachments"), dict) else {}
    brand_asset_config = digest_config.get("brand_assets", {}) if isinstance(digest_config.get("brand_assets"), dict) else {}
    enabled = bool(attach_reports or ((sp500_mode or sp500_nightly_mode) and config.get("enabled", True)))
    run_date = run_date or _date()
    max_total = int(float(config.get("max_total_attachment_mb", 15)) * 1024 * 1024)
    max_single = int(float(config.get("max_single_attachment_mb", 8)) * 1024 * 1024)
    max_inline_kb = int(config.get("email_max_inline_image_kb", brand_asset_config.get("email_max_inline_image_kb", 300)))
    attach_interactive = config.get("attach_interactive_report", True) if attach_interactive_report is None else attach_interactive_report
    attach_html = bool(config.get("attach_html_reports", True))
    attach_markdown = bool(config.get("attach_markdown_reports", config.get("attach_markdown_report", False))) if attach_markdown_report is None else attach_markdown_report
    attach_json = config.get("attach_json_summary", False) if attach_json_summary is None else attach_json_summary
    attachments = []
    inline_images = []
    warnings: list[str] = []
    errors: list[str] = []
    total = 0
    run_mode = "sp500-nightly" if sp500_nightly_mode else ("sp500_top5" if sp500_mode else "standard")
    for image in inline_image_records(run_mode):
        record = dict(image)
        if not record.get("embedded"):
            warnings.append(f"inline image missing: {record.get('source_path')}")
        elif int(record.get("size_bytes") or 0) > max_inline_kb * 1024:
            record["embedded"] = False
            record["attached_inline"] = False
            record["skipped_reason"] = "inline_image_size_limit"
            warnings.append(f"inline image skipped due to size limit: {record.get('filename')}")
        inline_images.append(record)

    specs = _attachment_specs(digest_config, sp500_mode=sp500_mode, sp500_nightly_mode=sp500_nightly_mode, run_date=run_date, attach_interactive=bool(attach_interactive), attach_html=attach_html, attach_markdown=bool(attach_markdown), attach_json=bool(attach_json))
    for spec in specs:
        source = _resolve_attachment_source(spec)
        record = {
            "display_name": spec["display_name"],
            "source_path": str(source),
            "file_path": str(source),
            "filename": _sanitize_filename(spec["filename"]),
            "expected_mime_type": _mime_type(Path(str(spec["filename"]))),
            "actual_mime_type": _mime_type(Path(str(spec["filename"]))),
            "valid_mime_type": True,
            "mime_type": _mime_type(Path(str(spec["filename"]))),
            "size_bytes": 0,
            "attached": False,
            "packaged_path": None,
            "skipped_reason": None,
            "static_html": bool(spec.get("static_html")),
        }
        record["valid_mime_type"] = record["actual_mime_type"] == record["expected_mime_type"]
        if not enabled:
            record["skipped_reason"] = "attachments_disabled"
            attachments.append(record)
            continue
        if not source.exists():
            record["skipped_reason"] = "missing_file"
            warnings.append(f"attachment missing: {source}")
            attachments.append(record)
            continue
        size = source.stat().st_size
        record["size_bytes"] = size
        if size > max_single:
            record["skipped_reason"] = "single_attachment_size_limit"
            warnings.append(f"skipped oversized attachment {source.name}")
            attachments.append(record)
            continue
        if total + size > max_total:
            record["skipped_reason"] = "total_attachment_size_limit"
            warnings.append(f"skipped {source.name}; total attachment size limit reached")
            attachments.append(record)
            continue
        target = package_dir / record["filename"]
        try:
            if source.suffix.lower() in {".html", ".md", ".txt"}:
                text = source.read_text(encoding="utf-8", errors="replace")
                target.write_text(_prepare_packaged_text(text, suffix=source.suffix.lower(), static_html=bool(spec.get("static_html"))), encoding="utf-8")
            else:
                shutil.copyfile(source, target)
        except Exception as exc:
            record["skipped_reason"] = f"copy_failed:{type(exc).__name__}"
            errors.append(f"could not package {source.name}: {type(exc).__name__}")
            attachments.append(record)
            continue
        size = target.stat().st_size
        record["size_bytes"] = size
        if size > max_single:
            record["skipped_reason"] = "single_attachment_size_limit"
            warnings.append(f"skipped oversized packaged attachment {target.name}")
            try:
                target.unlink()
            except OSError:
                pass
            attachments.append(record)
            continue
        if total + size > max_total:
            record["skipped_reason"] = "total_attachment_size_limit"
            warnings.append(f"skipped {target.name}; total attachment size limit reached")
            try:
                target.unlink()
            except OSError:
                pass
            attachments.append(record)
            continue
        total += size
        record["attached"] = True
        record["packaged_path"] = str(target)
        attachments.append(record)

    manifest = {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "mode": "sp500-nightly" if sp500_nightly_mode else ("sp500_top5" if sp500_mode else "standard"),
        "attachments_enabled": enabled,
        "sp500_mode": bool(sp500_mode),
        "sp500_mode_enabled": bool(sp500_mode),
        "sp500_nightly_mode": bool(sp500_nightly_mode),
        "sp500_nightly_mode_enabled": bool(sp500_nightly_mode),
        "inline_images": inline_images,
        "attachments": attachments,
        "report_attachments": attachments,
        "total_size_bytes": total,
        "errors": errors,
        "warnings": warnings,
    }
    manifest_path = output_dir / "email_attachment_manifest.json"
    manifest_html_path = output_dir / "email_attachment_manifest.html"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest_html_path.write_text(_render_manifest_html(manifest), encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    manifest["manifest_html_path"] = str(manifest_html_path)
    return manifest


def attachment_paths_from_manifest(manifest: dict[str, Any]) -> list[Path]:
    paths = []
    for item in manifest.get("attachments", []) if isinstance(manifest.get("attachments"), list) else []:
        if item.get("attached") and item.get("packaged_path"):
            paths.append(Path(str(item["packaged_path"])))
    return paths


def inline_image_paths_from_manifest(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    records = []
    for item in manifest.get("inline_images", []) if isinstance(manifest.get("inline_images"), list) else []:
        if item.get("embedded") and item.get("source_path"):
            records.append(item)
    return records


def _attachment_specs(
    config: dict[str, Any],
    *,
    sp500_mode: bool,
    sp500_nightly_mode: bool,
    run_date: str,
    attach_interactive: bool,
    attach_html: bool,
    attach_markdown: bool,
    attach_json: bool,
) -> list[dict[str, str]]:
    inputs = config.get("input_files", {})
    output = config.get("output", {})
    specs: list[dict[str, str]] = []
    prefix = "Qavorel_SP500_Nightly" if sp500_nightly_mode else ("Qavorel_SP500_Top_Setups" if sp500_mode else "Qavorel_Report")
    if attach_interactive:
        filename = f"Qavorel_Research_Console_Static_{run_date}.html" if sp500_nightly_mode else f"Qavorel_Research_Console_{run_date}.html"
        display_name = f"{RESEARCH_CONSOLE_NAME} Static HTML" if sp500_nightly_mode else RESEARCH_CONSOLE_NAME
        specs.append({"display_name": display_name, "source": output.get("latest_interactive_report", ""), "filename": filename, "static_html": "true"})
    if attach_html:
        if sp500_nightly_mode:
            specs.append({"display_name": "Qavorel S&P 500 Nightly Brief HTML Report", "source": output.get("latest_digest_html", ""), "filename": f"Qavorel_SP500_Nightly_Brief_{run_date}.html"})
            specs.append({"display_name": "Qavorel Movers HTML Report", "source": inputs.get("sp500_movers_html", ""), "filename": f"Qavorel_SP500_Top_Movers_{run_date}.html"})
            specs.append({"display_name": "Qavorel Setups HTML Report", "source": inputs.get("sp500_top_picks_html", inputs.get("sp500_top5_html", "")), "filename": f"Qavorel_SP500_Top_Setups_{run_date}.html"})
            if config.get("_emerging_leaders_enabled", True):
                specs.append({"display_name": "Qavorel Emerging Leaders HTML Report", "source": inputs.get("emerging_leaders_html", ""), "filename": f"Qavorel_Emerging_Leaders_{run_date}.html"})
            specs.append({"display_name": "Qavorel Setup Gate Diagnostics", "source": inputs.get("sp500_pick_gate_diagnostics_html", ""), "filename": f"Qavorel_SP500_Setup_Gate_Diagnostics_{run_date}.html"})
        elif sp500_mode:
            specs.append({"display_name": "Qavorel S&P 500 Top Setups HTML Report", "source": inputs.get("sp500_top5_html", ""), "fallback_source": inputs.get("sp500_top5_md", ""), "filename": f"Qavorel_SP500_Top_Setups_{run_date}.html"})
        specs.append({"display_name": f"{RESEARCH_PLANS_NAME} HTML Report", "source": inputs.get("research_plans_html", ""), "fallback_source": inputs.get("research_plans_md", ""), "filename": f"Qavorel_Research_Plans_{run_date}.html"})
        if sp500_mode:
            specs.append({"display_name": f"{CORE_50_NAME} HTML Report", "source": inputs.get("core_watchlist_html", ""), "fallback_source": inputs.get("core_watchlist_md", ""), "filename": f"Qavorel_Core50_Watchlist_{run_date}.html"})
            specs.append({"display_name": "Qavorel Setup Quality HTML Report", "source": inputs.get("research_setup_quality_html", ""), "fallback_source": inputs.get("research_setup_quality_md", ""), "filename": f"Qavorel_Setup_Quality_{run_date}.html"})
    if attach_markdown:
        if sp500_mode:
            specs.append({"display_name": "Qavorel S&P 500 Setup Report", "source": inputs.get("sp500_top5_md", ""), "filename": f"{prefix}_Research_Setups_{run_date}.md"})
        specs.append({"display_name": RESEARCH_PLANS_NAME, "source": inputs.get("research_plans_md", ""), "filename": f"{prefix}_Research_Plans_{run_date}.md"})
        if sp500_mode:
            specs.append({"display_name": CORE_50_NAME, "source": inputs.get("core_watchlist_md", ""), "filename": f"Qavorel_Core50_Watchlist_{run_date}.md"})
    if attach_json and sp500_mode:
        specs.append({"display_name": "Qavorel S&P 500 Setup JSON Summary", "source": inputs.get("sp500_top5_json", ""), "filename": f"{prefix}_Summary_{run_date}.json"})
    return [spec for spec in specs if spec.get("source")]


def _resolve_attachment_source(spec: dict[str, str]) -> Path:
    source = resolve_path(spec.get("source", ""))
    if source.exists():
        return source
    fallback = spec.get("fallback_source")
    if not fallback:
        return source
    fallback_path = resolve_path(fallback)
    if not fallback_path.exists():
        return source
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(_text_report_to_html(brand_text(fallback_path.read_text(encoding="utf-8", errors="replace")), title=spec.get("display_name", f"{PRODUCT_BRAND} Report")), encoding="utf-8")
    return source


def _text_report_to_html(text: str, *, title: str) -> str:
    favicon = favicon_data_uri()
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{escape(title)}</title>"
        f"<link rel=\"icon\" href=\"{favicon}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}.brand-header{text-align:center;border-bottom:1px solid #e5e7eb;margin-bottom:18px;padding-bottom:16px}.brand-header img{max-width:340px;width:70%;height:auto}pre{white-space:pre-wrap;line-height:1.45}</style>"
        "</head><body><main>"
        f"<div class=\"brand-header\">{data_uri_img_tag('horizontal_logo', width=340)}<h1>{escape(brand_text(title))}</h1></div><pre>{escape(brand_text(text))}</pre>"
        "</main></body></html>"
    )


def render_manifest_attachment_html(manifest: dict[str, Any]) -> str:
    items = manifest.get("attachments", []) if isinstance(manifest.get("attachments"), list) else []
    if not manifest.get("attachments_enabled", True):
        return '<div data-attachment-manifest-list="true"><p style="margin:0;color:#64748b;">Reports: attachments disabled for this run.</p></div>'
    if not items:
        return "<p>No report attachments were requested.</p>"
    rows = []
    for item in items:
        status = "attached" if item.get("attached") else f"skipped: {item.get('skipped_reason') or 'not attached'}"
        rows.append(
            "<li>"
            f"<strong>{escape(str(item.get('filename') or ''))}</strong> - {escape(status)}, "
            f"{escape(_size_label(item.get('size_bytes')))}"
            "</li>"
        )
    return (
        '<div data-attachment-manifest-list="true">'
        "<ul style=\"margin:6px 0 0;padding-left:18px;line-height:1.5;color:#374151;\">"
        + "".join(rows)
        + "</ul></div>"
    )


def render_manifest_attachment_text(manifest: dict[str, Any]) -> str:
    items = manifest.get("attachments", []) if isinstance(manifest.get("attachments"), list) else []
    if not manifest.get("attachments_enabled", True):
        return "- Reports: attachments disabled for this run."
    if not items:
        return "- No report attachments were requested."
    lines = []
    for item in items:
        status = "attached" if item.get("attached") else f"skipped: {item.get('skipped_reason') or 'not attached'}"
        lines.append(f"- {item.get('filename') or ''} - {status}, {_size_label(item.get('size_bytes'))}")
    return "\n".join(lines)


def inject_attachment_manifest_into_html(html: str, manifest: dict[str, Any]) -> str:
    replacement = render_manifest_attachment_html(manifest)
    pattern = r'<div\s+data-attachment-manifest-list="true"[^>]*>.*?</div>'
    updated, count = re.subn(pattern, replacement, html, count=1, flags=re.IGNORECASE | re.DOTALL)
    return updated if count else html.replace("</body>", replacement + "</body>", 1)


def inject_attachment_manifest_into_text(text: str, manifest: dict[str, Any]) -> str:
    replacement = render_manifest_attachment_text(manifest)
    pattern = rf"{ATTACHMENT_TEXT_START}.*?{ATTACHMENT_TEXT_END}"
    updated, count = re.subn(pattern, replacement, text, count=1, flags=re.DOTALL)
    return updated if count else text


def _prepare_packaged_text(text: str, *, suffix: str, static_html: bool = False) -> str:
    output = brand_text(text)
    if suffix == ".html":
        output = _replace_cid_images_with_data_uri(output)
        if static_html:
            output = _prepare_static_html_report(output)
        if "<link rel=\"icon\"" not in output.lower() and "<link rel='icon'" not in output.lower():
            output = output.replace("</head>", f'<link rel="icon" href="{favicon_data_uri()}"></head>', 1)
    return output


def _replace_cid_images_with_data_uri(html: str) -> str:
    replacements = {
        f"cid:{asset_cid('horizontal_logo')}": asset_data_uri("horizontal_logo", channel="report"),
        f"cid:{asset_cid('sp500_banner')}": asset_data_uri("sp500_banner", channel="report"),
        f"cid:{asset_cid('icon_mark')}": asset_data_uri("icon_mark", channel="report"),
    }
    for old, new in replacements.items():
        html = html.replace(old, new)
    return html


def _prepare_static_html_report(html: str) -> str:
    html = re.sub(r"(?is)<script\b[^>]*>.*?</script>", "", html)
    html = re.sub(r'\s+on[a-z]+\s*=\s*"[^"]*"', "", html, flags=re.IGNORECASE)
    html = re.sub(r"\s+on[a-z]+\s*=\s*'[^']*'", "", html, flags=re.IGNORECASE)
    html = re.sub(r"\s+hidden(?:=(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?", "", html, flags=re.IGNORECASE)
    reports_replacement = (
        '<section id="tab-reports" class="tab-panel">'
        "<h2>Reports</h2>"
        "<p>Static email attachment version. Local report paths are hidden here; use the attachment manifest for included report files.</p>"
        "</section>"
    )
    html = re.sub(r"(?is)<section\b[^>]*id=[\"']tab-reports[\"'][^>]*>.*?</section>", reports_replacement, html)
    html = re.sub(r"projects/alphahunter/output/[^\s<\"']+", "Local metadata path hidden in static attachment", html)
    html = re.sub(r"projects/alphahunter/[^\s<\"']+", "Local metadata path hidden in static attachment", html)
    html = re.sub(r"\b[\w./-]+\.md\b", "HTML report", html)
    static_css = (
        "<style id=\"qavorel-static-report-css\">"
        ".tab-panel{display:block!important}.tab-panel[hidden]{display:block!important}"
        ".tab-button,.tabs{display:none!important}"
        ".qavorel-static-note{margin:14px auto;max-width:1180px;padding:10px 14px;border:1px solid #bfdbfe;background:#eff6ff;color:#1e3a8a;border-radius:8px;font:14px Arial,sans-serif}"
        "</style>"
    )
    if "</head>" in html:
        html = html.replace("</head>", static_css + "</head>", 1)
    note = '<div class="qavorel-static-note">Static attachment version. All report sections are expanded for email-client preview.</div>'
    html = re.sub(r"(<body\b[^>]*>)", r"\1" + note, html, count=1, flags=re.IGNORECASE)
    return html


def _render_manifest_html(manifest: dict[str, Any]) -> str:
    inline_rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('display_name') or ''))}</td>"
        f"<td>{escape(str(item.get('content_id') or ''))}</td>"
        f"<td>{escape(str(item.get('filename') or ''))}</td>"
        f"<td>{escape(str(item.get('mime_type') or ''))}</td>"
        f"<td>{escape(str(item.get('size_bytes') or 0))}</td>"
        f"<td>{escape(str(item.get('embedded')))}</td>"
        f"<td>{escape(str(item.get('skipped_reason') or ''))}</td>"
        "</tr>"
        for item in manifest.get("inline_images", [])
    )
    rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('display_name') or ''))}</td>"
        f"<td>{escape(str(item.get('filename') or ''))}</td>"
        f"<td>{escape(str(item.get('expected_mime_type') or item.get('mime_type') or ''))}</td>"
        f"<td>{escape(str(item.get('actual_mime_type') or item.get('mime_type') or ''))}</td>"
        f"<td>{escape(str(item.get('valid_mime_type')))}</td>"
        f"<td>{escape(str(item.get('size_bytes') or 0))}</td>"
        f"<td>{escape(str(item.get('attached')))}</td>"
        f"<td>{escape(str(item.get('skipped_reason') or ''))}</td>"
        "</tr>"
        for item in manifest.get("attachments", [])
    )
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><title>Qavorel Attachment Manifest</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}table{width:100%;border-collapse:collapse;background:#fff}td,th{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}</style></head><body>"
        "<h1>Qavorel Attachment Manifest</h1>"
        f"<p>Mode: {escape(str(manifest.get('mode')))}. Total bytes: {escape(str(manifest.get('total_size_bytes')))}.</p>"
        "<h2>Inline Images</h2><table><thead><tr><th>Display name</th><th>Content ID</th><th>Filename</th><th>MIME</th><th>Size</th><th>Embedded</th><th>Skipped reason</th></tr></thead>"
        f"<tbody>{inline_rows}</tbody></table>"
        "<h2>Report Attachments</h2><table><thead><tr><th>Display name</th><th>Filename</th><th>Expected MIME</th><th>Actual MIME</th><th>Valid MIME</th><th>Size</th><th>Attached</th><th>Skipped reason</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></body></html>"
    )


def _sanitize_filename(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return value[:160] or "Qavorel_Report.txt"


def _mime_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".md":
        return "text/markdown"
    if suffix == ".json":
        return "application/json"
    if suffix == ".csv":
        return "text/csv"
    if suffix == ".html":
        return "text/html"
    if suffix == ".png":
        return "image/png"
    if suffix == ".ico":
        return "image/x-icon"
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _size_label(value: Any) -> str:
    try:
        size = int(value or 0)
    except (TypeError, ValueError):
        size = 0
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} B"


def _date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
