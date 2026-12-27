#!/usr/bin/env python3
"""Repo-wide secret-pattern scan used by CI and pytest."""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "output", "cache", ".pytest_cache"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".woff", ".woff2", ".pyc"}
ALLOWLIST_FILES = {".env.example"}
PLACEHOLDER_VALUES = (
    "use_app_password_or_secret_manager",
    "your_16_character_google_app_password",
    "your_finnhub_key_here",
    "your_marketaux_key_here",
)

PATTERNS = [
    re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sk_live_[0-9A-Za-z]{16,}"),
    re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}"),
    re.compile(r"(?i)(?<![\w])(smtp_password|consumer_secret|api_secret)(?!_env|_value)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
]


def iter_files() -> list[Path]:
    files: list[Path] = []
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        files.append(path)
    return files


def scan() -> list[str]:
    findings: list[str] = []
    for path in iter_files():
        if path.name in ALLOWLIST_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for pattern in PATTERNS:
            match = pattern.search(text)
            if not match:
                continue
            snippet = match.group(0)
            if any(placeholder in snippet for placeholder in PLACEHOLDER_VALUES):
                continue
            findings.append(f"{path.relative_to(REPO_ROOT)} matched {pattern.pattern}")
    return findings


def main() -> int:
    findings = scan()
    if findings:
        print("Secret-like values found:")
        for item in findings:
            print(f"- {item}")
        return 1
    print(f"Secret scan passed for {len(iter_files())} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
