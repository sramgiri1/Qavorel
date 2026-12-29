"""S&P 500 Top 5 research setup selector.

This module is intentionally local-output only. It reads previously generated
Qavorel outputs and never reaches out to providers.
"""

from __future__ import annotations

import json
from html import escape
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
from typing import Any
from zoneinfo import ZoneInfo

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri
from projects.alphahunter.automation.digest.research_card_renderer import (
    render_research_card_static_html,
    research_card_from_sp500_setup,
)
from projects.alphahunter.branding.brand_migration import env_bool as brand_env_bool

from ..config import resolve_path


DEFAULT_OUTPUT_DIR = "projects/alphahunter/output/nightly/core_watchlist"
DEFAULT_INPUTS = {
    "core_watchlist_json": "projects/alphahunter/output/nightly/core_watchlist/latest_core_watchlist.json",
    "research_plans_json": "projects/alphahunter/output/nightly/research_plans/latest_research_plans.json",
    "directional_signals_json": "projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.json",
    "technical_signals_json": "projects/alphahunter/output/nightly/technical_indicators/latest_technical_signals.json",
    "freshness_json": "projects/alphahunter/output/nightly/freshness/latest_freshness.json",
}

_REPAIR_REQUIRED_FIELDS = [
    "current_price",
    "price_date",
    "price_freshness",
    "ideal_entry_low",
    "ideal_entry_high",
    "ideal_entry_mid",
    "target_1",
    "target_2",
    "invalidation_level",
    "reward_risk_target_2",
    "atr_check_label",
    "volume_confirmation_label",
    "relative_strength_label",
    "plan_actionability_label",
]


def select_sp500_top5(
    *,
    top_n: int = 5,
    preselect_pool_size: int = 25,
    inputs: dict[str, str] | None = None,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    legacy_markdown_reports: bool = False,
) -> dict[str, Any]:
    paths = {**DEFAULT_INPUTS, **(inputs or {})}
    generated_at = _utc_now()
    warnings: list[str] = []
    errors: list[str] = []
    core_payload = _load_json(paths["core_watchlist_json"], warnings, errors)
    plan_payload = _load_json(paths["research_plans_json"], warnings, errors)
    signal_payload = _load_json(paths["directional_signals_json"], warnings, errors)
    technical_payload = _load_json(paths["technical_signals_json"], warnings, errors)
    freshness_payload = _load_json(paths["freshness_json"], warnings, errors)

    core_rows = _core_rows(core_payload)
    from projects.alphahunter.nightly.ranking import score_rank_key

    core_rows.sort(key=lambda row: score_rank_key(row.get("core_watchlist_score"), row.get("ticker")))
    core_rows = core_rows[: max(top_n, int(preselect_pool_size or 25))]
    if not core_rows:
        errors.append("S&P 500/Core Watchlist cache missing or empty. Run --refresh-sp500-constituents --max-fmp-calls 1 if the cache is missing, then --core-watchlist-only.")
    plans_by_ticker = _by_ticker(plan_payload.get("cards", []) if isinstance(plan_payload, dict) else [])
    signals_by_ticker = _by_ticker(signal_payload.get("signals", []) if isinstance(signal_payload, dict) else [])
    technical_by_ticker = _by_ticker(technical_payload.get("composites", []) if isinstance(technical_payload, dict) else [])
    freshness_by_ticker = _freshness_by_ticker(freshness_payload)

    candidates = []
    pending_candidates = []
    gate_diagnostics: list[dict[str, Any]] = []
    repair_attempted = 0
    repair_success = 0
    repair_failed = 0
    volume_fallback_used = 0
    relative_strength_benchmark_available = _benchmark_data_available(core_rows)
    for core in core_rows:
        ticker = str(core.get("ticker") or "").upper()
        if not ticker:
            continue
        plan = plans_by_ticker.get(ticker, {})
        signal = signals_by_ticker.get(ticker, {})
        technical = technical_by_ticker.get(ticker, {})
        freshness = freshness_by_ticker.get(ticker, {})
        fallback_context: dict[str, Any] = {}
        if _plan_needs_repair(plan):
            repair_attempted += 1
            repaired = _repair_plan_from_local_ohlcv(core, signal, technical, freshness, relative_strength_benchmark_available, core_rows)
            if repaired:
                repair_success += 1
                fallback_context = repaired.pop("_fallback_context", {})
                if plan:
                    merged = {**repaired, **{key: value for key, value in plan.items() if value not in (None, "", [], {})}}
                    for required in _REPAIR_REQUIRED_FIELDS:
                        if _missing_value(merged.get(required)) and not _missing_value(repaired.get(required)):
                            merged[required] = repaired[required]
                    plan = _apply_quality_fallbacks(merged, core, fallback_context, relative_strength_benchmark_available, core_rows)
                else:
                    plan = _apply_quality_fallbacks(repaired, core, fallback_context, relative_strength_benchmark_available, core_rows)
            else:
                repair_failed += 1
        else:
            plan = _apply_quality_fallbacks(plan, core, fallback_context, relative_strength_benchmark_available, core_rows)
        if plan.get("_volume_confirmation_fallback_used"):
            volume_fallback_used += 1
        candidate = _score_candidate(core, plan, signal, technical, freshness, paths)
        candidate = _enrich_pick_management(candidate, plan, core, signal, technical, freshness, generated_at)
        if candidate.get("eligible") and candidate.get("complete_research_setup"):
            candidates.append(candidate)
        elif candidate.get("eligible"):
            pending_candidates.append(candidate)
            gate_diagnostics.append(_gate_diagnostic(candidate, core, signal, plan, freshness))
        elif candidate.get("exclusion_reason"):
            warnings.append(f"{ticker}: excluded from Top 5 - {candidate['exclusion_reason']}")
            gate_diagnostics.append(_gate_diagnostic(candidate, core, signal, plan, freshness))

    from projects.alphahunter.nightly.ranking import score_rank_key

    candidates.sort(key=lambda item: score_rank_key(item.get("top5_score"), item.get("ticker")))
    pending_candidates.sort(key=lambda item: score_rank_key(item.get("top5_score"), item.get("ticker")))
    ranked_candidates = []
    for index, item in enumerate(candidates, start=1):
        ranked = dict(item)
        ranked["rank"] = index
        ranked["rank_before_sector_balance"] = index
        ranked.pop("eligible", None)
        ranked.pop("exclusion_reason", None)
        ranked_candidates.append(ranked)
    selected, diversification_notes = _select_with_sector_balance(candidates, top_n)
    previous_tickers = _previous_top5_tickers(output_dir)
    if previous_tickers:
        from projects.alphahunter.nightly.ranking import apply_top_n_retention

        selected = apply_top_n_retention(candidates, previous_tickers, score_key="top5_score", top_n=top_n, selected=selected)
    warnings.extend(diversification_notes)
    if len(selected) < top_n:
        warnings.append(f"Only {len(selected)} complete S&P 500 setup(s) were available from saved outputs; requested {top_n}.")
    for index, item in enumerate(selected, start=1):
        item["rank"] = index
        item.pop("eligible", None)
        item.pop("exclusion_reason", None)
    for index, item in enumerate(pending_candidates[:5], start=1):
        item["pending_rank"] = index
        item.pop("eligible", None)
        item.pop("exclusion_reason", None)
    payload = {
        **brand_metadata(),
        "generated_at": generated_at,
        "mode": "sp500_top5",
        "top_n_requested": top_n,
        "candidates_considered": len(candidates) + len(pending_candidates),
        "candidates_selected": len(selected),
        "complete_setup_count": len(selected),
        "pending_candidate_count": len(pending_candidates),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "top5": selected,
        "ranked_candidates": ranked_candidates[:50],
        "pending_candidates": pending_candidates[:5],
        "summary": _summary(generated_at, top_n, candidates + pending_candidates, selected, warnings, errors),
        "gate_diagnostics": gate_diagnostics,
        "warnings": warnings,
        "errors": errors,
    }
    payload["summary"]["pending_candidate_count"] = len(pending_candidates)
    payload["summary"]["pending_tickers"] = [item.get("ticker") for item in pending_candidates[:5]]
    payload["summary"]["pick_candidate_pool_size"] = len(core_rows)
    payload["summary"]["pick_gate_rejected_count"] = len(gate_diagnostics)
    payload["summary"]["pick_gate_top_reasons"] = _top_gate_reasons(gate_diagnostics)
    payload["summary"]["research_plan_repair_attempted"] = repair_attempted > 0
    payload["summary"]["research_plan_repair_attempt_count"] = repair_attempted
    payload["summary"]["research_plan_repair_success_count"] = repair_success
    payload["summary"]["research_plan_repair_failed_count"] = repair_failed
    payload["summary"]["relative_strength_benchmark_available"] = relative_strength_benchmark_available
    payload["summary"]["volume_confirmation_fallback_used"] = volume_fallback_used > 0
    payload["summary"]["volume_confirmation_fallback_count"] = volume_fallback_used
    payload["summary"]["zero_picks_reason"] = _zero_picks_reason(selected, gate_diagnostics)
    output_paths = write_sp500_top5_outputs(payload, output_dir=output_dir, legacy_markdown_reports=legacy_markdown_reports)
    payload["output_paths"] = output_paths
    return payload


