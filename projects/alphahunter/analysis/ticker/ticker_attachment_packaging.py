"""Attachment packaging for ticker-analysis emails and reports."""

from __future__ import annotations

import base64
import html
import json
import re
import shutil
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class TickerAttachmentPolicy:
    attachments_enabled: bool = True
    attach_combined_tearsheet: bool = True
    attach_individual_chart_images: bool = False
    attach_pdf_report: bool = True
    attach_self_contained_html: bool = True
    attach_report_zip: bool = False
    attach_json: bool = False
    attach_markdown: bool = False
    inline_tearsheet: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TickerAttachment:
    role: str
    filename: str
    path: str
    content_id: str | None = None
    inline: bool = False
    attached: bool = True
    media_type: str = "application/octet-stream"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TickerAttachmentManifest:
    ticker: str
    generated_at: str
    policy: dict[str, Any]
    attachments: list[dict[str, Any]] = field(default_factory=list)
    inline_images: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def policy_from_request(request: Any) -> TickerAttachmentPolicy:
    enabled = bool(getattr(request, "attachments_enabled", False))
    if getattr(request, "ticker_analysis_no_attachments", False):
        enabled = False
    full = bool(getattr(request, "ticker_analysis_full_attachments", False))
    return TickerAttachmentPolicy(
        attachments_enabled=enabled,
        attach_combined_tearsheet=bool(getattr(request, "attach_combined_tearsheet", True) or getattr(request, "ticker_analysis_attach_tearsheet", False) or full),
        attach_individual_chart_images=bool(getattr(request, "attach_individual_chart_images", False) and full),
        attach_pdf_report=bool(getattr(request, "attach_pdf_report", True) or getattr(request, "ticker_analysis_attach_pdf", False) or full),
        attach_self_contained_html=bool(getattr(request, "attach_self_contained_html", True) or getattr(request, "ticker_analysis_attach_html", False) or full),
        attach_report_zip=bool(getattr(request, "attach_report_zip", False) or getattr(request, "ticker_analysis_attach_zip", False) or full),
        attach_json=bool(getattr(request, "attach_json", False) or getattr(request, "ticker_analysis_attach_json", False) or full),
        attach_markdown=bool(getattr(request, "attach_markdown", False) and full),
        inline_tearsheet=bool(getattr(request, "inline_tearsheet", True) and not getattr(request, "ticker_analysis_no_attachments", False)),
    )


