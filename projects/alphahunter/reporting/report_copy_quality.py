"""Lightweight copy-quality checks for rendered Qavorel reports."""

from __future__ import annotations

import json
import re
from collections import Counter
from html import escape as _html_escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import MARKET_BRIEF_NAME, PRODUCT_BRAND, RESEARCH_CONSOLE_NAME, SP500_BRIEF_NAME, brand_metadata
from projects.alphahunter.branding.brand_quality import check_brand_quality
from projects.alphahunter.branding.logo_quality import check_logo_quality
from projects.alphahunter.automation.digest.email_packaging_quality import run_email_packaging_quality
from projects.alphahunter.automation.digest.email_readability_quality import run_email_readability_quality
from projects.alphahunter.nightly.config import resolve_path

from .copy_simplifier import LONG_REPEATED_CAVEAT
from .report_ux_rules import MAX_COMMA_SEPARATED_FLAGS, MAX_REPEATED_CAVEAT_COUNT, MAX_VISIBLE_CELL_CHARS


DEFAULT_OUTPUT_DIR = Path("projects/alphahunter/output/automation/digests")


class _CellParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.cells: list[str] = []
        self._in_cell = False
        self._current: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"td", "th"}:
            self._in_cell = True
            self._current = []
        if self._in_cell and tag == "li":
            self._current.append("\n• ")
        elif self._in_cell and tag in {"br", "summary", "details"}:
            self._current.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._in_cell:
            text = "".join(self._current).strip()
            self.cells.append(text)
            self._in_cell = False
            self._current = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current.append(data)


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._skip_depth += 1
        elif tag in {"br", "li", "p", "div", "section", "header", "td", "th", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1
        elif tag in {"li", "p", "div", "section", "header", "td", "th", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)

    @property
    def text(self) -> str:
        return _clean(" ".join(self.parts))


def run_report_copy_quality(
    *,
    email_html: str | Path = "projects/alphahunter/output/automation/digests/latest_email_digest.html",
    interactive_html: str | Path = "projects/alphahunter/output/automation/digests/latest_interactive_report.html",
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    strict: bool = False,
) -> dict[str, Any]:
    output_path = resolve_path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    files = [resolve_path(email_html), resolve_path(interactive_html)]
    warnings: list[str] = []
    errors: list[str] = []
    details: dict[str, Any] = {}
    repeated_counter: Counter[str] = Counter()
    snake_case_examples: list[str] = []
    long_cells: list[dict[str, Any]] = []
    comma_cells: list[dict[str, Any]] = []
    branding_checks: dict[str, Any] = {
        "email_contains_qavorel_brief": False,
        "interactive_contains_qavorel_research_console": False,
        "human_readable_timestamp_present": False,
        "title_alignment_present": False,
        "email_contains_cta": False,
        "email_section_count": 0,
        "email_table_count": 0,
    }

    for path in files:
        if not path.exists():
            warnings.append(f"missing rendered report: {path}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        visible_parser = _VisibleTextParser()
        visible_parser.feed(text)
        visible = visible_parser.text
        lower_visible = visible.lower()
        lower_source = text.lower()
        if "latest_email_digest" in str(path):
            branding_checks["email_contains_qavorel_brief"] = PRODUCT_BRAND.lower() in lower_visible and (
                "market brief" in lower_visible or "s&p 500 nightly brief" in lower_visible
            )
            branding_checks["email_contains_cta"] = (
                "data-cta" in lower_source
                or "open interactive report" in lower_visible
                or "attached reports" in lower_visible
            )
            branding_checks["email_section_count"] = len(re.findall(r"data-email-section=", text, flags=re.IGNORECASE))
            branding_checks["email_table_count"] = len(re.findall(r"<table\b", text, flags=re.IGNORECASE))
            is_sp500_email = "s&p 500" in lower_visible or "sp500" in lower_visible
            for phrase in _banned_email_phrases():
                if phrase.lower() in lower_visible:
                    errors.append(f"banned email phrase found: {phrase}")
            for phrase in _banned_research_plan_phrases():
                if phrase.lower() in lower_visible:
                    errors.append(f"banned research plan phrase found: {phrase}")
            if re.search(r"\b[A-Z]{1,6}:\s+(?:Watch|Buy|Sell Review|Needs Review),\s+Setup:", visible):
                errors.append("compressed research plan row is visible in email.")
            if "Research Setup 01" in visible:
                for required in ("Setup type:", "ATR check:", "Volume confirmation:", "Relative strength:", "Entry zone R/R:", "Current price R/R:"):
                    if required.lower() not in lower_visible:
                        errors.append(f"research setup card is missing required display field: {required}")
            if "Invalid Plan Geometry" in visible and "latest_email_digest" in str(path):
                errors.append("invalid plan geometry is visible in email cards.")
            if is_sp500_email:
                if "s&p 500 nightly brief" in lower_visible and "cid:qavorel-sp500-banner" not in text:
                    errors.append("S&P 500 email hero does not include the Qavorel banner CID.")
                if "s&p 500 nightly brief" in lower_visible and "Qavorel S&P 500 Nightly Brief" not in text:
                    errors.append("S&P 500 email banner alt text is missing.")
                hero_match = re.search(r'<(?:div|header)[^>]*class="[^"]*hero[^"]*"[^>]*>(.*?)</(?:div|header)>', text, flags=re.IGNORECASE | re.DOTALL)
                if hero_match and "cid:qavorel-sp500-banner" in hero_match.group(1):
                    hero_parser = _VisibleTextParser()
                    hero_parser.feed(hero_match.group(1))
                    hero_text = hero_parser.text
                    hero_lower = hero_text.lower()
                    for phrase in [
                        "qavorel s&p 500 nightly brief",
                        "top movers",
                        "top setups",
                        "analysis ready",
                        "provider warning",
                        "saved data mode",
                        "no provider calls",
                    ]:
                        if phrase in hero_lower:
                            errors.append(f"S&P 500 email hero contains duplicate/status text: {phrase}")
                    residual = re.sub(r"generated\s+[a-z]+\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+[ap]m\s+\w+", "", hero_lower)
                    residual = _clean(residual)
                    if residual:
                        errors.append(f"S&P 500 email hero visible text should only contain generated date; found: {residual[:80]}")
                if re.search(r'<img[^>]+src=["\'](?:projects/alphahunter|/users/|file://)', lower_source):
                    errors.append("email image src uses a local filesystem path.")
                is_nightly_sp500_email = "s&p 500 nightly brief" in lower_visible
                if is_nightly_sp500_email:
                    compact_ready_email = (
                        "s&p 500 top" in lower_visible and "setups" in lower_visible
                    ) or "emerging leaders / pre-breakout watch" in lower_visible
                    sp500_ready_section = _section_source(text, "sp500-top-picks")
                    emerging_ready_section = _section_source(text, "emerging-leaders")
                    if "s&p 500 top" not in lower_visible or "movers" not in lower_visible:
                        errors.append("nightly S&P 500 email is missing the Top Movers section.")
                    if "s&p 500 ready setups" not in lower_visible and "top setups" not in lower_visible and "top picks" not in lower_visible:
                        errors.append("nightly S&P 500 email is missing the S&P 500 setup section.")
                    if "emerging leader ready entries" not in lower_visible and "emerging leaders" not in lower_visible:
                        errors.append("nightly S&P 500 email is missing the Emerging Leaders section.")
                    if compact_ready_email:
                        for forbidden in [
                            "research plan pending",
                            "target too stretched",
                            "data_blocked",
                            "data blocked",
                            "avoid",
                            "invalid plan geometry",
                        ]:
                            if forbidden in _visible_text(sp500_ready_section).lower():
                                errors.append(f"hard-excluded setup leaked into S&P 500 setup section: {forbidden}")
                            if forbidden in _visible_text(emerging_ready_section).lower():
                                errors.append(f"hard-excluded emerging candidate leaked into Emerging Leaders section: {forbidden}")
                        if len(text.encode("utf-8")) > 75_000:
                            errors.append("compact email body exceeds 75 KB.")
                    if not compact_ready_email:
                        for required in [
                            "time horizon",
                            "activation trigger",
                            "review signals",
                            "setup quality",
                            "price vs entry",
                            "event risk",
                            "mover window",
                            "follow-through watch",
                            "fade watch",
                            "sector mix",
                            "mover / pick overlap",
                        ]:
                            if required == "mover / pick overlap" and ("mover / setup overlap" in lower_visible or "mover/setup overlap" in lower_visible):
                                continue
                            if required not in lower_visible:
                                errors.append(f"nightly S&P 500 email is missing required management field: {required}.")
                    if "emerging leader" in lower_visible and not compact_ready_email:
                        for required in [
                            "plan snapshot",
                            "breakout level",
                            "distance",
                            "entry zone",
                            "target 1",
                            "target 2",
                            "invalidation",
                            "reward/risk",
                            "price vs breakout / entry",
                            "activation trigger",
                            "setup quality",
                            "volume / accumulation",
                            "relative strength",
                            "why this surfaced",
                            "why watch-first",
                            "review signals",
                            "event risk",
                            "data freshness",
                            "caution",
                            "next checks",
                        ]:
                            if required not in lower_visible:
                                errors.append(f"Emerging Leaders section is missing required field: {required}.")
                        if "why it matters" in lower_visible and "why this surfaced" not in lower_visible:
                            errors.append("Emerging Leaders section appears to use the old bullet-only card label.")
                        if "plan snapshot" not in lower_visible or "qavorel-metric-panel" not in lower_source:
                            errors.append("Emerging Leader cards are missing the shared dark metric panel.")
                        for incomplete in ["entry: n/a", "target 1: n/a", "target 2: n/a", "invalidation: n/a", "reward/risk: n/a"]:
                            if incomplete in lower_visible:
                                errors.append(f"Emerging Leader card shows incomplete plan field: {incomplete}.")
                    if "no complete s&p 500 picks" in lower_visible and not any(marker in lower_visible for marker in ("main blockers", "local repair attempted", "pick-gate diagnostics", "pick gate diagnostics")):
                        errors.append("nightly S&P 500 email has zero picks without blocker diagnostics.")
                    if "risk desk is scoped" not in lower_visible:
                        if "risk / data notes" not in lower_visible:
                            errors.append("nightly S&P 500 Risk Desk is not scoped to movers and setups.")
                    if "full core 50 table" in lower_visible:
                        errors.append("nightly S&P 500 email includes a full Core 50 table.")
                setup_count = len(re.findall(r"S&P 500 Setup \d{2}", visible))
                if setup_count > 5:
                    errors.append("S&P 500 email shows more than five setup cards.")
                if setup_count:
                    if compact_ready_email or "next condition" in lower_visible:
                        for required in ["Target 1", "Reward/Risk", "Event Risk", "Current Price", "Ideal Entry Zone", "Next condition", "Readiness Badge"]:
                            if required.lower() not in lower_visible:
                                errors.append(f"compact S&P 500 setup cards are missing required field: {required}.")
                    else:
                        for required in ["Target 1", "Why This Made Top 5", "Why Watch, Not Buy", "Data Freshness"]:
                            if required.lower() not in lower_visible:
                                errors.append(f"S&P 500 setup cards are missing required field: {required}.")
                    if "plan levels were repaired from local ohlcv" in lower_visible:
                        errors.append("diagnostic local-repair copy leaked into user-facing thesis.")
                    if "relative strength benchmark is unavailable" in lower_visible and "score was penalized" not in lower_visible and "relative strength context" not in lower_visible:
                        errors.append("benchmark-unavailable relative strength lacks explanation.")
                if setup_count and "research plan pending" in lower_visible:
                    errors.append("S&P 500 email renders a pending research plan as a full setup card.")
                for forbidden in [
                    "Entry: n/a",
                    "Target 1: n/a",
                    "Target 2: n/a",
                    "Invalidation: n/a",
                    "Reward/Risk: n/a",
                    "ATR Check: Unknown",
                    "Volume: Unknown",
                    "Relative Strength: Unknown",
                ]:
                    if forbidden.lower() in lower_visible:
                        errors.append(f"S&P 500 email shows incomplete setup field: {forbidden}")
                if re.search(r"href=[\"'](?:file:|projects/alphahunter|/users/)", lower_source):
                    errors.append("S&P 500 email uses a local filesystem href as a CTA.")
                if re.search(r"projects/alphahunter[^\s<>\"']+\.md\b", text, flags=re.IGNORECASE) or re.search(r"\b[\w.-]+\.md\b", visible):
                    errors.append("S&P 500 email body contains a Markdown report path or filename.")
                if "full core 50 table" in lower_visible or "full s&p 500 table" in lower_visible:
                    errors.append("S&P 500 email includes a full universe table.")
                if "open interactive report" in lower_visible and "attached reports" not in lower_visible:
                    errors.append("S&P 500 email uses a local-path CTA without attachment context.")
                if "file://" in lower_source:
                    errors.append("S&P 500 email contains file:// links.")
                if "attached reports" not in lower_visible and "reports: attachments disabled for this run" not in lower_visible:
                    warnings.append("S&P 500 email does not mention attached reports.")
                if re.search(r"/users/[^\s<]+", lower_source):
                    errors.append("S&P 500 email exposes raw absolute local paths in the main body.")
            if re.search(r"\b(?:STRONG_BUY|SELL_REVIEW|DATA_BLOCKED)\b", visible):
                errors.append("raw signal enum is visible in email summary.")
            if re.search(r"Generated\s+20\d{2}-|T\d{2}:", visible):
                errors.append("raw ISO timestamp is visible in email.")
            if branding_checks["email_section_count"] > 10:
                warnings.append(f"Email has {branding_checks['email_section_count']} visible section card(s); keep newsletter body concise.")
            if branding_checks["email_table_count"] > 2:
                warnings.append(f"Email has {branding_checks['email_table_count']} table(s); newsletter layout should avoid table-heavy presentation.")
            if not branding_checks["email_contains_cta"]:
                warnings.append("Email does not include a CTA-style link.")
        if re.search(r'<img[^>]+src=["\'](?:projects/alphahunter|/users/|file://)', lower_source):
            errors.append(f"{path.name}: image src uses a local filesystem path.")
        if "<img" in lower_source and " alt=" not in lower_source:
            errors.append(f"{path.name}: logo alt text may be missing.")
        if "latest_interactive_report" in str(path):
            branding_checks["interactive_contains_qavorel_research_console"] = PRODUCT_BRAND.lower() in lower_visible and "research console" in lower_visible
        if re.search(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+[AP]M\s+\w+", visible):
            branding_checks["human_readable_timestamp_present"] = True
        if 'text-align:center' in lower_source or 'text-align: center' in lower_source:
            branding_checks["title_alignment_present"] = True
        for phrase in _banned_visible_phrases():
            if phrase.lower() in lower_visible:
                warnings.append(f"banned visible phrase found in {path.name}: {phrase}")
        if "passed_with_warnings" in lower_visible:
            warnings.append(f"raw provider status visible in {path.name}: passed_with_warnings")
        hero_match = re.search(r'<(?:div|header)[^>]*class="[^"]*hero[^"]*"[^>]*>(.*?)</(?:div|header)>', text, flags=re.IGNORECASE | re.DOTALL)
        if hero_match:
            hero_parser = _VisibleTextParser()
            hero_parser.feed(hero_match.group(1))
            hero_text = hero_parser.text
            hero_lower = hero_text.lower()
            if "qavorel s&p 500 nightly brief" in hero_match.group(1).lower():
                for phrase in [
                    "qavorel s&p 500 nightly brief",
                    "top movers",
                    "top setups",
                    "analysis ready",
                    "provider warning",
                    "saved data mode",
                    "no provider calls",
                ]:
                    if phrase in hero_lower:
                        errors.append(f"{path.name}: S&P 500 hero contains duplicate/status text: {phrase}")
                residual = re.sub(r"generated\s+[a-z]+\s+\d{1,2},\s+\d{4},\s+\d{1,2}:\d{2}\s+[ap]m\s+\w+", "", hero_lower)
                residual = _clean(residual)
                if residual:
                    errors.append(f"{path.name}: S&P 500 hero visible text should only contain generated date; found: {residual[:80]}")
            if re.search(r"Generated\s+20\d{2}-|T\d{2}:", hero_text):
                warnings.append(f"raw ISO timestamp appears in hero for {path.name}")
        if re.search(r"\bOK\b", visible) and "header" in lower_source:
            warnings.append(f"standalone OK may be visible in {path.name}")
        parser = _CellParser()
        parser.feed(text)
        cells = parser.cells
        details[str(path)] = {"cell_count": len(cells)}
        for cell in cells:
            clean = _clean(cell)
            lower = clean.lower()
            if _path_like(clean):
                continue
            if len(clean) > MAX_VISIBLE_CELL_CHARS and "•" not in clean and "\n" not in cell:
                long_cells.append({"path": str(path), "length": len(clean), "text": clean[:240]})
            if LONG_REPEATED_CAVEAT in lower:
                repeated_counter[LONG_REPEATED_CAVEAT] += 1
            if _raw_snake_case_found(clean):
                snake_case_examples.append(clean[:160])
            if clean.count(",") >= MAX_COMMA_SEPARATED_FLAGS and _looks_like_flag_list(clean):
                comma_cells.append({"path": str(path), "text": clean[:200]})

    if long_cells:
        warnings.append(f"{len(long_cells)} visible table cell(s) exceed {MAX_VISIBLE_CELL_CHARS} characters without bullet/detail formatting.")
    repeated = {key: count for key, count in repeated_counter.items() if count > MAX_REPEATED_CAVEAT_COUNT}
    if repeated:
        warnings.append("Repeated caveat sentence appears too often.")
    if snake_case_examples:
        warnings.append(f"{len(snake_case_examples)} visible cell(s) contain raw snake_case flags.")
    if comma_cells:
        warnings.append(f"{len(comma_cells)} cell(s) look like comma-separated raw flag lists.")
    if not branding_checks["email_contains_qavorel_brief"]:
        warnings.append(f"Email does not visibly contain {MARKET_BRIEF_NAME} or {SP500_BRIEF_NAME}.")
    if not branding_checks["interactive_contains_qavorel_research_console"]:
        warnings.append(f"Interactive report does not visibly contain {RESEARCH_CONSOLE_NAME}.")
    if not branding_checks["human_readable_timestamp_present"]:
        warnings.append("Human-readable generated timestamp was not found.")
    if not branding_checks["title_alignment_present"]:
            warnings.append("Centered title alignment was not detected.")
    manifest_path = output_path / "email_attachment_manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}
        attachments = manifest.get("attachments", []) if isinstance(manifest.get("attachments"), list) else []
        attached = [item for item in attachments if item.get("attached")]
        if manifest.get("sp500_mode_enabled") or manifest.get("sp500_nightly_mode_enabled") or manifest.get("mode") in {"sp500_top5", "sp500-nightly"}:
            if any(str(item.get("filename") or "").lower().endswith(".md") for item in attached):
                errors.append("S&P 500 attachment manifest includes a Markdown attachment by default.")
            if manifest.get("attachments_enabled", True) and not any(str(item.get("filename") or "").lower().endswith(".html") for item in attached):
                warnings.append("S&P 500 attachment manifest has no attached HTML report.")
            if manifest.get("sp500_nightly_mode_enabled") and any("Broad" in str(item.get("display_name") or "") for item in attached):
                errors.append("nightly S&P 500 manifest uses a broad scanner report as a primary attachment.")
            if manifest.get("attachments_enabled", True) and manifest.get("sp500_nightly_mode_enabled") and not any("Emerging_Leaders" in str(item.get("filename") or "") for item in attached):
                errors.append("nightly S&P 500 manifest is missing the Emerging Leaders HTML report attachment.")
            if not manifest.get("manifest_html_path") and not (output_path / "email_attachment_manifest.html").exists():
                warnings.append("HTML attachment manifest was not found.")
    brand_quality = check_brand_quality(digest_dir=output_path, output_dir=Path("projects/alphahunter/output/branding"), write_outputs=True)
    if brand_quality.get("status") == "failed":
        errors.extend(f"brand quality: {item}" for item in brand_quality.get("errors", []))
    elif brand_quality.get("warnings"):
        warnings.extend(f"brand quality: {item}" for item in brand_quality.get("warnings", []))
    has_attachment_manifest = (output_path / "email_attachment_manifest.json").exists()
    if has_attachment_manifest:
        logo_quality = check_logo_quality(digest_dir=output_path, output_dir=Path("projects/alphahunter/output/branding"), write_outputs=True)
        if logo_quality.get("status") == "failed":
            errors.extend(f"logo quality: {item}" for item in logo_quality.get("errors", []))
        elif logo_quality.get("warnings"):
            warnings.extend(f"logo quality: {item}" for item in logo_quality.get("warnings", []))
    else:
        logo_quality = {"status": "skipped", "warnings": [], "errors": []}
    if has_attachment_manifest:
        packaging_quality = run_email_packaging_quality(digest_dir=output_path, output_dir=output_path, write_outputs=True)
        if packaging_quality.get("status") == "failed":
            errors.extend(f"email packaging quality: {item}" for item in packaging_quality.get("errors", []))
        elif packaging_quality.get("warnings"):
            warnings.extend(f"email packaging quality: {item}" for item in packaging_quality.get("warnings", []))
    else:
        packaging_quality = {"status": "skipped", "warnings": [], "errors": []}
    readability_quality = run_email_readability_quality(email_html=email_html, output_dir=output_path, write_outputs=True)
    if readability_quality.get("status") == "failed":
        errors.extend(f"email readability quality: {item}" for item in readability_quality.get("errors", []))
    elif readability_quality.get("warnings"):
        warnings.extend(f"email readability quality: {item}" for item in readability_quality.get("warnings", []))
    status = "failed" if errors or (strict and warnings) else "passed_with_warnings" if warnings else "passed"
    if strict and warnings:
        errors.extend(warnings)
    payload = {
        **brand_metadata(),
        "status": status,
        "strict": strict,
        "checks": {
            "max_visible_cell_chars": MAX_VISIBLE_CELL_CHARS,
            "max_repeated_caveat_count": MAX_REPEATED_CAVEAT_COUNT,
            "max_comma_separated_flags": MAX_COMMA_SEPARATED_FLAGS,
        },
        "details": details,
        "long_cells": long_cells[:25],
        "repeated_caveats": repeated,
        "snake_case_examples": snake_case_examples[:25],
        "comma_flag_cells": comma_cells[:25],
        "branding_checks": branding_checks,
        "brand_quality": brand_quality,
        "logo_quality": logo_quality,
        "email_packaging_quality": packaging_quality,
        "email_readability_quality": readability_quality,
        "warnings": warnings,
        "errors": errors,
    }
    json_path = output_path / "report_copy_quality.json"
    md_path = output_path / "report_copy_quality.md"
    html_path = output_path / "report_copy_quality.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(_render_markdown(payload), encoding="utf-8")
    html_path.write_text(_render_html(payload), encoding="utf-8")
    payload["output_paths"] = {"json": str(json_path), "markdown": str(md_path), "html": str(html_path)}
    return payload


def _render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Qavorel Report Copy Quality",
        "",
        f"- Status: {payload.get('status')}",
        f"- Strict mode: {payload.get('strict')}",
        "",
        "## Warnings",
        "",
    ]
    warnings = payload.get("warnings", [])
    lines.extend([f"- {warning}" for warning in warnings] or ["- None."])
    lines.extend(["", "## Long Cells", ""])
    for item in payload.get("long_cells", [])[:10]:
        lines.append(f"- {item.get('length')} chars: {item.get('text')}")
    if not payload.get("long_cells"):
        lines.append("- None.")
    lines.extend(["", "## Raw Flag Examples", ""])
    lines.extend([f"- {item}" for item in payload.get("snake_case_examples", [])[:10]] or ["- None."])
    lines.extend(["", "## Branding Checks", ""])
    checks = payload.get("branding_checks", {})
    if checks:
        for key, value in checks.items():
            lines.append(f"- {key}: {value}")
    else:
        lines.append("- None.")
    lines.append("")
    return "\n".join(lines)


def _render_html(payload: dict[str, Any]) -> str:
    warning_rows = "".join(f"<li>{_html_escape(str(item))}</li>" for item in payload.get("warnings", [])) or "<li>None.</li>"
    error_rows = "".join(f"<li>{_html_escape(str(item))}</li>" for item in payload.get("errors", [])) or "<li>None.</li>"
    checks = payload.get("branding_checks", {})
    check_rows = "".join(f"<tr><td>{_html_escape(str(key))}</td><td>{_html_escape(str(value))}</td></tr>" for key, value in checks.items())
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} Report Copy Quality</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:980px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}li{margin:6px 0}table{width:100%;border-collapse:collapse}td{border-bottom:1px solid #e5e7eb;padding:8px}</style>"
        "</head><body><main>"
        f"<h1>{PRODUCT_BRAND} Report Copy Quality - {_html_escape(str(payload.get('status')))}</h1>"
        "<h2>Errors</h2><ul>"
        f"{error_rows}</ul><h2>Warnings</h2><ul>{warning_rows}</ul>"
        "<h2>Branding Checks</h2><table>"
        f"{check_rows}</table>"
        "</main></body></html>"
    )