def write_sp500_top5_outputs(
    payload: dict[str, Any],
    *,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    legacy_markdown_reports: bool | None = None,
) -> dict[str, str]:
    out = resolve_path(str(output_dir))
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "latest_sp500_top5.json"
    html_path = out / "latest_sp500_top5.html"
    summary_path = out / "latest_sp500_top5_summary.json"
    picks_json_path = out / "latest_sp500_top_picks.json"
    picks_html_path = out / "latest_sp500_top_picks.html"
    picks_summary_path = out / "latest_sp500_top_picks_summary.json"
    quality_json_path = out / "sp500_top5_quality.json"
    quality_html_path = out / "sp500_top5_quality.html"
    gate_json_path = out / "sp500_pick_gate_diagnostics.json"
    gate_html_path = out / "sp500_pick_gate_diagnostics.html"
    paths = {
        "sp500_top5_json": str(json_path),
        "sp500_top5_html": str(html_path),
        "sp500_top5_summary_json": str(summary_path),
        "sp500_top_picks_json": str(picks_json_path),
        "sp500_top_picks_html": str(picks_html_path),
        "sp500_top_picks_summary_json": str(picks_summary_path),
        "sp500_top5_quality_json": str(quality_json_path),
        "sp500_top5_quality_html": str(quality_html_path),
        "sp500_pick_gate_diagnostics_json": str(gate_json_path),
        "sp500_pick_gate_diagnostics_html": str(gate_html_path),
    }
    legacy_enabled = bool(legacy_markdown_reports) or brand_env_bool("ALPHAHUNTER_LEGACY_MARKDOWN_REPORTS", False)
    if legacy_enabled:
        md_path = out / "latest_sp500_top5.md"
        md_path.write_text(render_sp500_top5_markdown(payload), encoding="utf-8")
        paths["sp500_top5_md"] = str(md_path)
    payload["output_paths"] = paths
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(render_sp500_top5_html(payload), encoding="utf-8")
    summary_path.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    picks_json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    picks_html_path.write_text(render_sp500_top5_html(payload).replace("S&P 500 Top 5", "S&P 500 Top Setups"), encoding="utf-8")
    picks_summary_path.write_text(json.dumps(payload.get("summary", {}), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    quality = build_sp500_top5_quality(payload)
    quality_json_path.write_text(json.dumps(quality, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    quality_html_path.write_text(render_sp500_top5_quality_html(quality), encoding="utf-8")
    diagnostics = build_pick_gate_diagnostics(payload)
    gate_json_path.write_text(json.dumps(diagnostics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    gate_html_path.write_text(render_pick_gate_diagnostics_html(diagnostics), encoding="utf-8")
    return paths


def render_sp500_top5_markdown(payload: dict[str, Any]) -> str:
    top5 = payload.get("top5", []) if isinstance(payload.get("top5"), list) else []
    lines = [
        "# Qavorel S&P 500 Top Setups",
        "",
        f"- Generated at: {payload.get('generated_at')}",
        f"- Mode: {payload.get('mode')}",
        f"- Candidates considered: {payload.get('candidates_considered', 0)}",
        f"- Candidates selected: {payload.get('candidates_selected', 0)}",
        "- Provider calls made: 0",
        "- FMP calls made: 0",
        "",
        "## Quick Reference - Top 5",
        "",
    ]
    if top5:
        lines.append("| Rank | Ticker | Sector | Signal | Setup | Plan Status | Current | Entry Zone | Target 2 | R/R | Top 5 Score |")
        lines.append("| ---: | --- | --- | --- | --- | --- | ---: | --- | ---: | --- | ---: |")
        for item in top5:
            lines.append(
                f"| {item.get('rank')} | {item.get('ticker')} | {item.get('sector') or 'Unknown'} | {item.get('signal_display') or _signal_display(item.get('signal'))} | "
                f"{item.get('setup_type') or 'Core Liquidity Watch'} | {item.get('plan_status') or 'Research Plan Pending'} | "
                f"{_money(item.get('current_price'))} | {item.get('entry_zone') or 'n/a'} | {_money(item.get('target_2'))} | "
                f"{item.get('reward_risk') or 'n/a'} | {_fmt(item.get('top5_score'))} |"
            )
    else:
        lines.append("- No eligible Top 5 candidates were available.")
    for item in top5:
        lines.extend(
            [
                "",
                f"## S&P 500 Setup {int(item.get('rank') or 0):02d} - {item.get('setup_type') or 'Research Setup'}",
                "",
                f"**{item.get('ticker')} - {item.get('company_name') or ''}**",
                "",
                f"- Sector: {item.get('sector') or 'Unknown'}",
                f"- Signal: {item.get('signal_display') or _signal_display(item.get('signal'))}",
                f"- Plan Status: {item.get('plan_status') or 'Research Plan Pending'}",
                f"- Current Price: {_money(item.get('current_price'))}",
                "",
                "### Plan",
                f"- Entry Zone: {item.get('entry_zone') or 'n/a'}",
                f"- Target 1: {_money(item.get('target_1'))}",
                f"- Target 2: {_money(item.get('target_2'))}",
                f"- Invalidation: {_money(item.get('invalidation'))}",
                f"- Reward/Risk: {item.get('reward_risk') or 'n/a'}",
                "",
                "### Setup Quality",
                f"- ATR Check: {item.get('atr_check') or 'Unknown'}",
                f"- Volume: {item.get('volume_confirmation') or 'Unknown'}",
                f"- Relative Strength: {item.get('relative_strength') or 'Unknown'}",
                "",
                "### Why Selected",
            ]
        )
        lines.extend(f"- {bullet}" for bullet in item.get("selection_reason", []))
        lines.extend(["", "### Caution"])
        lines.extend(f"- {bullet}" for bullet in item.get("main_caveat", []))
    lines.extend(
        [
            "",
            "## Methodology",
            "",
            "- Top 5 ranking blends Core 50 score, Brain v2 score, directional signal, technical setup, research-plan quality, volume, relative strength, data reliability, and risk penalties.",
            "- Sector diversification prefers no more than two names per sector unless too few eligible candidates are available.",
            "- Missing research-plan levels are not invented; they are marked as unavailable.",
            "- This report is generated from saved Qavorel data and makes no provider calls.",
        ]
    )
    return brand_text("\n".join(lines) + "\n")


def render_sp500_top5_html(payload: dict[str, Any]) -> str:
    top5 = payload.get("top5", []) if isinstance(payload.get("top5"), list) else []
    pending = payload.get("pending_candidates", []) if isinstance(payload.get("pending_candidates"), list) else []
    summary = payload.get("summary", {})
    title = _brief_title(int(summary.get("top_n_requested") or payload.get("top_n_requested") or 5), len(top5))
    rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('rank') or ''))}</td>"
        f"<td><strong>{escape(str(item.get('ticker') or ''))}</strong></td>"
        f"<td>{escape(str(item.get('sector') or 'Unknown'))}</td>"
        f"<td>{escape(item.get('signal_display') or _signal_display(item.get('signal')))}</td>"
        f"<td>{escape(str(item.get('setup_type') or 'Research Setup'))}</td>"
        f"<td>{escape(str(item.get('plan_status') or 'Plan Unavailable'))}</td>"
        f"<td>{escape(_money(item.get('current_price')))}</td>"
        f"<td>{escape(str(item.get('entry_zone') or ''))}</td>"
        f"<td>{escape(_money(item.get('target_1')))}</td>"
        f"<td>{escape(_money(item.get('target_2')))}</td>"
        f"<td>{escape(_money(item.get('invalidation')))}</td>"
        f"<td>{escape(str(item.get('reward_risk') or ''))}</td>"
        f"<td>{escape(str(item.get('time_horizon') or ''))}</td>"
        f"<td>{escape(str(item.get('setup_quality_band') or ''))} {escape(str(item.get('setup_quality_score') or ''))}</td>"
        f"<td>{escape(str(item.get('atr_check') or ''))}</td>"
        f"<td>{escape(str(item.get('volume_confirmation') or ''))}</td>"
        f"<td>{escape(str(item.get('relative_strength') or ''))}</td>"
        "</tr>"
        for item in top5
    )
    cards = "".join(_sp500_html_card(item) for item in top5)
    pending_html = _pending_html(pending)
    if not rows:
        rows = '<tr><td colspan="17">No complete research setups were available from saved outputs today.</td></tr>'
    return brand_text(f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{PRODUCT_BRAND} - {escape(title)}</title>
    <link rel="icon" href="{favicon_data_uri()}">
    <style>
      body {{ margin:0; background:#f6f8fb; color:#111827; font-family:Arial, Helvetica, sans-serif; }}
      .shell {{ max-width:1100px; margin:0 auto; padding:24px 16px 44px; }}
      .hero {{ background:#0f172a; color:#fff; border-radius:10px; padding:28px 22px; text-align:center; }}
      .hero img {{ display:block; margin:0 auto 12px; max-width:104px; height:auto; }}
      .hero h1 {{ margin:0; font-size:34px; }}
      .hero p {{ margin:8px 0 0; color:#cbd5e1; }}
      .card {{ background:#fff; border:1px solid #e5e7eb; border-radius:10px; padding:16px; margin:14px 0; }}
      table {{ width:100%; border-collapse:collapse; background:#fff; }}
      th, td {{ text-align:left; padding:8px; border-bottom:1px solid #edf0f4; font-size:13px; vertical-align:top; }}
      th {{ color:#64748b; text-transform:uppercase; font-size:11px; letter-spacing:.04em; }}
      .badge {{ display:inline-block; border-radius:999px; padding:4px 8px; background:#dbeafe; color:#1d4ed8; font-weight:700; font-size:12px; }}
      .important {{ border-left:4px solid #b45309; background:#fffbeb; }}
      ul {{ margin:6px 0 0; padding-left:20px; line-height:1.45; }}
      .plan {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:8px; margin-top:10px; }}
      .metric {{ background:#0f172a; color:#fff; border-radius:8px; padding:10px; }}
      .metric span {{ display:block; color:#cbd5e1; font-size:12px; }}
      .metric strong {{ display:block; margin-top:3px; }}
    </style>
  </head>
  <body>
    <main class="shell">
      <section class="hero">
        {data_uri_img_tag('icon_mark', width=92)}
        <h1>{PRODUCT_BRAND} Setups</h1>
        <p>{escape(title)}</p>
        <p>Generated {escape(str(payload.get('generated_at') or ''))} · Provider calls 0 · FMP calls 0</p>
      </section>
      <section class="card">
        <h2>Summary</h2>
        <ul>
          <li>{len(top5)} complete setup(s) selected from {summary.get('candidates_considered', 0)} locally available candidate(s).</li>
          <li>{summary.get('pending_candidate_count', len(pending))} high-quality candidate(s) remain pending because complete setup levels are unavailable.</li>
          <li>Only complete setups appear in the quick reference and full setup cards.</li>
        </ul>
      </section>
      <section class="card">
        <h2>Quick Reference - Complete Setups</h2>
        <table>
          <thead><tr><th>#</th><th>Ticker</th><th>Sector</th><th>Signal</th><th>Setup</th><th>Plan Status</th><th>Current</th><th>Entry Zone</th><th>Target 1</th><th>Target 2</th><th>Invalidation</th><th>R/R</th><th>Time Horizon</th><th>Setup Quality</th><th>ATR</th><th>Volume</th><th>Relative Strength</th></tr></thead>
          <tbody>{rows}</tbody>
        </table>
      </section>
      <section>{cards}</section>
      <section class="card">
        <h2>Pending Watchlist Candidates</h2>
        {pending_html}
      </section>
      <section class="card">
        <h2>Methodology</h2>
        <ul>
          <li>Complete setups require local price, entry, target, invalidation, reward/risk, ATR, volume, and relative strength fields.</li>
          <li>Incomplete candidates are not rendered as full setup cards.</li>
          <li>Levels are generated from saved Qavorel data only. No provider calls were made.</li>
        </ul>
      </section>
    </main>
  </body>
</html>
""")


def _sp500_html_card(item: dict[str, Any]) -> str:
    return render_research_card_static_html(research_card_from_sp500_setup(item))


def _pending_html(pending: list[dict[str, Any]]) -> str:
    if not pending:
        return "<p>No pending watchlist candidates.</p>"
    rows = []
    for item in pending[:5]:
        reasons = ", ".join(str(reason) for reason in (item.get("completion_reasons_display") or item.get("completion_reasons") or [])[:3]) or "Incomplete setup"
        rows.append(f"<li><strong>{escape(str(item.get('ticker') or ''))}</strong> - Core score {_fmt(item.get('core_watchlist_score'))} - {escape(reasons)}</li>")
    return "<p>The following high-quality Core 50 names ranked well, but full setup levels are not available in saved outputs:</p><ul>" + "".join(rows) + "</ul>"


def _gate_diagnostic(candidate: dict[str, Any], core: dict[str, Any], signal: dict[str, Any], plan: dict[str, Any], freshness: dict[str, Any]) -> dict[str, Any]:
    reasons = candidate.get("completion_reasons") or ([candidate.get("exclusion_reason")] if candidate.get("exclusion_reason") else [])
    reasons = [str(reason) for reason in reasons if str(reason).strip()]
    missing_fields = _missing_fields_from_reasons(reasons)
    local_history = _history_from_core(core)
    can_repair = bool(local_history) and any(reason in {"missing_research_plan", "missing_entry_zone", "missing_targets", "missing_invalidation", "missing_reward_risk", "missing_atr_check", "missing_volume_confirmation"} for reason in reasons)
    return {
        "ticker": candidate.get("ticker") or core.get("ticker"),
        "company_name": candidate.get("company_name") or core.get("company_name"),
        "core_score": candidate.get("core_watchlist_score") or core.get("core_watchlist_score"),
        "signal": candidate.get("signal") or signal.get("signal"),
        "candidate_rank": core.get("overall_rank"),
        "rejected_reason": reasons[0] if reasons else "incomplete_setup",
        "rejected_reason_display": _human_completion_reason(reasons[0]) if reasons else "Incomplete setup",
        "missing_fields": missing_fields,
        "invalid_fields": ["plan_geometry_status"] if "invalid_plan_geometry" in reasons else [],
        "price_data_status": "available" if local_history else "missing_local_price_history",
        "research_plan_status": plan.get("plan_status") or ("missing" if not plan else "incomplete"),
        "atr_check_status": plan.get("atr_check_label") or candidate.get("atr_check") or "Unknown",
        "volume_confirmation_status": plan.get("volume_confirmation_label") or candidate.get("volume_confirmation") or "Unknown",
        "relative_strength_status": plan.get("relative_strength_label") or candidate.get("relative_strength") or "Unknown",
        "plan_geometry_status": plan.get("plan_geometry_status") or plan.get("plan_validation_status") or "missing",
        "can_be_repaired_locally": can_repair,
        "recommended_fix": _recommended_fix(reasons, bool(local_history)),
    }


def _missing_fields_from_reasons(reasons: list[str]) -> list[str]:
    mapping = {
        "missing_research_plan": ["ideal_entry_low", "target_1", "target_2", "invalidation_level", "reward_risk_target_2"],
        "missing_entry_zone": ["ideal_entry_low", "ideal_entry_high", "ideal_entry_mid"],
        "missing_targets": ["target_1", "target_2"],
        "missing_invalidation": ["invalidation_level"],
        "missing_reward_risk": ["reward_risk_target_2"],
        "missing_atr_check": ["atr_check_label"],
        "missing_volume_confirmation": ["volume_confirmation_label"],
        "missing_relative_strength": ["relative_strength_label"],
        "missing_plan_actionability": ["plan_actionability_label"],
        "missing_thesis": ["thesis_bullets"],
        "missing_caution": ["caution_bullets"],
        "missing_next_checks": ["next_check_bullets"],
        "missing_current_price": ["current_price"],
        "missing_price_date": ["price_date"],
        "missing_price_freshness": ["price_freshness"],
    }
    fields: list[str] = []
    for reason in reasons:
        fields.extend(mapping.get(reason, []))
    return _dedupe(fields)


def _recommended_fix(reasons: list[str], has_local_history: bool) -> list[str]:
    if not has_local_history:
        return ["Populate local OHLCV/provider cache before generating plan levels."]
    if "missing_relative_strength" in reasons:
        return ["Populate SPY/sector benchmark cache or allow benchmark-unavailable relative strength with a penalty."]
    if "missing_volume_confirmation" in reasons:
        return ["Compute volume confirmation from local OHLCV."]
    if any(reason in reasons for reason in {"missing_research_plan", "missing_entry_zone", "missing_targets", "missing_invalidation", "missing_reward_risk", "missing_atr_check"}):
        return ["Run local research plan repair for this ticker using saved OHLCV."]
    if "invalid_plan_geometry" in reasons:
        return ["Review repaired entry, target, and invalidation geometry."]
    return ["Review saved research-plan and setup-quality fields."]


def _top_gate_reasons(diagnostics: list[dict[str, Any]]) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for item in diagnostics:
        reason = str(item.get("rejected_reason") or "incomplete_setup")
        counter[reason] += 1
    return dict(counter.most_common(6))


def _zero_picks_reason(selected: list[dict[str, Any]], diagnostics: list[dict[str, Any]]) -> str | None:
    if selected:
        return None
    reasons = _top_gate_reasons(diagnostics)
    if not reasons:
        return "no_candidate_pool"
    return next(iter(reasons))


def build_pick_gate_diagnostics(payload: dict[str, Any]) -> dict[str, Any]:
    diagnostics = payload.get("gate_diagnostics", []) if isinstance(payload.get("gate_diagnostics"), list) else []
    top_reasons = _top_gate_reasons([item for item in diagnostics if isinstance(item, dict)])
    return {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "mode": "sp500_pick_gate_diagnostics",
        "diagnostic_count": len(diagnostics),
        "top_reasons": top_reasons,
        "research_plan_repair_attempted": payload.get("summary", {}).get("research_plan_repair_attempted", False),
        "research_plan_repair_success_count": payload.get("summary", {}).get("research_plan_repair_success_count", 0),
        "research_plan_repair_failed_count": payload.get("summary", {}).get("research_plan_repair_failed_count", 0),
        "relative_strength_benchmark_available": payload.get("summary", {}).get("relative_strength_benchmark_available", False),
        "volume_confirmation_fallback_used": payload.get("summary", {}).get("volume_confirmation_fallback_used", False),
        "diagnostics": diagnostics,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
    }


def render_pick_gate_diagnostics_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{escape(str(item.get('ticker') or ''))}</td>"
        f"<td>{escape(str(item.get('core_score') or ''))}</td>"
        f"<td>{escape(str(item.get('signal') or ''))}</td>"
        f"<td>{escape(str(item.get('rejected_reason_display') or item.get('rejected_reason') or ''))}</td>"
        f"<td>{escape(', '.join(str(field) for field in item.get('missing_fields', [])[:6]))}</td>"
        f"<td>{escape(str(item.get('price_data_status') or ''))}</td>"
        f"<td>{escape(str(item.get('can_be_repaired_locally')))}</td>"
        f"<td>{escape('; '.join(str(fix) for fix in item.get('recommended_fix', [])[:2]))}</td>"
        "</tr>"
        for item in payload.get("diagnostics", [])
    )
    reason_rows = "".join(f"<li>{escape(_human_completion_reason(reason))}: {count}</li>" for reason, count in (payload.get("top_reasons") or {}).items()) or "<li>None.</li>"
    diagnostic_rows = rows or '<tr><td colspan="8">No rejected candidates.</td></tr>'
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} S&P 500 Pick Gate Diagnostics</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1100px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;font-size:13px;vertical-align:top}th{color:#64748b;text-transform:uppercase;font-size:11px}li{margin:6px 0}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}</style></head><body><main>"
        f"<div class=\"brand\">{data_uri_img_tag('icon_mark', width=48)}<h1>S&P 500 Pick Gate Diagnostics</h1></div>"
        f"<p>Rejected candidates: {payload.get('diagnostic_count', 0)}. Provider calls: 0. FMP calls: 0.</p>"
        "<h2>Main Blockers</h2><ul>"
        f"{reason_rows}</ul>"
        "<h2>Rejected Candidates</h2>"
        "<table><thead><tr><th>Ticker</th><th>Core Score</th><th>Signal</th><th>Reason</th><th>Missing Fields</th><th>Price Data</th><th>Repairable</th><th>Recommended Fix</th></tr></thead>"
        f"<tbody>{diagnostic_rows}</tbody></table>"
        "</main></body></html>"
    )


def build_sp500_top5_quality(payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    top5 = payload.get("top5", []) if isinstance(payload.get("top5"), list) else []
    pending = payload.get("pending_candidates", []) if isinstance(payload.get("pending_candidates"), list) else []
    for item in top5:
        ticker = item.get("ticker")
        if not item.get("complete_research_setup"):
            errors.append(f"{ticker}: incomplete setup rendered as complete card")
        for field, label in [("entry_zone", "Entry Zone"), ("target_1", "Target 1"), ("target_2", "Target 2"), ("invalidation", "Invalidation"), ("reward_risk", "Reward/Risk")]:
            if not item.get(field):
                errors.append(f"{ticker}: missing {label} in complete setup")
        for field, label in [("atr_check", "ATR Check"), ("volume_confirmation", "Volume"), ("relative_strength", "Relative Strength")]:
            if str(item.get(field) or "Unknown") == "Unknown":
                errors.append(f"{ticker}: {label} is Unknown in complete setup")
        for field, label in [
            ("time_horizon", "Time Horizon"),
            ("activation_trigger", "Activation Trigger"),
            ("review_signals", "Review Signals"),
            ("setup_quality_score", "Setup Quality"),
            ("price_vs_entry_label", "Price vs Entry"),
            ("event_risk_label", "Event Risk"),
        ]:
            if not item.get(field):
                errors.append(f"{ticker}: missing {label} in complete setup")
        if str(item.get("relative_strength") or "") == "Benchmark unavailable" and not item.get("relative_strength_bullets"):
            errors.append(f"{ticker}: benchmark-unavailable relative strength lacks explanation")
        if "Plan levels were repaired from local OHLCV" in " ".join(str(value) for value in item.get("thesis_bullets") or []):
            errors.append(f"{ticker}: diagnostic repair copy leaked into thesis")
        if (_number(item.get("target_1")) or 0) < (_number(item.get("current_price")) or -1) and item.get("plan_status") not in {"Wait for Pullback", "Wait for Deep Pullback", "Wait for Retest"}:
            errors.append(f"{ticker}: target below current price without pullback/retest status")
    requested = int(payload.get("top_n_requested") or payload.get("summary", {}).get("top_n_requested") or 5)
    if len(top5) < requested:
        warnings.append(f"Only {len(top5)} complete setup(s) available; requested {requested}.")
    return {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "status": "failed" if errors else "passed",
        "complete_setup_count": len(top5),
        "pending_candidate_count": len(pending),
        "errors": errors,
        "warnings": warnings,
    }


def render_sp500_top5_quality_html(payload: dict[str, Any]) -> str:
    return (
        f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{PRODUCT_BRAND} S&P 500 Top 5 Quality</title>"
        f"<link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:900px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}li{margin:6px 0}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}</style></head><body><main>"
        f"<div class=\"brand\">{data_uri_img_tag('icon_mark', width=48)}<h1>S&P 500 Top 5 Quality - {escape(str(payload.get('status')))}</h1></div>"
        f"<p>Complete setups: {payload.get('complete_setup_count', 0)}. Pending candidates: {payload.get('pending_candidate_count', 0)}.</p>"
        "<h2>Errors</h2>"
        f"{_html_bullets(payload.get('errors') or ['None.'])}"
        "<h2>Warnings</h2>"
        f"{_html_bullets(payload.get('warnings') or ['None.'])}"
        "</main></body></html>"
    )


def _brief_title(requested: int, complete_count: int) -> str:
    if complete_count >= requested:
        return f"S&P 500 Top {requested} Research Setups"
    if complete_count == 1:
        return "S&P 500 Setup Brief - 1 Complete Setup"
    if complete_count == 0:
        return "S&P 500 Core Watchlist Brief - No Complete Setups Today"
    return f"S&P 500 Setup Brief - {complete_count} Complete Setups"


def _html_bullets(items: list[Any]) -> str:
    clean = [str(item) for item in items if str(item).strip()]
    return "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in clean) + "</ul>"


def _best_plan_text(item: dict[str, Any]) -> str:
    status = str(item.get("plan_status") or "")
    if "Pullback" in status:
        return "Best plan: wait for pullback."
    if "Breakout" in status:
        return "Best plan: wait for breakout confirmation."
    return "Best plan: validate current price before use."


def _score_candidate(core: dict[str, Any], plan: dict[str, Any], signal: dict[str, Any], technical: dict[str, Any], freshness: dict[str, Any], paths: dict[str, str]) -> dict[str, Any]:
    ticker = str(core.get("ticker") or plan.get("ticker") or signal.get("ticker") or "").upper()
    signal_value = str(signal.get("signal") or plan.get("signal") or "").upper()
    if signal_value in {"DATA_BLOCKED", "AVOID"}:
        return {"ticker": ticker, "eligible": False, "exclusion_reason": f"{signal_value} signal"}
    if plan and (plan.get("plan_validation_status") == "invalid" or plan.get("plan_status") == "invalid"):
        return {"ticker": ticker, "eligible": False, "exclusion_reason": "invalid plan geometry"}
    if freshness.get("stale_critical_data") or freshness.get("price_stale"):
        return {"ticker": ticker, "eligible": False, "exclusion_reason": "stale critical price data"}
    current_price = _number(plan.get("current_price")) if plan else None
    if current_price is None:
        current_price = _number(core.get("latest_price"))
    if current_price is None:
        return {"ticker": ticker, "eligible": False, "exclusion_reason": "missing current price"}
    completion_status, completion_reasons = _completion_gate(core, plan, signal, freshness)
    completion_reasons_display = [_human_completion_reason(reason) for reason in completion_reasons]
    core_score = _number(core.get("core_watchlist_score")) or 0
    brain_score = _number(signal.get("brain_v2_score")) or 0
    directional_score = _directional_signal_score(signal_value)
    technical_score = _technical_setup_score(technical, plan)
    plan_score = _plan_quality_score(plan)
    volume_score = _number(plan.get("volume_confirmation_score")) if plan else _number(technical.get("volume_confirmation_score"))
    relative_score = _number(plan.get("relative_strength_score")) if plan else None
    data_score = _number(signal.get("data_reliability_score")) or _number(core.get("data_reliability_score")) or 0
    risk_penalty, caveats = _risk_penalty(plan, signal, technical)
    score = (
        core_score * 0.15
        + brain_score * 0.15
        + directional_score * 0.15
        + technical_score * 0.15
        + plan_score * 0.20
        + (_number(plan.get("atr_check_score")) or 0) * 0.07
        + (volume_score or 0) * 0.05
        + (relative_score or 0) * 0.05
        + data_score * 0.03
        - risk_penalty
    )
    has_plan = bool(plan)
    entry_zone = _entry_zone(plan) if has_plan else None
    reason = _selection_reason(core, plan, signal, technical, has_plan)
    if not has_plan:
        caveats.append("Full research-plan levels are not available in saved outputs.")
    elif not completion_status:
        caveats.append("Complete research-plan gate was not satisfied.")
    return {
        "eligible": True,
        "rank": None,
        "ticker": ticker,
        "company_name": core.get("company_name") or plan.get("company_name") or signal.get("company_name") or "",
        "sector": core.get("sector") or _sector_from_plan(plan) or "Unknown",
        "signal": signal_value or plan.get("signal_display") or "Watch",
        "signal_display": _signal_display(signal_value or plan.get("signal_display") or "Watch"),
        "setup_type": plan.get("setup_type") or "Core Liquidity Watch",
        "plan_status": plan.get("plan_actionability_label") or plan.get("plan_status_detail") or ("Research Plan Pending" if not has_plan else "Plan Unavailable"),
        "current_price": current_price,
        "entry_zone": entry_zone,
        "target_1": _number(plan.get("target_1")),
        "target_2": _number(plan.get("target_2")),
        "invalidation": _number(plan.get("invalidation_level")),
        "reward_risk": _rr_label(plan),
        "atr_check": plan.get("atr_check_label") or "Unknown",
        "volume_confirmation": plan.get("volume_confirmation_label") or _volume_label(volume_score),
        "relative_strength": plan.get("relative_strength_label") or "Unknown",
        "price_date": plan.get("price_date") or core.get("price_date"),
        "price_freshness": plan.get("price_freshness") or core.get("price_freshness"),
        "top5_score": round(max(0.0, min(100.0, score)), 2),
        "pick_score": round(max(0.0, min(100.0, score)), 2),
        "complete_research_setup": bool(completion_status),
        "completion_status": "complete" if completion_status else "incomplete",
        "completion_reason": completion_reasons[0] if completion_reasons else "complete",
        "completion_reasons": completion_reasons,
        "completion_reason_display": completion_reasons_display[0] if completion_reasons_display else "Complete",
        "completion_reasons_display": completion_reasons_display,
        "selection_reason": reason,
        "main_caveat": caveats[:4] or ["Review the setup before using levels."],
        "thesis_bullets": _list(plan.get("thesis_bullets")) or reason,
        "caution_bullets": _list(plan.get("caution_bullets")) or caveats[:4] or ["Confirm latest price before using levels."],
        "next_check_bullets": _list(plan.get("next_check_bullets")) or ["Confirm latest price.", "Review risk context.", "Use attached reports for full detail."],
        "rr_from_entry_low_to_target_2": _number(plan.get("rr_from_entry_low_to_target_2")),
        "rr_from_entry_mid_to_target_2": _number(plan.get("rr_from_entry_mid_to_target_2")),
        "rr_from_entry_high_to_target_2": _number(plan.get("rr_from_entry_high_to_target_2")),
        "rr_from_current_price_to_target_2": _number(plan.get("rr_from_current_price_to_target_2")),
        "rr_from_trigger_price_to_target_2": _number(plan.get("rr_from_trigger_price_to_target_2")),
        "current_price_rr_label": plan.get("current_price_rr_label") or "Unknown",
        "entry_zone_rr_label": plan.get("entry_zone_rr_label") or "Unknown",
        "plan_geometry_status": plan.get("plan_geometry_status") or plan.get("plan_validation_status"),
        "source_paths": {
            "core_watchlist_json": paths["core_watchlist_json"],
            "research_plans_json": paths["research_plans_json"],
            "directional_signals_json": paths["directional_signals_json"],
            "technical_signals_json": paths["technical_signals_json"],
        },
        "core_watchlist_score": core_score,
        "brain_v2_score": brain_score,
        "research_plan_quality_score": plan_score,
        "volume_confirmation_score": volume_score,
        "relative_strength_score": relative_score,
        "data_reliability_score": data_score,
    }


def _enrich_pick_management(
    candidate: dict[str, Any],
    plan: dict[str, Any],
    core: dict[str, Any],
    signal: dict[str, Any],
    technical: dict[str, Any],
    freshness: dict[str, Any],
    generated_at: str,
) -> dict[str, Any]:
    if not candidate.get("eligible"):
        return candidate
    enriched = dict(candidate)
    status = str(enriched.get("plan_status") or "")
    setup = str(enriched.get("setup_type") or "")
    signal_value = str(enriched.get("signal") or signal.get("signal") or "WATCH").upper()
    time_horizon, horizon_reason, review_window = _time_horizon(setup, status, signal_value)
    activation_type, activation_trigger, activation_bullets = _activation_trigger(enriched)
    price_label, price_bullets = _price_vs_entry(enriched)
    setup_quality_score, setup_quality_band, setup_quality_bullets = _setup_quality(enriched, plan)
    top5_bullets = _top5_selection_bullets(enriched)
    watch_bullets = _why_watch_not_buy(signal_value, enriched)
    review_signals = _review_signals(enriched)
    event_label, event_bullets = _event_risk(signal, plan, technical)
    data_bullets = _data_freshness_bullets(enriched, plan, generated_at)
    thesis = _friendly_thesis(enriched, plan, technical)
    caution = _friendly_caution(enriched, plan)
    next_checks = _friendly_next_checks(enriched, activation_bullets)
    enriched.update(
        {
            "time_horizon": time_horizon,
            "time_horizon_reason": horizon_reason,
            "review_window_days": review_window,
            "activation_trigger": activation_trigger,
            "activation_trigger_type": activation_type,
            "activation_trigger_bullets": activation_bullets,
            "review_signals": review_signals,
            "target_review_plan": "Reassess near Target 1 and Target 2; confirm whether volume and trend remain constructive.",
            "invalidation_review_plan": "Setup weakens below the invalidation threshold; review before relying on the plan.",
            "price_vs_entry_label": price_label,
            "price_vs_entry_bullets": price_bullets,
            "setup_quality_score": setup_quality_score,
            "setup_quality_band": setup_quality_band,
            "setup_quality_bullets": setup_quality_bullets,
            "top5_selection_reason": "Selected because it has a complete research plan and valid setup quality.",
            "top5_selection_bullets": top5_bullets,
            "why_watch_not_buy_bullets": watch_bullets,
            "event_risk_label": event_label,
            "event_risk_bullets": event_bullets,
            "price_freshness": enriched.get("price_freshness") or "fresh",
            "plan_generated_at": plan.get("generated_at") or generated_at,
        "source_data_mode": "Saved Qavorel data",
            "provider_calls_made_for_plan": int(_number(plan.get("provider_calls_made")) or 0),
            "data_freshness_bullets": data_bullets,
            "thesis_bullets": thesis,
            "caution_bullets": caution,
            "next_check_bullets": next_checks,
            "relative_strength_source": plan.get("relative_strength_source"),
            "relative_strength_vs_spy_20d": plan.get("relative_strength_vs_spy_20d"),
            "relative_strength_vs_spy_63d": plan.get("relative_strength_vs_spy_63d"),
            "relative_strength_vs_sector_20d": plan.get("relative_strength_vs_sector_20d"),
            "relative_strength_vs_sector_63d": plan.get("relative_strength_vs_sector_63d"),
            "relative_strength_bullets": _list(plan.get("relative_strength_bullets")) or _relative_strength_display_bullets(enriched, plan),
            "benchmark_missing_reason": plan.get("benchmark_missing_reason"),
        }
    )
    return enriched


def _completion_gate(core: dict[str, Any], plan: dict[str, Any], signal: dict[str, Any], freshness: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not plan:
        return False, ["missing_research_plan"]
    signal_value = str(signal.get("signal") or plan.get("signal") or "").upper()
    if signal_value in {"DATA_BLOCKED", "AVOID"}:
        reasons.append("blocked_signal")
    if freshness.get("stale_critical_data") or freshness.get("price_stale"):
        reasons.append("stale_price_data")
    required_identity = ["ticker", "company_name", "signal", "setup_type"]
    for field in required_identity:
        if not plan.get(field) and not core.get(field):
            reasons.append(f"missing_{field}")
    if not (core.get("sector") or plan.get("sector") or plan.get("sector_group")):
        reasons.append("missing_sector")
    for field in ["current_price", "price_date", "price_freshness"]:
        if plan.get(field) in {None, ""}:
            reasons.append(f"missing_{field}")
    for field in ["ideal_entry_low", "ideal_entry_high", "ideal_entry_mid", "target_1", "target_2", "invalidation_level", "reward_risk_target_2"]:
        if _number(plan.get(field)) is None:
            reasons.append(_missing_plan_reason(field))
    geometry = str(plan.get("plan_geometry_status") or plan.get("plan_validation_status") or "").lower()
    if geometry not in {"valid", "valid_with_warnings"}:
        reasons.append("invalid_plan_geometry" if geometry == "invalid" else "missing_plan_geometry_status")
    if str(plan.get("atr_check_label") or "Unknown") == "Unknown":
        reasons.append("missing_atr_check")
    if str(plan.get("volume_confirmation_label") or "Unknown") == "Unknown":
        reasons.append("missing_volume_confirmation")
    if str(plan.get("relative_strength_label") or "Unknown") == "Unknown":
        reasons.append("missing_relative_strength")
    if not plan.get("plan_actionability_label") and not plan.get("plan_status_detail"):
        reasons.append("missing_plan_actionability")
    if not _list(plan.get("thesis_bullets")):
        reasons.append("missing_thesis")
    if not (_list(plan.get("caution_bullets")) or _list(plan.get("main_risk_bullets"))):
        reasons.append("missing_caution")
    if not _list(plan.get("next_check_bullets")):
        reasons.append("missing_next_checks")
    return not reasons, _dedupe(reasons)


def _time_horizon(setup: str, status: str, signal: str) -> tuple[str, str, int | None]:
    setup_l = setup.lower()
    status_l = status.lower()
    if "deep pullback" in status_l:
        return "21-63 trading days", "Deep pullback setup may need a longer reset before the entry zone becomes active.", 63
    if signal in {"SELL_REVIEW", "AVOID"} or "risk" in setup_l:
        return "Manual timing review", "Risk review setups require manual timing and confirmation.", None
    if "breakout" in setup_l or "breakout" in status_l:
        return "1-5 trading days", "Breakout setups require near-term confirmation.", 5
    if "pullback" in setup_l or "balanced" in setup_l or "entry zone active" in status_l:
        return "5-21 trading days", "Setup uses a practical swing-trading review window with local ATR validation.", 21
    return "5-21 trading days", "Default review window for complete S&P 500 research setups.", 21


def _activation_trigger(item: dict[str, Any]) -> tuple[str, str, list[str]]:
    status = str(item.get("plan_status") or "")
    entry = str(item.get("entry_zone") or "the preferred entry zone")
    trigger = item.get("trigger_price")
    if status == "Entry Zone Active":
        return (
            "entry_zone_active",
            "Current price is inside the preferred entry zone.",
            ["Current price is inside the preferred entry zone.", "Setup is active for review while price remains inside the zone."],
        )
    if "Deep Pullback" in status:
        return (
            "deep_pullback",
            f"Price must reset into {entry}.",
            ["This is not an active setup.", "Price must pull back into the entry zone.", "Targets are measured from planned entry, not current price."],
        )
    if "Pullback" in status:
        return (
            "pullback",
            f"Price must pull back into {entry}.",
            ["Price must pull back into the entry zone.", "Volume should remain constructive during the reset."],
        )
    if "Breakout" in status:
        trigger_text = _money(trigger) if trigger is not None else "the breakout trigger"
        return (
            "breakout",
            f"Price must close above {trigger_text}.",
            ["Price must close above the trigger level.", "Breakout should occur on above-normal volume."],
        )
    return (
        "manual_review",
        "Validate the setup against current price before use.",
        ["Confirm current price.", "Review whether the entry zone is still relevant."],
    )


def _price_vs_entry(item: dict[str, Any]) -> tuple[str, list[str]]:
    current = _number(item.get("current_price"))
    low, high = _entry_bounds_from_item(item)
    status = str(item.get("plan_status") or "")
    if current is None or low is None or high is None:
        return "Entry context unavailable", ["Current price or entry zone is unavailable."]
    if low <= current <= high:
        return "Inside entry zone", ["Current price is inside the preferred entry zone.", "Plan can be reviewed now."]
    if current > high:
        pct = (current - high) / high * 100 if high else 0
        if "Deep Pullback" in status or pct > 8:
            return "Far above entry zone", ["Current price is far above the preferred entry zone.", "Targets are measured from planned entry, not current price."]
        return "Slightly above entry zone", ["Current price is above the preferred entry zone.", "Wait for price to reset before treating the setup as active."]
    return "Below entry zone", ["Current price is below the preferred entry zone.", "Wait for price to reclaim the zone or trigger before review."]


def _setup_quality(item: dict[str, Any], plan: dict[str, Any]) -> tuple[int, str, list[str]]:
    score = 50.0
    bullets: list[str] = []
    if str(item.get("plan_geometry_status") or "").lower() in {"valid", "valid_with_warnings"}:
        score += 15
        bullets.append("Plan geometry is valid.")
    atr = str(item.get("atr_check") or "")
    if atr == "Realistic":
        score += 15
        bullets.append("ATR check is realistic.")
    elif atr:
        score += 5
        bullets.append(f"ATR check: {atr}.")
    volume = str(item.get("volume_confirmation") or "")
    if volume in {"Strong", "Positive"}:
        score += 10
        bullets.append(f"Volume confirmation is {volume.lower()}.")
        if volume == "Positive":
            score -= 3
            bullets.append("Volume is positive but not strong.")
    elif volume:
        bullets.append(f"Volume confirmation is {volume.lower()}.")
    relative = str(item.get("relative_strength") or "")
    if relative in {"Leader", "Outperforming", "Outperforming sector peers", "Outperforming SPY"} or relative.startswith("Outperforming") or relative.startswith("Peer-relative") or relative.startswith("Mixed"):
        score += 8
        bullets.append("Relative strength is supportive.")
    elif relative == "Benchmark unavailable":
        score -= 6
        bullets.append("Relative strength benchmark is unavailable; score was penalized.")
    if str(item.get("relative_strength_source") or plan.get("relative_strength_source") or "") in {"core50_sector_peer_median", "sector_peer_median", "peer_median"}:
        score -= 3
        bullets.append("Relative strength uses a peer fallback rather than SPY/sector ETF cache.")
    rr = _number(item.get("rr_from_current_price_to_target_2"))
    if rr is not None and rr >= 1.5:
        score += 8
        bullets.append("Reward/risk from current price remains acceptable.")
    elif rr is not None:
        bullets.append("Reward/risk from current price is weaker than planned entry.")
    if rr is not None and rr < 2.0:
        score -= 5
        bullets.append("Current-price reward/risk is below 2.0R.")
    if str(item.get("price_freshness") or "").lower() in {"fresh", "saved provider data"}:
        score += 4
        bullets.append("Saved price data is usable for local review.")
    if str(item.get("plan_status") or "").startswith("Wait for Pullback"):
        score -= 5
        bullets.append("Plan is waiting for a pullback.")
    if str(item.get("event_risk_label") or plan.get("event_risk_label") or "Event data unavailable") == "Event data unavailable":
        score -= 5
        bullets.append("Event data is unavailable.")
    catalyst_value = item.get("catalyst_context") or plan.get("catalyst_context") or []
    catalyst_text = catalyst_value if isinstance(catalyst_value, str) else " ".join(str(value) for value in catalyst_value)
    if not catalyst_text or "unavailable" in catalyst_text.lower():
        score -= 3
        bullets.append("No high-confidence catalyst is available in saved outputs.")
    max_score = 95
    if str(item.get("signal") or "").upper() == "WATCH":
        max_score = min(max_score, 90)
        bullets.append("Watch signal caps setup quality below 91 without an exceptional override.")
    score = int(round(max(0, min(max_score, score))))
    band = "Excellent" if score >= 88 else "Good" if score >= 72 else "Fair" if score >= 55 else "Weak" if score > 0 else "Incomplete"
    return score, band, _dedupe(bullets)


def _top5_selection_bullets(item: dict[str, Any]) -> list[str]:
    bullets = ["Complete research plan available.", "Plan geometry passed the setup gate."]
    if item.get("entry_zone_rr_label"):
        bullets.append(f"Entry-zone reward/risk is {str(item.get('entry_zone_rr_label')).lower()}.")
    if str(item.get("atr_check") or "") == "Realistic":
        bullets.append("ATR check is realistic.")
    if str(item.get("volume_confirmation") or "") in {"Strong", "Positive"}:
        bullets.append(f"Volume confirmation is {str(item.get('volume_confirmation')).lower()}.")
    if item.get("sector"):
        bullets.append("Sector diversification supported inclusion.")
    return bullets[:5]


def _why_watch_not_buy(signal: str, item: dict[str, Any]) -> list[str]:
    if signal != "WATCH":
        return []
    bullets = [
        "Directional signal has not upgraded to Buy.",
        "Evidence is constructive but not decisive.",
        "Manual confirmation is still required.",
    ]
    if str(item.get("relative_strength") or "") == "Benchmark unavailable":
        bullets.append("Relative strength benchmark is unavailable.")
    return bullets


def _review_signals(item: dict[str, Any]) -> list[str]:
    return [
        "Reassess near Target 1.",
        "Reassess near Target 2.",
        "Setup weakens below the invalidation threshold.",
        "Recheck if volume confirmation deteriorates.",
    ]


def _event_risk(signal: dict[str, Any], plan: dict[str, Any], technical: dict[str, Any]) -> tuple[str, list[str]]:
    text = " ".join(str(value) for value in list(signal.get("catalysts") or []) + list(plan.get("catalyst_context") or []) + list(technical.get("catalysts") or []))
    if "earnings" in text.lower():
        return "Earnings watch", ["Saved outputs mention earnings context.", "Review event timing before relying on levels."]
    return "Event data unavailable", ["Event data unavailable in saved outputs.", "Do not rely on event timing without manual review."]


def _data_freshness_bullets(item: dict[str, Any], plan: dict[str, Any], generated_at: str) -> list[str]:
    price = str(item.get("price_freshness") or "Fresh").replace("_", " ").title()
    generated = _human_et(plan.get("generated_at") or generated_at)
    return [
        f"Price data: {price}.",
        f"Plan generated: {generated}.",
        f"Provider calls for plan: {int(_number(plan.get('provider_calls_made')) or 0)}.",
    ]


def _friendly_thesis(item: dict[str, Any], plan: dict[str, Any], technical: dict[str, Any]) -> list[str]:
    status = str(item.get("plan_status") or "")
    bullets: list[str] = []
    if status == "Entry Zone Active":
        bullets.append("Price is inside the preferred entry zone.")
    elif "Pullback" in status:
        bullets.append("Trend remains constructive while preferred entry is below current price.")
        bullets.append("Reward/risk improves if price pulls back into the zone.")
    else:
        bullets.append("Setup has a complete local research plan for review.")
    if str(item.get("atr_check") or "") == "Realistic":
        bullets.append("ATR check suggests the plan is realistic.")
    volume = str(item.get("volume_confirmation") or "")
    if volume in {"Strong", "Positive"}:
        bullets.append(f"Volume confirmation is {volume.lower()}.")
    rr_label = str(item.get("current_price_rr_label") or "")
    if rr_label in {"Attractive", "Acceptable"}:
        bullets.append(f"Reward/risk remains {rr_label.lower()} from current price.")
    elif item.get("entry_zone_rr_label"):
        bullets.append("Reward/risk is best judged from the planned entry zone.")
    return _dedupe(bullets[:5]) or ["No strong thesis yet - monitoring setup only."]


def _friendly_caution(item: dict[str, Any], plan: dict[str, Any]) -> list[str]:
    bullets = ["Validate current price before using levels."]
    status = str(item.get("plan_status") or "")
    signal = str(item.get("signal") or "")
    if signal == "WATCH":
        bullets.append("Signal is Watch, not Buy.")
    if "Pullback" in status:
        bullets.append("Wait for price to reach the preferred entry zone.")
    if str(item.get("relative_strength") or "") == "Benchmark unavailable":
        bullets.append("SPY/sector benchmark cache is unavailable; relative strength was penalized.")
    if str(item.get("event_risk_label") or "") == "Event data unavailable":
        bullets.append("Event timing is unavailable in saved outputs.")
    return _dedupe(bullets[:5])


def _friendly_next_checks(item: dict[str, Any], activation_bullets: list[str]) -> list[str]:
    checks = ["Confirm latest price.", "Review risk context.", "Check whether price reaches the plan zone."]
    if activation_bullets:
        checks.insert(1, activation_bullets[0])
    return _dedupe(checks[:5])


def _relative_strength_display_bullets(item: dict[str, Any], plan: dict[str, Any]) -> list[str]:
    label = str(item.get("relative_strength") or plan.get("relative_strength_label") or "Benchmark unavailable")
    if label == "Benchmark unavailable":
        return [
            "SPY and sector benchmark cache are missing.",
            "Core 50 sector peer fallback was unavailable.",
            "Pick score was penalized.",
        ]
    return [f"Relative strength label: {label}."]


def _entry_bounds_from_item(item: dict[str, Any]) -> tuple[float | None, float | None]:
    zone = str(item.get("entry_zone") or "")
    values = [_number(part.replace("$", "").strip()) for part in zone.split("-")]
    if len(values) >= 2:
        return values[0], values[1]
    return None, None


def _missing_plan_reason(field: str) -> str:
    return {
        "ideal_entry_low": "missing_entry_zone",
        "ideal_entry_high": "missing_entry_zone",
        "ideal_entry_mid": "missing_entry_zone",
        "target_1": "missing_targets",
        "target_2": "missing_targets",
        "invalidation_level": "missing_invalidation",
        "reward_risk_target_2": "missing_reward_risk",
    }.get(field, f"missing_{field}")


def _human_completion_reason(reason: str) -> str:
    return {
        "missing_research_plan": "Missing research plan levels",
        "blocked_signal": "Blocked signal",
        "stale_price_data": "Stale price data",
        "missing_ticker": "Missing ticker",
        "missing_company_name": "Missing company name",
        "missing_signal": "Missing signal",
        "missing_setup_type": "Missing setup type",
        "missing_sector": "Missing sector",
        "missing_current_price": "Missing current price",
        "missing_price_date": "Missing price date",
        "missing_price_freshness": "Missing price freshness",
        "missing_entry_zone": "Missing entry zone",
        "missing_targets": "Missing target levels",
        "missing_invalidation": "Missing invalidation level",
        "missing_reward_risk": "Missing reward/risk",
        "invalid_plan_geometry": "Invalid plan geometry",
        "missing_plan_geometry_status": "Missing plan geometry status",
        "missing_atr_check": "Missing ATR check",
        "missing_volume_confirmation": "Missing volume confirmation",
        "missing_relative_strength": "Missing relative strength",
        "missing_plan_actionability": "Missing plan actionability",
        "missing_thesis": "Missing thesis",
        "missing_caution": "Missing caution",
        "missing_next_checks": "Missing next checks",
    }.get(reason, str(reason).replace("_", " ").title())


def _select_with_sector_balance(candidates: list[dict[str, Any]], top_n: int) -> tuple[list[dict[str, Any]], list[str]]:
    selected: list[dict[str, Any]] = []
    sector_counts: dict[str, int] = {}
    deferred: list[dict[str, Any]] = []
    notes: list[str] = []
    for item in candidates:
        sector = str(item.get("sector") or "Unknown")
        if len(selected) < top_n and sector_counts.get(sector, 0) < 2:
            selected.append(item)
            sector_counts[sector] = sector_counts.get(sector, 0) + 1
        else:
            deferred.append(item)
    for item in deferred:
        if len(selected) >= top_n:
            break
        selected.append(item)
        sector = str(item.get("sector") or "Unknown")
        sector_counts[sector] = sector_counts.get(sector, 0) + 1
        if sector_counts[sector] > 2:
            notes.append(f"Sector diversification relaxed for {sector}; too few eligible alternatives were available.")
    return selected[:top_n], notes


def _summary(generated_at: str, top_n: int, candidates: list[dict[str, Any]], selected: list[dict[str, Any]], warnings: list[str], errors: list[str]) -> dict[str, Any]:
    sectors: dict[str, int] = {}
    for item in selected:
        sector = str(item.get("sector") or "Unknown")
        sectors[sector] = sectors.get(sector, 0) + 1
    return {
        "generated_at": generated_at,
        "mode": "sp500_top5",
        "top_n_requested": top_n,
        "candidates_considered": len(candidates),
        "candidates_selected": len(selected),
        "complete_setup_count": len(selected),
        "deep_dive_tickers": [item.get("ticker") for item in selected],
        "sector_counts": sectors,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "local_only_mode": True,
        "warning_count": len(warnings),
        "error_count": len(errors),
        "warnings": warnings,
        "errors": errors,
    }


def _core_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    rows = payload.get("selected") if isinstance(payload.get("selected"), list) else payload.get("records")
    return [row for row in rows or [] if isinstance(row, dict) and row.get("sp500_member", True)]


def _plan_needs_repair(plan: dict[str, Any]) -> bool:
    if not plan:
        return True
    for field in _REPAIR_REQUIRED_FIELDS:
        if field in {"atr_check_label", "volume_confirmation_label", "relative_strength_label"}:
            if str(plan.get(field) or "Unknown") == "Unknown":
                return True
        elif _missing_value(plan.get(field)):
            return True
    return False


def _repair_plan_from_local_ohlcv(
    core: dict[str, Any],
    signal: dict[str, Any],
    technical: dict[str, Any],
    freshness: dict[str, Any],
    relative_strength_benchmark_available: bool,
    core_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    history = _history_from_core(core)
    if len(history) < 60:
        return {}
    current_row = history[-1]
    previous_row = history[-2]
    current = _price(current_row)
    previous = _price(previous_row)
    atr = _atr(history[-15:])
    if current is None or previous is None or atr is None or atr <= 0:
        return {}
    latest_date = str(current_row.get("date") or "")
    highs = [_number(row.get("high")) for row in history]
    lows = [_number(row.get("low")) for row in history]
    closes = [_price(row) for row in history]
    highs = [value for value in highs if value is not None]
    lows = [value for value in lows if value is not None]
    closes = [value for value in closes if value is not None]
    recent_lows = lows[-20:] or lows
    recent_highs = highs[-20:] or highs
    sma20 = mean(closes[-20:]) if len(closes) >= 20 else current
    sma50 = mean(closes[-50:]) if len(closes) >= 50 else sma20
    support_candidates = [value for value in [sma20, sma50, min(recent_lows), current - atr] if value is not None and value < current]
    support = max(support_candidates) if support_candidates else current - atr
    entry_low = support - 0.25 * atr
    entry_high = support + 0.50 * atr
    if entry_high >= current:
        entry_high = min(current + 0.15 * atr, entry_high)
    entry_mid = (entry_low + entry_high) / 2
    invalidation = min(entry_low - 0.75 * atr, min(recent_lows) - 0.25 * atr)
    if invalidation >= entry_low:
        invalidation = entry_mid - 1.5 * atr
    risk = entry_mid - invalidation
    if risk <= 0:
        return {}
    resistance = max([value for value in recent_highs if value > entry_mid] or [entry_mid + risk])
    target_1 = max(entry_mid + risk, resistance)
    target_2 = max(entry_mid + 2 * risk, target_1 + 0.5 * atr)
    stretch = max(entry_mid + 3 * risk, target_2 + 0.5 * atr, max(highs[-252:] or highs))
    distance_pct = (current - entry_high) / entry_high * 100 if entry_high else 0
    distance_atr = (current - entry_high) / atr if atr else 0
    if current >= entry_low and current <= entry_high:
        actionability = "Entry Zone Active"
    elif current > entry_high and (distance_atr > 1.5 or distance_pct > 8):
        actionability = "Wait for Deep Pullback"
    elif current > entry_high:
        actionability = "Wait for Pullback"
    else:
        actionability = "Wait for Breakout"
    setup_type = _repair_setup_type(signal, technical, actionability)
    volume = _volume_fallback(history)
    relative_strength = _relative_strength_from_local_context(core, core_rows or [])
    relative_label = relative_strength["label"]
    relative_score = relative_strength["score"]
    rr_target_2 = (target_2 - entry_mid) / risk
    current_risk = current - invalidation
    rr_current = (target_2 - current) / current_risk if current_risk > 0 else None
    return {
        "ticker": str(core.get("ticker") or signal.get("ticker") or "").upper(),
        "company_name": core.get("company_name") or signal.get("company_name") or "",
        "sector": core.get("sector") or "",
        "signal": str(signal.get("signal") or "WATCH").upper(),
        "plan_status": "generated",
        "plan_validation_status": "valid_with_warnings",
        "plan_geometry_status": "valid_with_warnings",
        "setup_type": setup_type,
        "plan_actionability_label": actionability,
        "current_price": round(current, 2),
        "price_date": latest_date,
        "price_freshness": "fresh" if not (freshness.get("price_stale") or freshness.get("stale_critical_data")) else "stale",
        "ideal_entry_low": round(entry_low, 2),
        "ideal_entry_high": round(entry_high, 2),
        "ideal_entry_mid": round(entry_mid, 2),
        "target_1": round(target_1, 2),
        "target_2": round(target_2, 2),
        "stretch_target": round(stretch, 2),
        "invalidation_level": round(invalidation, 2),
        "risk_per_share": round(risk, 2),
        "reward_risk_target_1": round((target_1 - entry_mid) / risk, 2),
        "reward_risk_target_2": round(rr_target_2, 2),
        "reward_risk_stretch": round((stretch - entry_mid) / risk, 2),
        "rr_from_entry_low_to_target_2": _rr_from(entry_low, invalidation, target_2),
        "rr_from_entry_mid_to_target_2": round(rr_target_2, 2),
        "rr_from_entry_high_to_target_2": _rr_from(entry_high, invalidation, target_2),
        "rr_from_current_price_to_target_2": round(rr_current, 2) if rr_current is not None else None,
        "entry_zone_rr_label": _rr_label_from_value(rr_target_2),
        "current_price_rr_label": _rr_label_from_value(rr_current),
        "atr_check_label": _atr_label(entry_mid, invalidation, target_2, current, entry_high, atr),
        "atr_check_score": _atr_score(entry_mid, invalidation, target_2, current, entry_high, atr),
        "volume_confirmation_label": volume["label"],
        "volume_confirmation_score": volume["score"],
        "_volume_confirmation_fallback_used": volume["used"],
        "relative_strength_label": relative_label,
        "relative_strength_score": relative_score,
        "relative_strength_source": relative_strength["source"],
        "relative_strength_vs_spy_20d": relative_strength.get("vs_spy_20d"),
        "relative_strength_vs_spy_63d": relative_strength.get("vs_spy_63d"),
        "relative_strength_vs_sector_20d": relative_strength.get("vs_sector_20d"),
        "relative_strength_vs_sector_63d": relative_strength.get("vs_sector_63d"),
        "relative_strength_bullets": relative_strength["bullets"],
        "benchmark_missing_reason": relative_strength.get("benchmark_missing_reason"),
        "missing_benchmark_warnings": [] if relative_strength["source"] != "benchmark_unavailable" else [relative_strength.get("benchmark_missing_reason") or "Relative strength benchmark data unavailable locally."],
        "thesis_bullets": _repair_thesis(signal, technical, setup_type, actionability),
        "caution_bullets": _repair_caution(actionability, relative_strength_benchmark_available),
        "next_check_bullets": ["Confirm latest price.", "Review risk context.", "Check whether price reaches the plan zone."],
        "source_paths": {"provider_cache": str((core.get("source_paths") or {}).get("provider_cache") or "")},
        "local_only_mode": True,
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
        "_fallback_context": {"volume_confirmation_fallback_used": volume["used"], "relative_strength_benchmark_available": relative_strength_benchmark_available},
    }


def _apply_quality_fallbacks(
    plan: dict[str, Any],
    core: dict[str, Any],
    context: dict[str, Any],
    relative_strength_benchmark_available: bool,
    core_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not plan:
        return {}
    plan = dict(plan)
    if str(plan.get("volume_confirmation_label") or "Unknown") == "Unknown":
        volume = _volume_fallback(_history_from_core(core))
        if volume["label"] != "Unknown":
            plan["volume_confirmation_label"] = volume["label"]
            plan["volume_confirmation_score"] = volume["score"]
            plan["_volume_confirmation_fallback_used"] = True
    if str(plan.get("relative_strength_label") or "Unknown") in {"Unknown", "Benchmark unavailable"}:
        relative_strength = _relative_strength_from_local_context(core, core_rows or [])
        plan["relative_strength_label"] = relative_strength["label"]
        plan["relative_strength_score"] = _number(plan.get("relative_strength_score")) or relative_strength["score"]
        plan["relative_strength_source"] = relative_strength["source"]
        plan["relative_strength_vs_spy_20d"] = relative_strength.get("vs_spy_20d")
        plan["relative_strength_vs_spy_63d"] = relative_strength.get("vs_spy_63d")
        plan["relative_strength_vs_sector_20d"] = relative_strength.get("vs_sector_20d")
        plan["relative_strength_vs_sector_63d"] = relative_strength.get("vs_sector_63d")
        plan["relative_strength_bullets"] = relative_strength["bullets"]
        plan["benchmark_missing_reason"] = relative_strength.get("benchmark_missing_reason")
        if relative_strength["source"] == "benchmark_unavailable":
            plan.setdefault("missing_benchmark_warnings", []).append(relative_strength.get("benchmark_missing_reason") or "Relative strength benchmark data unavailable locally.")
    return plan


def _benchmark_data_available(core_rows: list[dict[str, Any]]) -> bool:
    for row in core_rows:
        ticker = str(row.get("ticker") or "").upper()
        if ticker in {"SPY", "QQQ", "XLK", "XLV", "XLF", "XLY", "XLC", "XLI", "XLP", "XLE", "XLU", "XLRE", "XLB"}:
            if _history_from_core(row):
                return True
    return False


def _relative_strength_from_local_context(core: dict[str, Any], core_rows: list[dict[str, Any]]) -> dict[str, Any]:
    ticker = str(core.get("ticker") or "").upper()
    sector = str(core.get("sector") or "Unknown")
    history = _history_from_core(core)
    stock_20 = _return_pct(history, 20)
    stock_63 = _return_pct(history, 63)
    spy_row = next((row for row in core_rows if str(row.get("ticker") or "").upper() == "SPY"), None)
    spy_20 = _return_pct(_history_from_core(spy_row or {}), 20) if spy_row else None
    spy_63 = _return_pct(_history_from_core(spy_row or {}), 63) if spy_row else None
    peer_20_values: list[float] = []
    peer_63_values: list[float] = []
    for row in core_rows:
        if str(row.get("ticker") or "").upper() == ticker:
            continue
        if str(row.get("sector") or "Unknown") != sector:
            continue
        peer_history = _history_from_core(row)
        value20 = _return_pct(peer_history, 20)
        value63 = _return_pct(peer_history, 63)
        if value20 is not None:
            peer_20_values.append(value20)
        if value63 is not None:
            peer_63_values.append(value63)
    peer_20 = median(peer_20_values) if peer_20_values else None
    peer_63 = median(peer_63_values) if peer_63_values else None
    vs_spy_20 = round(stock_20 - spy_20, 2) if stock_20 is not None and spy_20 is not None else None
    vs_spy_63 = round(stock_63 - spy_63, 2) if stock_63 is not None and spy_63 is not None else None
    vs_sector_20 = round(stock_20 - peer_20, 2) if stock_20 is not None and peer_20 is not None else None
    vs_sector_63 = round(stock_63 - peer_63, 2) if stock_63 is not None and peer_63 is not None else None
    if vs_spy_20 is not None or vs_spy_63 is not None:
        score = 55 + (vs_spy_20 or 0) * 1.5 + (vs_spy_63 or 0)
        label = _relative_window_label(vs_spy_20, vs_spy_63, "SPY")
        bullets = [
            f"SPY comparison available from local cache.",
            f"20-day relative return vs SPY: {_signed_pct(vs_spy_20)}.",
            f"63-day relative return vs SPY: {_signed_pct(vs_spy_63)}.",
        ]
        return {
            "label": label,
            "score": round(max(0, min(100, score)), 2),
            "source": "spy_cache",
            "vs_spy_20d": vs_spy_20,
            "vs_spy_63d": vs_spy_63,
            "vs_sector_20d": vs_sector_20,
            "vs_sector_63d": vs_sector_63,
            "bullets": bullets,
        }
    if vs_sector_20 is not None or vs_sector_63 is not None:
        score = 55 + (vs_sector_20 or 0) * 1.5 + (vs_sector_63 or 0)
        label = _relative_window_label(vs_sector_20, vs_sector_63, "peer group")
        bullets = [
            "SPY/sector ETF cache is unavailable; using Core 50 sector peer median.",
            f"20-day relative return vs sector peers: {_signed_pct(vs_sector_20)}.",
            f"63-day relative return vs sector peers: {_signed_pct(vs_sector_63)}.",
        ]
        return {
            "label": label,
            "score": round(max(0, min(100, score)), 2),
            "source": "core50_sector_peer_median",
            "vs_spy_20d": None,
            "vs_spy_63d": None,
            "vs_sector_20d": vs_sector_20,
            "vs_sector_63d": vs_sector_63,
            "bullets": bullets,
        }
    return {
        "label": "Benchmark unavailable",
        "score": 44,
        "source": "benchmark_unavailable",
        "vs_spy_20d": None,
        "vs_spy_63d": None,
        "vs_sector_20d": None,
        "vs_sector_63d": None,
        "benchmark_missing_reason": "SPY, sector ETF, and sector peer benchmark histories are missing from saved local data.",
        "bullets": [
            "SPY and sector benchmark cache are missing.",
            "Core 50 sector peer fallback was unavailable.",
            "Pick score was penalized.",
        ],
    }


def _relative_window_label(value20: float | None, value63: float | None, benchmark: str) -> str:
    if value20 is not None and value63 is not None:
        if value20 < -2 and value63 > 2:
            return f"Mixed, longer-term outperforming {benchmark}"
        if value20 > 2 and value63 > 2:
            return f"Outperforming {benchmark}"
        if value20 < -2 and value63 < -2:
            return "Lagging"
        if value20 > 2 or value63 > 2:
            return f"Mixed, selectively outperforming {benchmark}"
        return "Neutral"
    value = value20 if value20 is not None else value63
    if value is None:
        return "Benchmark unavailable"
    if value > 2:
        return f"Outperforming {benchmark}"
    if value < -2:
        return "Lagging"
    return "Neutral"


def _return_pct(history: list[dict[str, Any]], lookback: int) -> float | None:
    if len(history) <= lookback:
        return None
    current = _price(history[-1])
    previous = _price(history[-1 - lookback])
    if current is None or previous in {None, 0}:
        return None
    return round((current - previous) / previous * 100.0, 2)


def _signed_pct(value: Any) -> str:
    number = _number(value)
    return "n/a" if number is None else f"{number:+.2f}%"


def _human_et(value: Any) -> str:
    text = str(value or "")
    if not text:
        return "n/a"
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        local = dt.astimezone(ZoneInfo("America/New_York"))
        return local.strftime("%B %-d, %Y, %-I:%M %p ET")
    except Exception:
        return text


def _history_from_core(core: dict[str, Any]) -> list[dict[str, Any]]:
    cache_path = str((core.get("source_paths") or {}).get("provider_cache") or "")
    if not cache_path:
        return []
    path = resolve_path(cache_path)
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    data = payload.get("data", payload) if isinstance(payload, dict) else {}
    history = data.get("price_history", []) if isinstance(data, dict) and isinstance(data.get("price_history"), list) else []
    return sorted([row for row in history if isinstance(row, dict)], key=lambda row: str(row.get("date", "")))


def _volume_fallback(history: list[dict[str, Any]]) -> dict[str, Any]:
    if len(history) < 21:
        return {"label": "Unknown", "score": None, "used": False}
    latest_volume = _number(history[-1].get("volume"))
    volumes = [_number(row.get("volume")) for row in history[-21:-1]]
    volumes = [value for value in volumes if value is not None and value > 0]
    if latest_volume is None or not volumes:
        return {"label": "Unknown", "score": None, "used": False}
    relative_volume = latest_volume / median(volumes)
    if relative_volume >= 2.0:
        return {"label": "Strong", "score": 90, "used": True}
    if relative_volume >= 1.2:
        return {"label": "Positive", "score": 75, "used": True}
    if relative_volume >= 0.8:
        return {"label": "Mixed", "score": 55, "used": True}
    return {"label": "Weak", "score": 30, "used": True}


def _repair_setup_type(signal: dict[str, Any], technical: dict[str, Any], actionability: str) -> str:
    label = str(technical.get("technical_confirmation_label") or "").lower()
    signal_value = str(signal.get("signal") or "WATCH").upper()
    if signal_value == "SELL_REVIEW":
        return "Risk Review"
    if "overextended" in label or "Pullback" in actionability:
        return "Pullback Setup"
    if "breakout" in label or "Breakout" in actionability:
        return "Breakout Watch"
    if "strong" in label or "positive" in label:
        return "Continuation"
    return "Balanced Setup"


def _repair_thesis(signal: dict[str, Any], technical: dict[str, Any], setup_type: str, actionability: str) -> list[str]:
    bullets: list[str] = []
    if actionability == "Entry Zone Active":
        bullets.append("Price is inside the preferred entry zone.")
    elif "Pullback" in actionability:
        bullets.append("Preferred entry is below current price, so patience improves plan quality.")
    else:
        bullets.append("Setup has a complete local research plan for review.")
    label = technical.get("technical_confirmation_label")
    if label:
        bullets.append(f"Technical context: {label}.")
    else:
        bullets.append("ATR-based plan geometry is available from saved price history.")
    if setup_type:
        bullets.append(f"Setup type: {setup_type}.")
    return bullets


def _repair_caution(actionability: str, benchmark_available: bool) -> list[str]:
    bullets = ["Validate current price before using levels."]
    if "Pullback" in actionability:
        bullets.append("This is not an immediate setup.")
        bullets.append("Targets are measured from the planned entry zone.")
    if not benchmark_available:
        bullets.append("Relative strength uses local fallback data when available.")
    return bullets


def _atr_label(entry_mid: float, invalidation: float, target_2: float, current: float, entry_high: float, atr: float) -> str:
    if atr <= 0:
        return "Unknown"
    risk_atr = (entry_mid - invalidation) / atr
    target_atr = (target_2 - entry_mid) / atr
    if invalidation >= entry_mid:
        return "Invalid Geometry"
    if current > entry_high + 1.5 * atr or (entry_high and (current - entry_high) / entry_high > 0.08):
        return "Current Price Too Far From Entry"
    if risk_atr < 0.75:
        return "Too Tight"
    if risk_atr > 4.0:
        return "Too Wide"
    if target_atr > 5.0:
        return "Target Too Stretched"
    return "Realistic"


def _atr_score(entry_mid: float, invalidation: float, target_2: float, current: float, entry_high: float, atr: float) -> float:
    label = _atr_label(entry_mid, invalidation, target_2, current, entry_high, atr)
    return {
        "Realistic": 82,
        "Current Price Too Far From Entry": 58,
        "Target Too Stretched": 55,
        "Too Tight": 35,
        "Too Wide": 35,
        "Invalid Geometry": 0,
        "Unknown": 0,
    }.get(label, 45)


def _rr_from(reference: float, invalidation: float, target: float) -> float | None:
    risk = reference - invalidation
    if risk <= 0 or target <= reference:
        return None
    return round((target - reference) / risk, 2)


def _rr_label_from_value(value: float | None) -> str:
    if value is None:
        return "Invalid"
    if value >= 2.0:
        return "Attractive"
    if value >= 1.5:
        return "Acceptable"
    if value >= 1.0:
        return "Weak"
    return "Not favorable"


def _price(row: dict[str, Any]) -> float | None:
    return _number(row.get("adjusted_close") if row.get("adjusted_close") is not None else row.get("close"))


def _atr(history: list[dict[str, Any]]) -> float | None:
    if len(history) < 2:
        return None
    ranges: list[float] = []
    previous_close = _price(history[0])
    for row in history[1:]:
        high = _number(row.get("high"))
        low = _number(row.get("low"))
        close = _price(row)
        if high is None or low is None or previous_close is None:
            previous_close = close
            continue
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
        previous_close = close
    return sum(ranges) / len(ranges) if ranges else None


def _by_ticker(rows: Any) -> dict[str, dict[str, Any]]:
    return {str(row.get("ticker") or "").upper(): row for row in rows or [] if isinstance(row, dict) and row.get("ticker")}


def _freshness_by_ticker(payload: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(payload, dict):
        return {}
    rows = payload.get("items") or payload.get("freshness_records") or payload.get("records") or []
    return _by_ticker(rows)


def _load_json(path_value: str, warnings: list[str], errors: list[str]) -> dict[str, Any]:
    path = resolve_path(path_value)
    if not path.exists():
        warnings.append(f"missing optional input: {path_value}")
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"could not load {path_value}: {type(exc).__name__}")
        return {}
    return payload if isinstance(payload, dict) else {}


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _missing_value(value: Any) -> bool:
    return value is None or value == "" or value == "n/a" or (isinstance(value, str) and value.strip().lower() in {"unknown", "none"})


def _list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if value:
        return [str(value)]
    return []


def _directional_signal_score(signal: str) -> float:
    return {
        "STRONG_BUY": 100,
        "BUY": 90,
        "WATCH": 65,
        "NEEDS_REVIEW": 45,
        "SELL_REVIEW": 25,
        "AVOID": 0,
        "DATA_BLOCKED": 0,
    }.get(signal, 55)


def _technical_setup_score(technical: dict[str, Any], plan: dict[str, Any]) -> float:
    if plan.get("atr_check_label") == "Invalid Geometry":
        return 0
    label = str(technical.get("technical_confirmation_label") or "").lower()
    subtype = str(technical.get("technical_confirmation_subtype") or "").lower()
    score = _number(technical.get("technical_composite_score"))
    if score is None:
        score = _number(plan.get("setup_quality_score")) or 45
    if "strong" in label and "clean" in subtype:
        score += 10
    if "overextended" in label:
        score -= 15
    if "deterioration" in label:
        score -= 25
    return max(0, min(100, score))


def _plan_quality_score(plan: dict[str, Any]) -> float:
    if not plan:
        return 25
    if plan.get("plan_validation_status") == "invalid":
        return 0
    score = _number(plan.get("setup_quality_score")) or 55
    if plan.get("plan_status") == "generated":
        score += 10
    atr = str(plan.get("atr_check_label") or "")
    if atr == "Realistic":
        score += 10
    elif atr in {"Too Tight", "Too Wide", "Target Too Stretched"}:
        score -= 10
    elif atr == "Current Price Too Far From Entry":
        score -= 18
    if str(plan.get("entry_zone_rr_label") or "") == "Attractive":
        score += 8
    if str(plan.get("current_price_rr_label") or "") in {"Weak", "Not favorable"}:
        score -= 8
    return max(0, min(100, score))


def _risk_penalty(plan: dict[str, Any], signal: dict[str, Any], technical: dict[str, Any]) -> tuple[float, list[str]]:
    penalty = 0.0
    caveats: list[str] = []
    risks = list(signal.get("risk_flags") or []) + list(plan.get("main_risk_bullets") or []) + list(technical.get("top_negative_technical_factors") or [])
    for risk in risks:
        text = str(risk).lower()
        if "partial" in text:
            penalty += 3
            caveats.append("Partial data warning remains.")
        elif "overextended" in text or "stretched" in text:
            penalty += 6
            caveats.append("Technical overextension risk is present.")
        elif "negative_free_cash_flow" in text or "cash flow" in text:
            penalty += 8
            caveats.append("Cash-flow risk needs review.")
        elif "debt" in text:
            penalty += 6
            caveats.append("Debt risk needs review.")
    status = str(plan.get("plan_actionability_label") or plan.get("plan_status_detail") or "")
    if status == "Wait for Deep Pullback":
        penalty += 8
        caveats.append("This is a waiting plan, not an immediate setup.")
    if not plan:
        penalty += 20
    return penalty, _dedupe(caveats)


def _selection_reason(core: dict[str, Any], plan: dict[str, Any], signal: dict[str, Any], technical: dict[str, Any], has_plan: bool) -> list[str]:
    reason = [f"Core 50 score: {_fmt(core.get('core_watchlist_score'))}."]
    if signal.get("signal"):
        reason.append(f"Directional signal: {_signal_display(signal.get('signal'))}.")
    if technical.get("technical_confirmation_label"):
        reason.append(f"Technical readout: {technical.get('technical_confirmation_label')}.")
    if has_plan:
        reason.append(f"Plan quality: {plan.get('atr_check_label') or 'Unknown'} ATR check with {plan.get('entry_zone_rr_label') or 'unknown'} entry-zone R/R.")
    else:
        reason.append("Selected from Core 50 liquidity and quality inputs; full research-plan levels are pending.")
    return reason[:4]


def _signal_display(signal: Any) -> str:
    value = str(signal or "Watch").replace("_", " ").strip().lower()
    return value.title() if value else "Watch"


def _entry_zone(plan: dict[str, Any]) -> str | None:
    low = _number(plan.get("ideal_entry_low"))
    high = _number(plan.get("ideal_entry_high"))
    if low is None or high is None:
        return None
    return f"{_money(low)} - {_money(high)}"


def _rr_label(plan: dict[str, Any]) -> str | None:
    rr = _number(plan.get("reward_risk_target_2"))
    if rr is None:
        return None
    return f"{rr:.2f}R"


def _rr(value: Any) -> str:
    number = _number(value)
    if number is None:
        return "n/a"
    return f"{number:.2f}R"


def _volume_label(score: float | None) -> str:
    if score is None:
        return "Unknown"
    if score >= 80:
        return "Strong"
    if score >= 60:
        return "Positive"
    if score >= 40:
        return "Mixed"
    return "Weak"


def _sector_from_plan(plan: dict[str, Any]) -> str:
    thesis = " ".join(str(item) for item in plan.get("thesis_bullets") or [])
    if " context is active" in thesis:
        return thesis.split(" context is active", 1)[0].split(".")[-1].strip()
    return "Unknown"


def _dedupe(values: list[str]) -> list[str]:
    seen = set()
    out = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    return out


def _fmt(value: Any) -> str:
    number = _number(value)
    return "n/a" if number is None else f"{number:.1f}"


def _money(value: Any) -> str:
    number = _number(value)
    return "n/a" if number is None else f"${number:.2f}"


def _previous_top5_tickers(output_dir: str | Path) -> list[str]:
    directory = resolve_path(str(output_dir))
    latest = directory / "latest_sp500_top5.json"
    prior = directory / "prior_session_sp500_top5.json"
    payload = _read_json(latest)
    current_session = _payload_session(payload)
    from .nightly_bootstrap import trading_session_date

    session = trading_session_date()
    if payload and current_session == session and prior.exists():
        payload = _read_json(prior)
    elif payload and current_session and current_session != session:
        prior.write_text(json.dumps(payload), encoding="utf-8")
    rows = payload.get("top5") if isinstance(payload, dict) else []
    return [str(item.get("ticker") or "").upper() for item in rows or [] if isinstance(item, dict) and item.get("ticker")]


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _payload_session(payload: dict[str, Any]) -> str | None:
    stamp = str(payload.get("generated_at") or "")
    if not stamp:
        return None
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return stamp[:10] if len(stamp) >= 10 else None


def _utc_now() -> str:
    from ..replay_clock import utc_now

    return utc_now().replace(microsecond=0).isoformat().replace("+00:00", "Z")
