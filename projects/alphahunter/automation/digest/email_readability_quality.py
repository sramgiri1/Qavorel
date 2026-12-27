"""Readability and ready-gate checks for compact Qavorel digest emails."""

from __future__ import annotations

import json
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._skip += 1
        elif tag in {"br", "li", "p", "div", "td", "th", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1
        elif tag in {"li", "p", "div", "td", "th", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self.parts)).strip()


def run_email_readability_quality(
    *,
    email_html: str | Path = "projects/alphahunter/output/automation/digests/latest_email_digest.html",
    email_text: str | Path = "projects/alphahunter/output/automation/digests/latest_email_digest.txt",
    digest_json: str | Path = "projects/alphahunter/output/automation/digests/latest_email_digest.json",
    manifest_path: str | Path = "projects/alphahunter/output/automation/digests/email_attachment_manifest.json",
    output_dir: str | Path = "projects/alphahunter/output/automation/digests",
    write_outputs: bool = True,
) -> dict[str, Any]:
    html_path = Path(email_html)
    text_path = Path(email_text)
    digest_payload = _read_json(Path(digest_json))
    manifest = _read_json(Path(manifest_path))
    html = html_path.read_text(encoding="utf-8", errors="replace") if html_path.exists() else ""
    plain = text_path.read_text(encoding="utf-8", errors="replace") if text_path.exists() else ""
    visible = _visible_text(html)
    lower_visible = visible.lower()
    errors: list[str] = []
    warnings: list[str] = []
    sections = {
        "sp500_ready": _section_source(html, "sp500-top-picks"),
        "emerging_ready": _section_source(html, "emerging-leaders"),
        "watchlist": _section_source(html, "not-ready-watchlist"),
        "reports": _section_source(html, "attached-reports"),
    }
    section_text = {key: _visible_text(value).lower() for key, value in sections.items()}
    if not html:
        errors.append("email HTML body is missing.")
    if not plain:
        warnings.append("plain text body is missing.")
    if (
        'data-requested-count-blocked="true"' in html
        or 'data-investment-ready-blocked="true"' in html
        or 'data-actionable-email-blocked="true"' in html
    ):
        payload = {
            **brand_metadata(),
            "status": "blocked",
            "email_html_path": str(html_path),
            "email_text_path": str(text_path),
            "html_body_size_bytes": len(html.encode("utf-8")),
            "setup_card_count": 0,
            "emerging_card_count": 0,
            "subject": str(digest_payload.get("subject") or ""),
            "attachments_enabled": manifest.get("attachments_enabled"),
            "warnings": ["normal email blocked because requested section counts were not filled."],
            "errors": [],
        }
        if write_outputs:
            out = Path(output_dir)
            out.mkdir(parents=True, exist_ok=True)
            json_path = out / "email_readability_quality.json"
            html_out = out / "email_readability_quality.html"
            json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            html_out.write_text(_render_html(payload), encoding="utf-8")
            payload["output_paths"] = {"json": str(json_path), "html": str(html_out)}
        return payload
    actionable_email = "s&p 500 top" in lower_visible and "emerging leaders / pre-breakout watch" in lower_visible
    fill_result = digest_payload.get("requested_count_fill") if isinstance(digest_payload.get("requested_count_fill"), dict) else {}
    if fill_result and fill_result.get("enabled") and fill_result.get("status") != "filled":
        errors.append("normal email was rendered when requested-count fill status is not filled.")
    if "s&p 500 top" not in lower_visible or "setups" not in lower_visible:
        errors.append("compact email is missing S&P 500 Top Setups.")
    if "emerging leaders / pre-breakout watch" not in lower_visible:
        errors.append("compact email is missing Emerging Leaders / Pre-Breakout Watch.")
    for forbidden in ("data_blocked", "data blocked", "avoid", "research plan pending", "invalid plan geometry"):
        if forbidden in section_text["sp500_ready"]:
            errors.append(f"main S&P 500 setup section includes hard-excluded status: {forbidden}")
        if forbidden in section_text["emerging_ready"]:
            errors.append(f"main Emerging Leaders section includes hard-excluded status: {forbidden}")
    if "target too stretched" in section_text["emerging_ready"]:
        errors.append("main Emerging Leaders section includes Target Too Stretched as a full card.")
    if not manifest.get("attachments_enabled", True):
        if "full html reports are attached" in lower_visible or re.search(r"\battached html reports\b", lower_visible):
            errors.append("--no-report-attachments email claims HTML reports are attached.")
        if "skipped: attachments_disabled" in lower_visible:
            errors.append("skipped attachment rows are visible in email body.")
        if "reports: attachments disabled for this run" not in lower_visible and "reports: attachments disabled for this run" not in plain.lower():
            errors.append("attachment-disabled copy is missing.")
    if lower_visible.count("why watch, not buy") > 1:
        errors.append("full repeated 'Why Watch, Not Buy' appears more than once in compact email.")
    if "event data unavailable" in lower_visible and ("news gate" not in lower_visible or "sandbox eligibility impact" not in lower_visible):
        errors.append("email says Event data unavailable without showing news gate status and sandbox eligibility impact.")
    if ("s&p 500 setup" in lower_visible or "emerging leader" in lower_visible) and "latest news" not in lower_visible:
        errors.append("setup email is missing per-card latest news/catalyst status.")
    if actionable_email:
        for forbidden in (
            "only 3",
            "only 0",
            "not ready",
            "not eligible",
            "watchlist only",
            "rejected",
            "failed gate",
            "ready emerging entries: none",
            "research plan pending",
            "watchlist - not ready yet",
            "additional watchlist",
            "nothing found",
            "0 emerging",
            "unable to find",
            "did not fill the list",
            "diagnostics were generated",
        ):
            if forbidden in lower_visible:
                errors.append(f"actionable email contains forbidden diagnostic text: {forbidden}")
    size_bytes = len(html.encode("utf-8"))
    if size_bytes > 75_000:
        errors.append("compact email body exceeds 75 KB.")
    elif size_bytes > 60_000:
        warnings.append("compact email body is nearing the 75 KB readability limit.")
    setup_cards = len(re.findall(r"S&P 500 Setup \d{2}", visible))
    emerging_cards = len(re.findall(r"Emerging Leader \d{2}", visible))
    setup_summary = _section_summary(digest_payload, "sp500_top5")
    emerging_summary = _section_summary(digest_payload, "emerging_leaders")
    setup_available = int(setup_summary.get("display_candidate_count") or setup_summary.get("complete_setup_count") or setup_cards or 0)
    emerging_available = int(emerging_summary.get("display_candidate_count") or emerging_summary.get("emerging_complete_count") or emerging_cards or 0)
    if setup_available >= 5 and setup_cards < 5:
        errors.append(f"S&P 500 Setups section has {setup_cards} card(s) despite at least 5 valid display candidates.")
    elif setup_cards < 5:
        warnings.append(f"fewer than 5 valid S&P setups are in the compact email ({setup_cards}).")
    if emerging_available >= 5 and emerging_cards < 5:
        errors.append(f"Emerging Leaders section has {emerging_cards} card(s) despite at least 5 valid display candidates.")
    elif emerging_cards < 5:
        warnings.append(f"fewer than 5 valid Emerging Leaders are in the compact email ({emerging_cards}).")
    for label, section_key in [("setup", "sp500_ready"), ("emerging", "emerging_ready")]:
        text = section_text[section_key]
        if text and "current price" not in text:
            errors.append(f"dark plan panel missing from {label} card: current price not shown.")
        if text and "reward/risk" not in text:
            errors.append(f"dark plan panel missing from {label} card: reward/risk not shown.")
        if text and "event risk" not in text:
            errors.append(f"dark plan panel missing from {label} card: event risk not shown.")
        if text and "news gate" not in text:
            errors.append(f"{label} card is missing News Gate status.")
        if text and "next condition" not in text:
            errors.append(f"{label} card is missing Next condition.")
    subject = str(digest_payload.get("subject") or "")
    if subject and re.search(r"\b\d+\s+Ready\b", subject, re.IGNORECASE):
        errors.append("subject reports ready-count language instead of section counts.")
    if subject and ("0 Emerging Ready" in subject or "3 Ready Setups" in subject):
        errors.append("subject contains ready-count failure language.")
    payload = {
        **brand_metadata(),
        "status": "failed" if errors else "passed_with_warnings" if warnings else "passed",
        "email_html_path": str(html_path),
        "email_text_path": str(text_path),
        "html_body_size_bytes": size_bytes,
        "setup_card_count": setup_cards,
        "emerging_card_count": emerging_cards,
        "subject": subject,
        "attachments_enabled": manifest.get("attachments_enabled"),
        "warnings": warnings,
        "errors": errors,
    }
    if write_outputs:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        json_path = out / "email_readability_quality.json"
        html_out = out / "email_readability_quality.html"
        json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        html_out.write_text(_render_html(payload), encoding="utf-8")
        payload["output_paths"] = {"json": str(json_path), "html": str(html_out)}
    return payload


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _section_summary(payload: dict[str, Any], section_id: str) -> dict[str, Any]:
    sections = payload.get("sections") if isinstance(payload.get("sections"), list) else []
    for section in sections:
        if isinstance(section, dict) and section.get("section_id") == section_id:
            summary = section.get("summary")
            return summary if isinstance(summary, dict) else {}
    return {}


