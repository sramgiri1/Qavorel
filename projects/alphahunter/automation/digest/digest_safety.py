"""Safety checks for generated Qavorel email digests."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from projects.alphahunter.nightly.production_hygiene import contains_fixture_ticker_text

from .html_renderer import DIGEST_DISCLAIMER


SCANNER_DISCLAIMER = "This scanner output is for research purposes only and is not investment advice. It does not recommend buying, selling, or holding any security."

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"\bstrong buy\b",
    r"\bstrong sell\b",
    r"\btrade now\b",
    r"\benter position\b",
    r"\bexit position\b",
    r"\bguaranteed\b",
    r"\bsure thing\b",
    r"\bwill outperform\b",
    r"\bskyrocket\b",
    r"\bmoonshot\b",
    r"\brisk-free\b",
    r"\bnext NVIDIA\b",
    r"\bnext Sandisk\b",
    r"\bfinancial advice\b",
]

SECRET_ENV_KEYS = [
    "QAVOREL_SMTP_PASSWORD",
    "QAVOREL_FMP_API_KEY",
    "QAVOREL_FINNHUB_API_KEY",
    "QAVOREL_POLYGON_API_KEY",
    "ALPHAHUNTER_SMTP_PASSWORD",
    "ALPHAHUNTER_FMP_API_KEY",
    "ALPHAHUNTER_FINNHUB_API_KEY",
    "ALPHAHUNTER_POLYGON_API_KEY",
]


@dataclass
class DigestSafetyResult:
    passed: bool
    status: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def run_digest_safety_checks(html: str, text: str, subject: str, *, fake_secret_values: list[str] | None = None) -> DigestSafetyResult:
    warnings: list[str] = []
    errors: list[str] = []
    combined = "\n".join([subject or "", html or "", text or ""])
    if DIGEST_DISCLAIMER not in combined and SCANNER_DISCLAIMER not in combined:
        errors.append("required disclaimer missing")
    if not html.strip():
        errors.append("HTML digest is empty")
    if not text.strip():
        errors.append("plain-text digest is empty")
    banned = find_banned_language(combined)
    if banned:
        errors.append(f"banned recommendation language detected: {', '.join(sorted(set(banned)))}")
    leaked = find_secret_leaks(combined, fake_secret_values=fake_secret_values)
    if leaked:
        errors.append("secret-like value detected in digest output")
    fixture_tickers = contains_fixture_ticker_text("\n".join([html or "", text or ""]))
    if fixture_tickers:
        warnings.append(f"fixture tickers present in production digest output: {', '.join(fixture_tickers)}")
    return DigestSafetyResult(passed=not errors, status="passed" if not errors else "failed", warnings=warnings, errors=errors)


def find_banned_language(text: str) -> list[str]:
    scrubbed = text.replace(DIGEST_DISCLAIMER, "").replace(SCANNER_DISCLAIMER, "")
    scrubbed = re.sub(r"\b(STRONG_BUY|BUY|SELL_REVIEW|SELL|HOLD|WATCH|AVOID|NEEDS_REVIEW|DATA_BLOCKED)\b", "", scrubbed)
    scrubbed = re.sub(
        r"\b(Strong buy|Sell review|Hold|Watch|Avoid|Needs review|Data blocked)\b|\bBuy\b(?!\s+now)|\bSell\b(?!\s+now)",
        "",
        scrubbed,
        flags=re.IGNORECASE,
    )
    scrubbed = re.sub(r"https?://\S+", "", scrubbed)
    found: list[str] = []
    for pattern in BANNED_PATTERNS:
        if re.search(pattern, scrubbed, flags=re.IGNORECASE):
            found.append(pattern.replace(r"\b", "").replace("\\", ""))
    return found


DASHBOARD_RESEARCH_BANNED_PATTERNS = BANNED_PATTERNS + [
    r"\bsandbox eligible\b",
    r"\bpullback buy zone\b",
    r"\bbuy zone\b",
]


def scan_dashboard_ui_copy(text: str) -> list[str]:
    """Scan dashboard research/UI copy with the digest banned-phrase rules."""
    found = find_banned_language(text)
    lowered = text or ""
    for pattern in DASHBOARD_RESEARCH_BANNED_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            token = pattern.replace(r"\b", "").replace("\\", "")
            if token not in found:
                found.append(token)
    return found


def find_secret_leaks(text: str, *, fake_secret_values: list[str] | None = None) -> list[str]:
    leaks: list[str] = []
    values = list(fake_secret_values or [])
    for key in SECRET_ENV_KEYS:
        value = os.environ.get(key)
        if value:
            values.append(value)
    for value in values:
        if value and len(value) >= 6 and value in text:
            leaks.append("secret")
    return leaks