def build_attachment_package(payload: dict[str, Any], output_dir: Path, policy: TickerAttachmentPolicy) -> dict[str, Any]:
    ticker = _safe_symbol(payload.get("ticker_resolution", {}).get("resolved_symbol") or payload.get("input") or "UNKNOWN")
    date_slug = _date_slug(payload.get("generated_at"))
    package_dir = output_dir / "attachments"
    package_dir.mkdir(parents=True, exist_ok=True)
    manifest = TickerAttachmentManifest(ticker=ticker, generated_at=str(payload.get("generated_at") or ""), policy=policy.to_dict())
    if not policy.attachments_enabled:
        _write_manifest(manifest, output_dir)
        return manifest.to_dict()

    tearsheet = payload.get("tearsheet", {}) if isinstance(payload.get("tearsheet"), dict) else {}
    if policy.attach_combined_tearsheet:
        src = Path(str(tearsheet.get("path") or ""))
        filename = f"Qavorel_{ticker}_Ticker_Tearsheet_{date_slug}.png"
        dst = package_dir / filename
        if src.exists():
            shutil.copyfile(src, dst)
            item = TickerAttachment("combined_tearsheet", filename, str(dst), content_id=tearsheet.get("content_id"), inline=policy.inline_tearsheet, media_type="image/png")
            manifest.attachments.append(item.to_dict())
            if policy.inline_tearsheet:
                manifest.inline_images.append({"source_path": str(dst), "content_id": tearsheet.get("content_id"), "filename": filename, "embedded": True, "role": "ticker_tearsheet"})
        else:
            manifest.errors.append("combined_tearsheet_missing")

    if policy.attach_pdf_report:
        filename = f"Qavorel_{ticker}_Ticker_Report_{date_slug}.pdf"
        try:
            from .ticker_pdf_report import write_ticker_pdf_report

            pdf = write_ticker_pdf_report(payload, output_dir, filename)
            manifest.attachments.append(TickerAttachment("pdf_report", filename, str(pdf["path"]), media_type="application/pdf").to_dict())
            manifest.warnings.extend(str(item) for item in pdf.get("warnings", []))
        except Exception as exc:
            manifest.errors.append(f"pdf_report_failed:{type(exc).__name__}")

    if policy.attach_self_contained_html:
        src = Path(str(payload.get("output_paths", {}).get("html") or ""))
        filename = f"Qavorel_{ticker}_Ticker_Report_{date_slug}.html"
        dst = package_dir / filename
        if src.exists():
            dst.write_text(make_self_contained_html(src.read_text(encoding="utf-8"), payload, output_dir), encoding="utf-8")
            manifest.attachments.append(TickerAttachment("self_contained_html", filename, str(dst), media_type="text/html").to_dict())
        else:
            manifest.errors.append("self_contained_html_source_missing")

    if policy.attach_json:
        src = Path(str(payload.get("output_paths", {}).get("json") or ""))
        filename = f"Qavorel_{ticker}_Ticker_Data_{date_slug}.json"
        dst = package_dir / filename
        if src.exists():
            shutil.copyfile(src, dst)
            manifest.attachments.append(TickerAttachment("json_data", filename, str(dst), media_type="application/json").to_dict())

    if policy.attach_markdown:
        src = Path(str(payload.get("output_paths", {}).get("markdown") or ""))
        filename = f"Qavorel_{ticker}_Ticker_Report_{date_slug}.md"
        dst = package_dir / filename
        if src.exists():
            shutil.copyfile(src, dst)
            manifest.attachments.append(TickerAttachment("markdown_report", filename, str(dst), media_type="text/markdown").to_dict())

    if policy.attach_individual_chart_images:
        for chart in _charts(payload):
            src = Path(str(chart.get("path") or ""))
            if src.exists():
                filename = f"Qavorel_{ticker}_{_safe_file_stem(chart.get('name'))}_{date_slug}.png"
                dst = package_dir / filename
                shutil.copyfile(src, dst)
                manifest.attachments.append(TickerAttachment("individual_chart", filename, str(dst), media_type="image/png").to_dict())

    if policy.attach_report_zip:
        zip_path = package_dir / f"Qavorel_{ticker}_Ticker_Report_{date_slug}.zip"
        _write_zip(zip_path, payload, output_dir, ticker, date_slug)
        manifest.attachments.append(TickerAttachment("report_zip", zip_path.name, str(zip_path), media_type="application/zip").to_dict())

    _write_manifest(manifest, output_dir)
    return manifest.to_dict()


def make_self_contained_html(html_text: str, payload: dict[str, Any], output_dir: Path) -> str:
    """Embed local chart references as data URIs for attachment-safe HTML."""
    replacements: dict[str, str] = {}
    for chart in _charts(payload):
        path = Path(str(chart.get("path") or ""))
        if path.exists():
            replacements[f"charts/{path.name}"] = _data_uri(path)
            replacements[str(path)] = _data_uri(path)
    tearsheet = payload.get("tearsheet", {}) if isinstance(payload.get("tearsheet"), dict) else {}
    tearsheet_path = Path(str(tearsheet.get("path") or ""))
    if tearsheet_path.exists():
        replacements[f"charts/{tearsheet_path.name}"] = _data_uri(tearsheet_path)
        replacements[str(tearsheet_path)] = _data_uri(tearsheet_path)
    result = html_text
    for old, new in replacements.items():
        result = result.replace(old, new)
    result = re.sub(r"(src=['\"])(/(?:Users|tmp)[^'\"]+)(['\"])", r"\1\3", result)
    return result