def _banned_visible_phrases() -> list[str]:
    return [
        "Nightly scanner",
        "scanner research summary",
        "Nightly Scanner MVP",
        "local report generated",
        "this file is local",
        "uses existing AlphaHunter outputs",
        "AlphaHunter Pre-Market Brief",
    ]


def _banned_email_phrases() -> list[str]:
    return [
        "Nightly scanner",
        "scanner research summary",
        "AlphaHunter Pre-Market Brief",
        "passed_with_warnings",
        "local outputs only",
        "full raw report table dump",
    ]


def _banned_research_plan_phrases() -> list[str]:
    return [
        "Plans generated:",
        "average Reward/Risk to Target 2",
        "Main caveat: Partial data warning requires review",
        "stop-loss order",
        "buy now",
        "sell now",
        "execute",
        "place order",
        "submit order",
        "copy trade",
    ]


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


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


def _raw_snake_case_found(value: str) -> bool:
    if "raw provider status" in value.lower():
        return False
    return bool(re.search(r"\b[a-z]+(?:_[a-z0-9]+){2,}\b", value))


def _looks_like_flag_list(value: str) -> bool:
    return bool(re.search(r"\b[a-z]+(?:_[a-z0-9]+)+\b", value)) or bool(re.search(r"\b[A-Z_]{4,}\b", value))


def _path_like(value: str) -> bool:
    return "/" in value and (".md" in value or ".html" in value or "projects/alphahunter" in value)
