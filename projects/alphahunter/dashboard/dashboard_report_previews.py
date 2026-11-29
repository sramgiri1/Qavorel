"""Browser-friendly previews for email/report artifacts linked from the dashboard."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_assets import asset_cid, asset_data_uri

from .dashboard_config import ARTIFACT_ROOT, LATEST_DASHBOARD_HTML


REPORT_PREVIEW_DIR = LATEST_DASHBOARD_HTML.parent / "report_previews"
LATEST_EMAIL_DIGEST_PREVIEW = REPORT_PREVIEW_DIR / "latest_email_digest.html"


def generate_dashboard_report_previews(*, artifact_root: str | Path = ARTIFACT_ROOT, output_dir: str | Path = REPORT_PREVIEW_DIR) -> dict[str, Any]:
    root = Path(artifact_root)
    preview_dir = Path(output_dir)
    preview_dir.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, Any] = {}
    digest_source = root / "automation" / "digests" / "latest_email_digest.html"
    if digest_source.exists():
        digest_preview = preview_dir / LATEST_EMAIL_DIGEST_PREVIEW.name
        digest_preview.write_text(_email_digest_browser_preview(digest_source.read_text(encoding="utf-8")), encoding="utf-8")
        outputs["latest_email_digest_preview"] = str(digest_preview)
    return outputs


def _email_digest_browser_preview(html_text: str) -> str:
    preview = html_text
    for role in ["sp500_banner", "horizontal_logo", "icon_mark"]:
        preview = preview.replace(f"cid:{asset_cid(role)}", asset_data_uri(role, channel="report"))
    preview = _inject_browser_preview_style(preview)
    return preview


def _inject_browser_preview_style(html_text: str) -> str:
    style = """
<style id="qavorel-browser-preview-style">
  body { min-height: 100vh; }
  img[src^="cid:"] { display: none !important; }
  .qavorel-browser-preview-note {
    max-width: 760px;
    margin: 18px auto 0;
    padding: 10px 14px;
    border: 1px solid #dbe4ef;
    border-radius: 10px;
    background: #f8fafc;
    color: #475569;
    font: 12px/1.45 Arial, Helvetica, sans-serif;
  }
</style>
"""
    note = (
        '<div class="qavorel-browser-preview-note">'
        "Browser preview: inline email images are embedded here for local review. "
        "The sent email still uses CID images for mail-client compatibility."
        "</div>"
    )
    if "</head>" in html_text:
        html_text = html_text.replace("</head>", f"{style}</head>", 1)
    else:
        html_text = style + html_text
    if "<body" in html_text:
        return re.sub(r"(<body\b[^>]*>)", r"\1" + note, html_text, count=1, flags=re.IGNORECASE)
    return note + html_text
