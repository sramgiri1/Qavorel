"""Markdown report rendering for M9 universe management."""

from __future__ import annotations

import re
from typing import Any


UNIVERSE_DISCLAIMER = "This universe report is for scanner configuration and research workflow management only. It is not investment advice and does not recommend buying, selling, or holding any security."

BANNED_PATTERNS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"\btrade\b",
    r"\bguaranteed\b",
    r"will\s+outperform",
    r"\bskyrocket\b",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"risk-free",
]


def render_universe_report(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    exclusions = payload.get("excluded", [])
    suggestions = payload.get("cleanup_suggestions", [])
    lines = [
        "# AlphaHunter Universe Report",
        "",
        "## Universe Build Summary",
        "",
        f"- Generated at: {summary.get('generated_at')}",
        f"- Source symbols: {summary.get('source_symbol_count')}",
        f"- Unique symbols: {summary.get('unique_symbol_count')}",
        f"- Enriched symbols: {summary.get('enriched_symbol_count')}",
        f"- Eligible symbols: {summary.get('eligible_count')}",
        f"- Excluded symbols: {summary.get('excluded_count')}",
        "",
        "## Input Sources",
        "",
        "- Base seed CSV",
        "- Expanded seed CSV",
        "- Manual include CSV",
        "- Manual exclude CSV",
        "- Persistent exclusions CSV",
        "",
        "## Final Eligible Universe Count",
        "",
        f"- {summary.get('eligible_count')} symbols eligible for scanning.",
        "",
        "## Exclusion Summary",
        "",
        *_dict_lines(summary.get("exclusion_counts_by_reason", {})),
        "",
        "## Manual Includes",
        "",
        f"- Count: {summary.get('manual_include_count', 0)}",
        "",
        "## Manual Excludes",
        "",
        f"- Count: {summary.get('manual_exclude_count', 0)}",
        "",
        "## Persistent Exclusions",
        "",
        f"- Count: {summary.get('persistent_exclusion_count', 0)}",
        "",
        "## Provider/Data Quality Summary",
        "",
        *_dict_lines(summary.get("provider_quality_distribution", {})),
        "",
        "## Sector Coverage",
        "",
        *_dict_lines(summary.get("sector_counts", {})),
        "",
        "## Market Cap Distribution",
        "",
        *_dict_lines(summary.get("market_cap_distribution", {})),
        "",
        "## Liquidity Distribution",
        "",
        *_dict_lines(summary.get("liquidity_distribution", {})),
        "",
        "## Top Exclusion Reasons",
        "",
        *_top_exclusion_lines(exclusions),
        "",
        "## Cleanup Suggestions",
        "",
        *_suggestion_lines(suggestions),
        "",
        "## Next Manual Actions",
        "",
        "- Review manual include and manual exclude files.",
        "- Inspect persistent exclusions before applying any long-term changes.",
        "- Rebuild the universe after editing source CSV files.",
        "",
        "## Disclaimer",
        "",
        UNIVERSE_DISCLAIMER,
        "",
    ]
    return "\n".join(lines)


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(UNIVERSE_DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_PATTERNS)


def _dict_lines(values: dict[str, Any]) -> list[str]:
    if not values:
        return ["- none"]
    return [f"- {key}: {value}" for key, value in sorted(values.items(), key=lambda item: str(item[0]))]


def _top_exclusion_lines(exclusions: list[dict[str, Any]]) -> list[str]:
    if not exclusions:
        return ["- none"]
    counts: dict[str, int] = {}
    for exclusion in exclusions:
        code = exclusion.get("reason_code", "unknown")
        counts[code] = counts.get(code, 0) + 1
    return _dict_lines(dict(sorted(counts.items(), key=lambda item: item[1], reverse=True)[:10]))


def _suggestion_lines(suggestions: list[dict[str, Any]]) -> list[str]:
    if not suggestions:
        return ["- none"]
    return [f"- {item.get('ticker')}: {item.get('reason_code')} - {item.get('reason')}" for item in suggestions[:20]]