def _section_source(html: str, section_name: str) -> str:
    marker = f'data-email-section="{section_name}"'
    start = html.find(marker)
    if start < 0:
        return ""
    next_start = html.find("data-email-section=", start + len(marker))
    return html[start: next_start if next_start > start else len(html)]


def _visible_text(html: str) -> str:
    parser = _VisibleTextParser()
    parser.feed(html or "")
    return parser.text


def _render_html(payload: dict[str, Any]) -> str:
    errors = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None.</li>"
    warnings = "".join(f"<li>{escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None.</li>"
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} Email Readability Quality</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}li{margin:6px 0}</style>"
        "</head><body><main>"
        f"<h1>{PRODUCT_BRAND} Email Readability Quality - {escape(str(payload.get('status')))}</h1>"
        f"<p>HTML body size: {escape(str(payload.get('html_body_size_bytes')))} bytes.</p>"
        f"<p>Setup cards: {escape(str(payload.get('setup_card_count')))}. Emerging cards: {escape(str(payload.get('emerging_card_count')))}.</p>"
        f"<p>Subject: {escape(str(payload.get('subject') or ''))}</p>"
        f"<h2>Errors</h2><ul>{errors}</ul><h2>Warnings</h2><ul>{warnings}</ul>"
        "</main></body></html>"
    )
