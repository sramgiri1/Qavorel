"""Markdown and JSON reporting for Qavorel nightly runs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text

DISCLAIMER = (
    "This scanner output is for research purposes only and is not investment advice. "
    "It does not recommend buying, selling, or holding any security. "
    "Scores are based on available data and may be incomplete or incorrect."
)

BANNED_TERMS = [
    r"\bbuy\b",
    r"\bsell\b",
    r"\bguaranteed\b",
    r"will\s+skyrocket",
    r"sure\s+thing",
    r"\bmoonshot\b",
    r"financial\s+advice",
    r"next\s+nvidia",
    r"next\s+sandisk",
    r"will\s+outperform",
]


def write_compat_scanner_reports(result: dict[str, Any], output_dir: Path, *, mode: str) -> dict[str, Path]:
    """Write the legacy scanner files expected by run_premarket after S&P nightly modes."""

    output_dir.mkdir(parents=True, exist_ok=True)
    generated_at = datetime_now()
    summary = result.get("summary") if isinstance(result.get("summary"), dict) else {}
    picks = list(summary.get("picks_tickers") or summary.get("deep_dive_tickers") or [])
    payload = {
        **brand_metadata(),
        "generated_at": generated_at,
        "mode": mode,
        "tickers_loaded": int(summary.get("candidates_considered") or summary.get("top_picks_requested") or 0),
        "tickers_scanned": int(summary.get("top_picks_complete_count") or summary.get("candidates_selected") or len(picks)),
        "passed_filters": int(summary.get("top_picks_complete_count") or summary.get("candidates_selected") or len(picks)),
        "failed_filters": int(summary.get("top_picks_pending_count") or 0),
        "top_25": [{"ticker": ticker} for ticker in picks],
        "failures": list(summary.get("errors") or []),
        "filtered_out": [],
        "summary": summary,
        "output_paths": result.get("output_paths") if isinstance(result.get("output_paths"), dict) else {},
        "disclaimer": DISCLAIMER,
    }
    paths = {
        "latest_report_json": output_dir / "latest_report.json",
        "top_25_json": output_dir / "top_25.json",
        "run_log_json": output_dir / "run_log.json",
        "latest_report_markdown": output_dir / "latest_report.md",
    }
    _write_json(paths["latest_report_json"], payload)
    _write_json(paths["top_25_json"], payload["top_25"])
    _write_json(
        paths["run_log_json"],
        {
            "generated_at": generated_at,
            "mode": mode,
            "tickers_loaded": payload["tickers_loaded"],
            "tickers_scanned": payload["tickers_scanned"],
            "passed_filters": payload["passed_filters"],
            "failed_filters": payload["failed_filters"],
            "failures": payload["failures"],
            "filtered_out": [],
        },
    )
    markdown = "\n".join(
        [
            f"# {PRODUCT_BRAND} Nightly Scanner Report",
            "",
            DISCLAIMER,
            "",
            f"- Mode: {mode}",
            f"- Run timestamp: {generated_at}",
            f"- Complete picks: {', '.join(picks) or 'none'}",
            "",
        ]
    )
    paths["latest_report_markdown"].write_text(markdown, encoding="utf-8")
    return paths


def datetime_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_reports(result: Any, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = result.to_dict()
    payload.update({key: value for key, value in brand_metadata().items() if key not in payload})
    paths = {
        "latest_report_json": output_dir / "latest_report.json",
        "top_25_json": output_dir / "top_25.json",
        "run_log_json": output_dir / "run_log.json",
        "latest_report_markdown": output_dir / "latest_report.md",
    }
    if payload.get("brain_v2_summary"):
        paths["brain_v2_top_25"] = output_dir / "brain_v2_top_25.json"
        paths["brain_v2_summary"] = output_dir / "brain_v2_summary.json"
    _write_json(paths["latest_report_json"], payload)
    _write_json(paths["top_25_json"], payload["top_25"])
    if payload.get("brain_v2_summary"):
        _write_json(paths["brain_v2_top_25"], payload["top_25"])
        _write_json(paths["brain_v2_summary"], payload["brain_v2_summary"])
    _write_json(paths["run_log_json"], {
        "generated_at": payload["generated_at"],
        "tickers_loaded": payload["tickers_loaded"],
        "tickers_scanned": payload["tickers_scanned"],
        "passed_filters": payload["passed_filters"],
        "failed_filters": payload["failed_filters"],
        "brain_v2_summary": payload.get("brain_v2_summary", {}),
        "failures": payload["failures"],
        "filtered_out": [{"ticker": item["ticker"], "filter_failures": item["filter_failures"]} for item in payload["filtered_out"]],
    })
    markdown = render_markdown_report(payload)
    if contains_banned_language(markdown):
        raise ValueError("report contains banned recommendation language outside the required disclaimer")
    paths["latest_report_markdown"].write_text(markdown, encoding="utf-8")
    return paths


def render_markdown_report(payload: dict[str, Any]) -> str:
    brain_enabled = bool(payload.get("brain_v2_summary"))
    lines = [
        f"# {PRODUCT_BRAND} Nightly Scanner Report",
        "",
        "## Executive Summary",
        "",
        f"- Run timestamp: {payload['generated_at']}",
        f"- Universe size: {payload['tickers_loaded']}",
        f"- Number scanned: {payload['tickers_scanned']}",
        f"- Passed filters: {payload['passed_filters']}",
        f"- Failed filters: {payload['failed_filters']}",
        *_brain_summary_lines(payload.get("brain_v2_summary", {})),
        "",
        "## Provider / Data Quality",
        "",
        *_provider_summary_lines(payload.get("provider_summary", {})),
        "",
        "## Top 25 Brain v2 Candidates" if brain_enabled else "## Top 25 Research Candidates",
        "",
        "| Rank | Ticker | Company | Brain v2 Score | Base Score | Confidence | Sector Rank | Score Change | 3M Return | Rel Volume | Tailwind | Flags | Main Risk |" if brain_enabled else "| Rank | Ticker | Company | Score | Confidence | Latest Price | Market Cap | 3M Return | 6M Return | Rel Volume | Distance from 52W High | Tailwind | Main Risk |",
        "| ---: | --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- | --- | --- |" if brain_enabled else "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for rank, candidate in enumerate(payload["top_25"], start=1):
        signals = candidate["signals"]
        main_risk = candidate["risk_flags"][0] if candidate["risk_flags"] else "none_flagged"
        if brain_enabled:
            brain = candidate.get("brain_v2", {})
            sector_rank = brain.get("sector_rank")
            sector_peer_count = brain.get("sector_peer_count")
            lines.append(
                f"| {rank} | {candidate['ticker']} | {candidate['company_name']} | {_number(brain.get('brain_v2_score'))} | {candidate['score']:.2f} | {candidate['confidence']:.2f} | "
                f"{sector_rank or 'n/a'}/{sector_peer_count or 'n/a'} | {_signed(brain.get('score_change'))} | {_pct(signals.get('price_return_3m'))} | "
                f"{_number(signals.get('relative_volume_30d'))} | {candidate['tailwind']['category']} | {_brain_flags(candidate)} | {main_risk} |"
            )
        else:
            lines.append(
                f"| {rank} | {candidate['ticker']} | {candidate['company_name']} | {candidate['score']:.2f} | {candidate['confidence']:.2f} | "
                f"{_money(signals.get('latest_price'))} | {_market_cap(signals.get('market_cap'))} | {_pct(signals.get('price_return_3m'))} | "
                f"{_pct(signals.get('price_return_6m'))} | {_number(signals.get('relative_volume_30d'))} | {_pct(signals.get('distance_from_52_week_high'))} | "
                f"{candidate['tailwind']['category']} | {main_risk} |"
            )
    if brain_enabled:
        lines.extend(_brain_sections(payload["top_25"]))
    lines.extend(["", "## Candidate Notes", ""])
    for rank, candidate in enumerate(payload["top_25"], start=1):
        lines.extend([
            f"### {rank}. {candidate['ticker']} - {candidate['company_name']}",
            "",
            f"- Why it ranked: {' '.join(candidate['reasons'])}",
            f"- Brain v2 why now: {candidate.get('brain_v2', {}).get('explanation', {}).get('why_now', 'n/a')}",
            f"- Positive signals: {_positive_signals(candidate)}",
            f"- Risk flags: {', '.join(candidate['risk_flags']) if candidate['risk_flags'] else 'none_flagged'}",
            f"- Missing data: {', '.join(candidate['missing_data']) if candidate['missing_data'] else 'none_flagged'}",
            f"- Primary data provider: {candidate['signals'].get('primary_provider') or 'unknown'}",
            f"- Data quality: {candidate['signals'].get('provider_quality_band') or 'unknown'} ({candidate['signals'].get('provider_quality_score')})",
            f"- Tailwind match: {candidate['tailwind']['category']} ({candidate['tailwind']['strength']})",
            f"- Score breakdown: {json.dumps(_markdown_score_breakdown(candidate['score_breakdown']), sort_keys=True)}",
            "",
        ])
    lines.extend([
        "## Disclaimer",
        "",
        DISCLAIMER,
        "",
    ])
    return brand_text("\n".join(lines))


def contains_banned_language(text: str) -> bool:
    cleaned = text.replace(DISCLAIMER, "").lower()
    return any(re.search(pattern, cleaned, flags=re.IGNORECASE) for pattern in BANNED_TERMS)


def _provider_summary_lines(summary: dict[str, Any]) -> list[str]:
    if not summary:
        return ["- Provider summary unavailable for this run."]
    field_counts = summary.get("field_source_counts", {})
    fallback_counts = summary.get("fallback_counts", {})
    return [
        f"- Provider mode: {summary.get('provider_mode')}",
        f"- Providers available: {', '.join(summary.get('providers_available', [])) or 'none'}",
        f"- Primary provider: {summary.get('primary_provider')}",
        f"- Fallback providers: {', '.join(summary.get('fallback_providers', [])) or 'none'}",
        f"- FMP field count: {field_counts.get('fmp', 0)}",
        f"- Finnhub field count: {field_counts.get('finnhub', 0)}",
        f"- yfinance field count: {field_counts.get('yfinance', 0)}",
        f"- Fallback counts: {json.dumps(fallback_counts, sort_keys=True)}",
        f"- Provider failures: {summary.get('provider_failure_count', len(summary.get('errors', [])) + summary.get('tickers_failed', 0))}",
        f"- Provider conflicts: {summary.get('provider_conflict_count', 0)}",
        f"- Low-quality data tickers: {summary.get('low_quality_count', 0)}",
        f"- Cache hits/misses: {summary.get('cache_hit_count', 0)}/{summary.get('cache_miss_count', 0)}",
    ]


def _brain_summary_lines(summary: dict[str, Any]) -> list[str]:
    if not summary:
        return []
    return [
        f"- Brain v2 candidates scored: {summary.get('candidates_scored', 0)}",
        f"- Brain v2 Top 25 generated: {summary.get('top_25_count', 0)}",
        f"- New entrants: {summary.get('new_entrant_count', 0)}",
        f"- Score gainers: {summary.get('score_gainer_count', 0)}",
        f"- Breakout candidates: {summary.get('breakout_candidate_count', 0)}",
        f"- Upcoming earnings candidates: {summary.get('upcoming_earnings_count', 0)}",
        f"- Low-confidence candidates: {summary.get('low_confidence_count', 0)}",
    ]


def _brain_sections(candidates: list[dict[str, Any]]) -> list[str]:
    sections: list[str] = []
    groups = [
        ("New Entrants", lambda item: item.get("brain_v2", {}).get("new_entrant")),
        ("Biggest Score Gainers", lambda item: isinstance(item.get("brain_v2", {}).get("score_change"), (int, float)) and item["brain_v2"]["score_change"] >= 4),
        ("Breakout Candidates", lambda item: item.get("brain_v2", {}).get("flags", {}).get("breakout", {}).get("fresh_breakout_candidate")),
        ("Volume Surge Candidates", lambda item: item.get("brain_v2", {}).get("flags", {}).get("volume", {}).get("relative_volume_high")),
        ("Upcoming Earnings Watch", lambda item: item.get("brain_v2", {}).get("flags", {}).get("earnings", {}).get("upcoming_earnings_within_14d")),
        ("High-Risk / Low-Confidence Watch", lambda item: item.get("brain_v2", {}).get("risk_penalty_component", 0) <= -10 or item.get("confidence", 1) < 0.65),
    ]
    for title, predicate in groups:
        selected = [item for item in candidates if predicate(item)]
        sections.extend(["", f"## {title}", ""])
        if not selected:
            sections.append("- None flagged in this run.")
            continue
        for item in selected[:10]:
            brain = item.get("brain_v2", {})
            sections.append(f"- {item['ticker']}: Brain v2 {_number(brain.get('brain_v2_score'))}, base {item.get('score')}, flags {_brain_flags(item)}")
    return sections


def _brain_flags(candidate: dict[str, Any]) -> str:
    brain = candidate.get("brain_v2", {})
    flags = brain.get("flags", {})
    output = []
    if brain.get("new_entrant"):
        output.append("new_entrant")
    if brain.get("score_gainer"):
        output.append("score_gainer")
    if flags.get("breakout", {}).get("fresh_breakout_candidate"):
        output.append("breakout_candidate")
    if flags.get("breakout", {}).get("strong_breakout_candidate"):
        output.append("strong_breakout")
    if flags.get("volume", {}).get("relative_volume_high"):
        output.append("volume_surge")
    if flags.get("earnings", {}).get("upcoming_earnings_within_14d"):
        output.append("upcoming_earnings")
    if flags.get("catalyst", {}).get("recent_news_available"):
        output.append("recent_catalyst")
    return ", ".join(output) if output else "none_flagged"


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _money(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"${value:,.2f}"


def _market_cap(value: Any) -> str:
    if not isinstance(value, (int, float)):
        return "n/a"
    if abs(value) >= 1_000_000_000:
        return f"${value / 1_000_000_000:.1f}B"
    return f"${value / 1_000_000:.0f}M"


def _pct(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value * 100:.1f}%"


def _number(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value:.2f}"


def _signed(value: Any) -> str:
    return "n/a" if not isinstance(value, (int, float)) else f"{value:+.2f}"


def _positive_signals(candidate: dict[str, Any]) -> str:
    positives = []
    signals = candidate["signals"]
    if signals.get("price_above_50dma"):
        positives.append("above_50dma")
    if signals.get("price_above_200dma"):
        positives.append("above_200dma")
    if isinstance(signals.get("price_return_3m"), (int, float)) and signals["price_return_3m"] > 0:
        positives.append("positive_3m_return")
    if candidate["tailwind"]["category"] != "none_or_unknown":
        positives.append(f"tailwind_{candidate['tailwind']['category']}")
    return ", ".join(positives) if positives else "limited_positive_signals"


def _markdown_score_breakdown(score_breakdown: dict[str, Any]) -> dict[str, Any]:
    hidden = {"provider_sources", "provider_warnings", "provider_conflicts"}
    return {key: value for key, value in score_breakdown.items() if key not in hidden}