def attachment_paths(manifest: dict[str, Any]) -> list[Path]:
    paths = []
    for item in manifest.get("attachments", []):
        if item.get("attached", True):
            path = Path(str(item.get("path") or ""))
            if path.exists():
                paths.append(path)
    return paths


def inline_images(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in manifest.get("inline_images", []) if Path(str(item.get("source_path") or "")).exists()]


def render_manifest_html(manifest: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(str(item.get('role')))}</td><td>{html.escape(str(item.get('filename')))}</td><td>{html.escape(str(item.get('inline')))}</td><td>{html.escape(str(item.get('attached')))}</td></tr>"
        for item in manifest.get("attachments", [])
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Qavorel Ticker Attachment Manifest</title>"
        "<style>body{font-family:Arial,sans-serif;margin:24px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style></head><body>"
        f"<h1>Qavorel Ticker Attachment Manifest - {html.escape(str(manifest.get('ticker')))}</h1>"
        f"<p>Status: {'failed' if manifest.get('errors') else 'passed'}</p>"
        f"<table><thead><tr><th>Role</th><th>Filename</th><th>Inline</th><th>Attached</th></tr></thead><tbody>{rows}</tbody></table>"
        f"<h2>Errors</h2><pre>{html.escape(json.dumps(manifest.get('errors', []), indent=2))}</pre>"
        f"<h2>Warnings</h2><pre>{html.escape(json.dumps(manifest.get('warnings', []), indent=2))}</pre></body></html>"
    )


def _write_manifest(manifest: TickerAttachmentManifest, output_dir: Path) -> None:
    payload = manifest.to_dict()
    json_path = output_dir / "latest_ticker_attachment_manifest.json"
    html_path = output_dir / "latest_ticker_attachment_manifest.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_manifest_html(payload), encoding="utf-8")


def _write_zip(zip_path: Path, payload: dict[str, Any], output_dir: Path, ticker: str, date_slug: str) -> None:
    package_root = f"Qavorel_{ticker}_Ticker_Report_{date_slug}"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        html_src = Path(str(payload.get("output_paths", {}).get("html") or ""))
        if html_src.exists():
            index = make_self_contained_html(html_src.read_text(encoding="utf-8"), payload, output_dir)
            zf.writestr(f"{package_root}/index.html", index)
        for chart in _charts(payload):
            src = Path(str(chart.get("path") or ""))
            if src.exists():
                zf.write(src, f"{package_root}/charts/{src.name}")
        tearsheet = payload.get("tearsheet", {}) if isinstance(payload.get("tearsheet"), dict) else {}
        src = Path(str(tearsheet.get("path") or ""))
        if src.exists():
            zf.write(src, f"{package_root}/charts/{src.name}")
        json_src = Path(str(payload.get("output_paths", {}).get("json") or ""))
        if json_src.exists():
            zf.write(json_src, f"{package_root}/data/latest_ticker_analysis.json")
        zf.writestr(f"{package_root}/README.txt", "Qavorel ticker report package. Open index.html. Research only; no orders were placed.\n")


def _charts(payload: dict[str, Any]) -> list[dict[str, Any]]:
    charts = payload.get("charts", {}).get("charts", []) if isinstance(payload.get("charts"), dict) else []
    return [item for item in charts if isinstance(item, dict)]


def _data_uri(path: Path) -> str:
    suffix = path.suffix.lower()
    media = "image/png" if suffix == ".png" else "text/html" if suffix == ".html" else "application/octet-stream"
    return f"data:{media};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def _date_slug(value: Any) -> str:
    text = str(value or "")
    match = re.match(r"(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return "".join(match.groups())
    from datetime import datetime

    return datetime.now().strftime("%Y%m%d")


def _safe_symbol(value: Any) -> str:
    return "".join(ch for ch in str(value or "UNKNOWN").upper() if ch.isalnum() or ch in {"-", "."}) or "UNKNOWN"


def _safe_file_stem(value: Any) -> str:
    stem = re.sub(r"[^A-Za-z0-9]+", "_", str(value or "Chart")).strip("_")
    return stem[:60] or "Chart"
