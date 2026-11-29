"""Email packaging checks for Qavorel digest artifacts."""

from __future__ import annotations

import json
import re
from collections import Counter
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import brand_metadata
from projects.alphahunter.nightly.config import resolve_path


def run_email_packaging_quality(
    *,
    digest_dir: str | Path = "projects/alphahunter/output/automation/digests",
    output_dir: str | Path | None = None,
    write_outputs: bool = True,
) -> dict[str, Any]:
    digest_path = resolve_path(str(digest_dir))
    output_path = resolve_path(str(output_dir or digest_path))
    output_path.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    errors: list[str] = []
    details: dict[str, Any] = {}

    email_html_path = digest_path / "latest_email_digest.html"
    email_text = email_html_path.read_text(encoding="utf-8", errors="replace") if email_html_path.exists() else ""
    details["email_html_bytes"] = len(email_text.encode("utf-8"))
    if not email_text.strip():
        errors.append("email HTML body is missing.")
    if details["email_html_bytes"] > 100_000:
        errors.append("email HTML body exceeds 100 KB.")
    elif details["email_html_bytes"] > 80_000:
        warnings.append("email HTML body exceeds 80 KB.")
    if "AlphaHunter" in email_text:
        errors.append("AlphaHunter appears in Qavorel polished email output.")
    if re.search(r'<img[^>]+src=["\'](?:projects/alphahunter|/users/|file://)', email_text, flags=re.IGNORECASE):
        errors.append("email image src uses a local filesystem path.")

    manifest = _load_json(digest_path / "email_attachment_manifest.json")
    attachments = manifest.get("attachments", []) if isinstance(manifest.get("attachments"), list) else []
    inline_images = manifest.get("inline_images", []) if isinstance(manifest.get("inline_images"), list) else []
    if not inline_images:
        warnings.append("attachment manifest has no inline image records.")
    attached_filenames = [str(item.get("filename") or "") for item in attachments if item.get("attached")]
    for item in attachments:
        filename = str(item.get("filename") or "")
        actual_mime = str(item.get("actual_mime_type") or item.get("mime_type") or "")
        if filename.lower().endswith(".html") and actual_mime != "text/html":
            errors.append(f".html attachment has invalid MIME type in manifest: {filename} -> {actual_mime}")
        if filename.lower().endswith(".html") and not item.get("valid_mime_type", True):
            errors.append(f".html attachment manifest MIME validation failed: {filename}")
        if item.get("attached") and int(item.get("size_bytes") or 0) > 500_000:
            warnings.append(f"attachment exceeds 500 KB: {filename}")
    for filename in attached_filenames:
        if filename and filename not in email_text:
            errors.append(f"attachment list does not include attached filename: {filename}")

    for item in attachments:
        if not item.get("attached") or not str(item.get("filename") or "").lower().endswith(".html"):
            continue
        path = Path(str(item.get("packaged_path") or ""))
        if not path.exists():
            errors.append(f"attached HTML file missing from package directory: {item.get('filename')}")
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        lower = html.lower()
        if "<script" in lower and "interactive" not in str(item.get("filename") or "").lower():
            errors.append(f"attached static HTML report contains script tags: {item.get('filename')}")
        if re.search(r'<img[^>]+src=["\'](?:projects/alphahunter|/users/|file://)', lower):
            errors.append(f"attached HTML report has broken/local image path: {item.get('filename')}")
        if "Qavorel_Research_Console_Static" in str(item.get("filename") or ""):
            if ".md" in html or "projects/alphahunter" in html:
                errors.append("Research Console static attachment leaks .md or projects/alphahunter paths in primary report.")
        if "AlphaHunter" in html:
            errors.append(f"AlphaHunter appears in polished attached report: {item.get('filename')}")

    risk_duplicates = _risk_duplicates(email_text)
    if risk_duplicates:
        errors.append(f"Risk Desk contains duplicate ticker/risk rows: {', '.join(risk_duplicates)}")

    emerging = _load_json("projects/alphahunter/output/nightly/emerging_leaders/latest_emerging_leaders.json")
    emerging_items = emerging.get("emerging_leaders", emerging.get("leaders", [])) if isinstance(emerging, dict) else []
    for item in emerging_items if isinstance(emerging_items, list) else []:
        if str(item.get("completion_status") or "") != "complete":
            continue
        if str(item.get("atr_check") or "") == "Target Too Stretched" or str(item.get("target_2_status") or "") == "too_stretched":
            errors.append(f"Emerging Leader Target 2 is too stretched but displayed as primary: {item.get('ticker')}")
        if float(item.get("base_quality_score") or 0) < 40 and not item.get("early_stage_warning"):
            errors.append(f"Emerging candidate has base score < 40 without early-stage warning: {item.get('ticker')}")
        if float(item.get("base_quality_score") or 0) < 40 and str(item.get("setup_type") or "") == "Pre-Breakout Base":
            errors.append(f"Low-base candidate is labeled as a clean pre-breakout base: {item.get('ticker')}")

    movers = _load_json("projects/alphahunter/output/nightly/sp500_movers/latest_sp500_movers.json")
    mover_items = movers.get("movers", []) if isinstance(movers, dict) else []
    for item in mover_items if isinstance(mover_items, list) else []:
        current = _num(item.get("current_price"))
        follow = _num(item.get("follow_through_watch_level"))
        fade = _num(item.get("fade_watch_level"))
        move = _num(item.get("percent_change_1d"))
        if current is None or follow is None or move is None:
            continue
        if move < 0 and follow > current:
            errors.append(f"downside mover follow-through level is above current price: {item.get('ticker')}")
        if move > 0 and follow < current:
            errors.append(f"upside mover follow-through level is below current price: {item.get('ticker')}")
        if move < 0 and fade is not None and fade < current:
            errors.append(f"downside mover fade/reclaim level is below current price: {item.get('ticker')}")
        if move > 0 and fade is not None and fade > current:
            errors.append(f"upside mover fade level is above current price: {item.get('ticker')}")

    picks = _load_json("projects/alphahunter/output/nightly/core_watchlist/latest_sp500_top_picks.json")
    pick_items = picks.get("top5", []) if isinstance(picks, dict) else []
    scores = [_num(item.get("setup_quality_score")) for item in pick_items if isinstance(item, dict)]
    scores = [score for score in scores if score is not None]
    if scores and all(score >= 100 for score in scores):
        errors.append("setup quality is 100/100 for all cards.")
    if len(set(scores)) == 1 and len(scores) > 1:
        warnings.append("all setup quality scores are identical.")

    payload = {
        **brand_metadata(),
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "details": details,
        "warnings": warnings,
        "errors": errors,
    }
    if write_outputs:
        json_path = output_path / "email_packaging_quality.json"
        html_path = output_path / "email_packaging_quality.html"
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        html_path.write_text(_render_html(payload), encoding="utf-8")
        payload["output_paths"] = {"json": str(json_path), "html": str(html_path)}
    return payload


def _risk_duplicates(html: str) -> list[str]:
    text = re.sub(r"<[^>]+>", "\n", html)
    matches = re.findall(r"\b([A-Z]{1,6})\s+((?:Partial data warning|Relative strength benchmark unavailable|Event data unavailable))", text)
    counts = Counter(f"{ticker} {label}" for ticker, label in matches)
    return [key for key, count in counts.items() if count > 1]


def _load_json(path: str | Path) -> dict[str, Any]:
    try:
        return json.loads(resolve_path(str(path)).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _num(value: Any) -> float | None:
    try:
        if value in {None, ""}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _render_html(payload: dict[str, Any]) -> str:
    warnings = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None.</li>"
    errors = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None.</li>"
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><title>Qavorel Email Packaging Quality</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}li{margin:6px 0}</style>"
        "</head><body><main><h1>Qavorel Email Packaging Quality</h1>"
        f"<p>Status: <strong>{escape(str(payload.get('status')))}</strong></p>"
        f"<h2>Errors</h2><ul>{errors}</ul><h2>Warnings</h2><ul>{warnings}</ul>"
        "</main></body></html>"
    )
