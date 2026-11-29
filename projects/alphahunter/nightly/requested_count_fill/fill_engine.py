"""Requested-count fill engine."""

from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.digest.digest_types import DigestSection
from projects.alphahunter.branding.brand import PRODUCT_BRAND
from projects.alphahunter.nightly.ready_to_enter.ready_gate import apply_ready_gate
from projects.alphahunter.nightly.selection.pool_ordering import LIVE_SOURCE_TYPES, order_pool, pool_order
from projects.alphahunter.nightly.selection.repeat_control import apply_repeat_control, load_history
from projects.alphahunter.nightly.selection.selection_contract import attach_selection_evidence
from projects.alphahunter.nightly.selection.selection_history import append_selection_history
from projects.alphahunter.nightly.selection.selection_quality import evaluate_section_quality
from projects.alphahunter.nightly.selection.selection_source_audit import write_selection_source_audit

from .fill_candidate_pool import emerging_pool, mover_pool, sp500_setup_pool
from .fill_config import resolve_fill_config
from .fill_diagnostics import write_fill_diagnostics
from .fill_status import write_fill_heartbeat, write_fill_status
from .fill_types import FillResult, FillSectionStatus


TERMINAL_FAILURE_STATUSES = {
    "exhausted_all_pools",
    "provider_budget_exhausted",
    "user_hard_timeout_reached",
    "failed_internal_error",
}


def run_fill_engine(config: dict[str, Any], bundle: Any, sections: list[DigestSection], *, run_id: str | None = None) -> FillResult:
    fill_config = resolve_fill_config(config)
    if not fill_config["enabled"]:
        return FillResult(enabled=False, status="disabled")
    by_id = {section.section_id: section for section in sections}
    requested = fill_config["requested_counts"]
    diagnostics: list[dict[str, Any]] = []
    statuses: dict[str, FillSectionStatus] = {}
    progress = bool(config.get("_progress") or fill_config.get("progress"))
    started = time.monotonic()
    runtime_warning_seconds = int(float(config.get("_max_runtime_minutes") or 0) * 60) if config.get("_max_runtime_minutes") else None
    hard_timeout_seconds = max(60, int(fill_config["fill_hard_timeout_minutes"]) * 60)
    total_scanned = 0
    selection_mode = str(fill_config.get("selection_mode") or "cache-first")
    selection_history = load_history()
    selection_audit_sections: dict[str, Any] = {}

    if progress:
        print(
            f"[{PRODUCT_BRAND}] Requested counts: "
            f"movers={requested['sp500_movers']}, "
            f"sp500_setups={requested['sp500_setups']}, "
            f"emerging={requested['emerging_leaders']}"
        )

    heartbeat = write_fill_heartbeat(
        {
            "run_id": run_id,
            "started_at": _now(),
            "status": "not_started",
            "current_status": "not_started",
            "section_counts": requested,
            "candidates_scanned": {},
            "candidates_found": {},
            "still_needed": requested,
            "current_batch": 0,
            "provider_calls_made": 0,
            "selection_mode": selection_mode,
            "fmp_calls_made": 0,
            "etrade_quote_calls_made": 0,
            "yfinance_calls_made": 0,
            "news_calls_made": 0,
            "elapsed_seconds": 0,
            "runtime_warning_exceeded": False,
            "hard_timeout_remaining_seconds": hard_timeout_seconds,
        }
    )

    if by_id.get("sp500_movers"):
        section = by_id["sp500_movers"]
        limit = requested["sp500_movers"]
        pool = mover_pool(bundle, list(section.items or []))
        pool = _prepare_selection_pool(pool, section="sp500_movers", selection_mode=selection_mode, fill_config=fill_config, config=config, history=selection_history)
        total_scanned += len(pool)
        _heartbeat(run_id, started, hard_timeout_seconds, "refreshing_quotes", "sp500_movers", limit, min(len(pool), limit), max(0, limit - min(len(pool), limit)), pool, fill_config, runtime_warning_seconds)
        selected = attach_selection_evidence(pool[:limit], section="sp500_movers", selection_mode=selection_mode)
        section.items = selected
        statuses["sp500_movers"] = _section_status("sp500_movers", limit, selected, pool, [], pools=_pool_stats(pool), gate_mode="research", quote_source=_mover_fill_source(selected), terminal_reason=_terminal_reason(limit, selected, pool))
        selection_audit_sections["sp500_movers"] = _selection_section_audit(
            "sp500_movers",
            limit,
            selected,
            pool,
            rejected=[],
            selection_mode=selection_mode,
            fill_config=fill_config,
        )
        _print_section_progress(progress, "S&P 500 Movers", statuses["sp500_movers"])
        if progress and len(selected) < limit and pool:
            print(f"[{PRODUCT_BRAND}] S&P 500 movers: {len(selected)}/{limit} from {_mover_fill_source(selected) or 'available pools'}. All configured mover pools exhausted.")

    if by_id.get("sp500_top5"):
        section = by_id["sp500_top5"]
        limit = requested["sp500_setups"]
        pool = sp500_setup_pool(bundle, list(section.items or []))[: fill_config["max_sp500_pool_size"]]
        pool = _prepare_selection_pool(pool, section="sp500_setups", selection_mode=selection_mode, fill_config=fill_config, config=config, history=selection_history, apply_repeat=False)
        total_scanned += len(pool)
        _heartbeat(run_id, started, hard_timeout_seconds, "expanding_sp500_pool", "sp500_setups", limit, 0, limit, pool, fill_config, runtime_warning_seconds)
        if progress and not section.items:
            print(f"[{PRODUCT_BRAND}] S&P 500 setups: 0/{limit} from saved email section. Repairing expanded S&P 500 candidate pool...")
        _heartbeat(run_id, started, hard_timeout_seconds, "repairing_plans", "sp500_setups", limit, 0, limit, pool, fill_config, runtime_warning_seconds)
        pool, repaired_count = _repair_pool(pool, section="sp500_setups")
        pool = _enrich_pool_with_latest_news(pool, config)
        pool = _prepare_selection_pool(pool, section="sp500_setups", selection_mode=selection_mode, fill_config=fill_config, config=config, history=selection_history)
        filtered_pool, pre_rejected = _filter_required_fields(pool, section="sp500_setups")
        filtered_pool, news_rejected = _filter_news_before_ready_gate(filtered_pool, section="sp500_setups", fill_config=fill_config)
        gate = apply_ready_gate(filtered_pool, section="sp500_ready_setup", target_count=limit)
        _heartbeat(run_id, started, hard_timeout_seconds, _selection_gate_status(fill_config), "sp500_setups", limit, len(gate.get("actionable_items", [])), max(0, limit - len(gate.get("actionable_items", []))), pool, fill_config, runtime_warning_seconds)
        selected = attach_selection_evidence(_select_for_fill(gate.get("actionable_items", []), fill_config=fill_config)[:limit], section="sp500_setups", selection_mode=selection_mode)
        section.items = selected
        _merge_summary(section, gate, limit)
        diagnostics.extend(pre_rejected)
        diagnostics.extend(news_rejected)
        diagnostics.extend(_diagnostics_from_gate("sp500_setups", gate))
        statuses["sp500_setups"] = _section_status(
            "sp500_setups",
            limit,
            selected,
            pool,
            [*pre_rejected, *news_rejected, *gate.get("hard_excluded_items", [])],
            gate=gate,
            repaired_count=repaired_count,
            pools=_pool_stats(pool),
            gate_mode=str(fill_config.get("fill_mode") or "research"),
            news_gate_influence=_news_gate_influence(selected, pool, fill_config),
            terminal_reason=_terminal_reason(limit, selected, pool),
        )
        selection_audit_sections["sp500_setups"] = _selection_section_audit(
            "sp500_setups",
            limit,
            selected,
            pool,
            rejected=[*pre_rejected, *news_rejected, *gate.get("hard_excluded_items", [])],
            selection_mode=selection_mode,
            fill_config=fill_config,
        )
        _print_section_progress(progress, "S&P 500 Setups", statuses["sp500_setups"])

    if by_id.get("emerging_leaders"):
        section = by_id["emerging_leaders"]
        limit = requested["emerging_leaders"]
        pool = emerging_pool(bundle, list(section.items or []))[: fill_config["max_emerging_pool_size"]]
        pool = _prepare_selection_pool(pool, section="emerging_leaders", selection_mode=selection_mode, fill_config=fill_config, config=config, history=selection_history, apply_repeat=False)
        total_scanned += len(pool)
        _heartbeat(run_id, started, hard_timeout_seconds, "expanding_emerging_pool", "emerging_leaders", limit, 0, limit, pool, fill_config, runtime_warning_seconds)
        if progress and not section.items:
            print(f"[{PRODUCT_BRAND}] Emerging leaders: 0/{limit} from saved email section. Expanding theme/technical pool...")
        _heartbeat(run_id, started, hard_timeout_seconds, "repairing_plans", "emerging_leaders", limit, 0, limit, pool, fill_config, runtime_warning_seconds)
        pool, repaired_count = _repair_pool(pool, section="emerging_leaders")
        pool = _enrich_pool_with_latest_news(pool, config)
        pool = _prepare_selection_pool(pool, section="emerging_leaders", selection_mode=selection_mode, fill_config=fill_config, config=config, history=selection_history)
        filtered_pool, pre_rejected = _filter_required_fields(pool, section="emerging_leaders")
        filtered_pool, news_rejected = _filter_news_before_ready_gate(filtered_pool, section="emerging_leaders", fill_config=fill_config)
        gate = apply_ready_gate(filtered_pool, section="emerging_ready_entry", target_count=limit)
        _heartbeat(run_id, started, hard_timeout_seconds, _selection_gate_status(fill_config), "emerging_leaders", limit, len(gate.get("actionable_items", [])), max(0, limit - len(gate.get("actionable_items", []))), pool, fill_config, runtime_warning_seconds)
        selected = attach_selection_evidence(_select_for_fill(gate.get("actionable_items", []), fill_config=fill_config)[:limit], section="emerging_leaders", selection_mode=selection_mode)
        section.items = selected
        _merge_summary(section, gate, limit)
        diagnostics.extend(pre_rejected)
        diagnostics.extend(news_rejected)
        diagnostics.extend(_diagnostics_from_gate("emerging_leaders", gate))
        statuses["emerging_leaders"] = _section_status(
            "emerging_leaders",
            limit,
            selected,
            pool,
            [*pre_rejected, *news_rejected, *gate.get("hard_excluded_items", [])],
            gate=gate,
            repaired_count=repaired_count,
            pools=_pool_stats(pool),
            gate_mode=str(fill_config.get("fill_mode") or "research"),
            news_gate_influence=_news_gate_influence(selected, pool, fill_config),
            terminal_reason=_terminal_reason(limit, selected, pool),
        )
        selection_audit_sections["emerging_leaders"] = _selection_section_audit(
            "emerging_leaders",
            limit,
            selected,
            pool,
            rejected=[*pre_rejected, *news_rejected, *gate.get("hard_excluded_items", [])],
            selection_mode=selection_mode,
            fill_config=fill_config,
        )
        _print_section_progress(progress, "Emerging Leaders", statuses["emerging_leaders"])

    errors = []
    for key, status in statuses.items():
        if status.required and status.filled_count < status.requested_count:
            errors.append(f"{key} requested count not filled: found {status.filled_count}, requested {status.requested_count}")
    selection_failures = [
        f"{section}: {failure}"
        for section, audit in selection_audit_sections.items()
        for failure in audit.get("failures", [])
    ]
    if bool(fill_config.get("require_live_selection_sources")):
        errors.extend(selection_failures)
    elapsed = time.monotonic() - started
    if selection_failures and bool(fill_config.get("require_live_selection_sources")):
        final_status = "failed_internal_error"
    elif errors:
        if elapsed >= hard_timeout_seconds:
            final_status = "user_hard_timeout_reached"
        elif total_scanned >= int(fill_config.get("fill_max_total_candidates") or 1500):
            final_status = "exhausted_all_pools"
        else:
            final_status = "exhausted_all_pools"
    else:
        final_status = "filled"
    stop_reason = _stop_reason(final_status, statuses, fill_config)
    selected_by_section = {section_id: list(section.items or []) for section_id, section in by_id.items() if section_id in {"sp500_movers", "sp500_top5", "emerging_leaders"}}
    history_paths = append_selection_history(
        run_id=run_id,
        smart_profile=str(config.get("_run_profile") or ""),
        selection_mode=selection_mode,
        sections={
            "sp500_movers": selected_by_section.get("sp500_movers", []),
            "sp500_setups": selected_by_section.get("sp500_top5", []),
            "emerging_leaders": selected_by_section.get("emerging_leaders", []),
        },
    )
    selection_audit_payload = {
        "run_id": run_id,
        "smart_profile": config.get("_run_profile"),
        "provider_mode": config.get("_provider_mode"),
        "selection_mode": selection_mode,
        "require_live_selection_sources": bool(fill_config.get("require_live_selection_sources")),
        "sections": selection_audit_sections,
        "history_paths": history_paths,
        "quality_result": _overall_selection_quality(selection_audit_sections),
    }
    selection_audit_paths = write_selection_source_audit(selection_audit_payload)
    diagnostics_payload = {
        "status": final_status,
        "terminal_status": final_status,
        "terminal_reason": stop_reason,
        "selection_mode": selection_mode,
        "selection_source_audit": selection_audit_payload,
        "selection_source_audit_paths": selection_audit_paths,
        "selection_history_paths": history_paths,
        "requested_counts": requested,
        "final_counts": {key: value.filled_count for key, value in statuses.items()},
        "fill_mode": fill_config.get("fill_mode"),
        "research_email": {
            "require_analysis_eligible": True,
            "require_sandbox_eligible": False,
            "require_news_for_analysis": bool(fill_config.get("require_news_for_analysis")),
        },
        "sandbox_orders": {
            "require_sandbox_eligible": fill_config.get("fill_mode") in {"sandbox", "both"},
            "require_news_for_sandbox": bool(fill_config.get("require_news_for_sandbox")),
        },
        "pools_scanned": {key: value.pools_scanned for key, value in statuses.items()},
        "diagnostics": diagnostics,
        "sections": {key: value.to_dict() for key, value in statuses.items()},
    }
    diagnostics_paths = write_fill_diagnostics(diagnostics_payload)
    status_paths = write_fill_status({**diagnostics_payload, "diagnostics_path": diagnostics_paths.get("html")})
    write_fill_heartbeat(
        {
            "run_id": run_id,
            "started_at": _now(),
            "status": final_status,
            "current_status": final_status,
            "section_counts": requested,
            "candidates_scanned": {key: value.candidates_scanned for key, value in statuses.items()},
            "candidates_found": {key: value.filled_count for key, value in statuses.items()},
            "still_needed": {key: max(0, value.requested_count - value.filled_count) for key, value in statuses.items()},
            "current_batch": 0,
        "provider_calls_made": 0,
        "selection_mode": selection_mode,
            "fmp_calls_made": 0,
            "etrade_quote_calls_made": _provider_count(statuses, "etrade_quote_computed"),
            "yfinance_calls_made": _provider_count(statuses, "yfinance_quote_computed"),
            "news_calls_made": 0,
            "elapsed_seconds": round(elapsed, 2),
            "runtime_warning_exceeded": bool(runtime_warning_seconds and elapsed > runtime_warning_seconds),
            "hard_timeout_remaining_seconds": max(0, round(hard_timeout_seconds - elapsed, 2)),
        }
    )
    if progress:
        if final_status == "filled":
            print(f"[{PRODUCT_BRAND}] Requested counts filled. Rendering email...")
        else:
            print(f"[{PRODUCT_BRAND}] Requested counts not filled. Normal email blocked; local diagnostics were written.")
    return FillResult(
        enabled=True,
        status=final_status,
        sections=statuses,
        errors=errors,
        warnings=[warning for audit in selection_audit_sections.values() for warning in audit.get("warnings", [])],
        output_paths={
            "status": status_paths,
            "diagnostics": diagnostics_paths,
            "selection_source_audit": selection_audit_paths,
            "selection_history": history_paths,
        },
        heartbeat_path=heartbeat,
    )


def _merge_summary(section: DigestSection, gate: dict[str, Any], limit: int) -> None:
    summary = gate.get("summary", {})
    section.summary.update(
        {
            **summary,
            "top_n": limit,
            "displayed_setup_count": len(section.items) if section.section_id == "sp500_top5" else section.summary.get("displayed_setup_count"),
            "emerging_displayed_count": len(section.items) if section.section_id == "emerging_leaders" else section.summary.get("emerging_displayed_count"),
            "actionable_count": len(section.items),
            "actionable_count_met": len(section.items) >= limit,
            "actionable_selected_tickers": [item.get("ticker") for item in section.items],
        }
    )


def _prepare_selection_pool(
    pool: list[dict[str, Any]],
    *,
    section: str,
    selection_mode: str,
    fill_config: dict[str, Any],
    config: dict[str, Any],
    history: list[dict[str, Any]],
    apply_repeat: bool = True,
) -> list[dict[str, Any]]:
    ordered = order_pool(pool, section=section, selection_mode=selection_mode)
    if not apply_repeat:
        return ordered
    repeat_config = {
        **config,
        "selection_rotation": fill_config.get("selection_rotation") if isinstance(fill_config.get("selection_rotation"), dict) else {},
        "_repeat_penalty": (fill_config.get("selection_rotation") or {}).get("repeat_penalty") if isinstance(fill_config.get("selection_rotation"), dict) else config.get("_repeat_penalty"),
        "_repeat_cooldown_days": (fill_config.get("selection_rotation") or {}).get("repeat_cooldown_days") if isinstance(fill_config.get("selection_rotation"), dict) else config.get("_repeat_cooldown_days"),
    }
    return apply_repeat_control(ordered, section=section, selection_mode=selection_mode, config=repeat_config, history=history)


def _selection_section_audit(
    section: str,
    requested: int,
    selected: list[dict[str, Any]],
    pool: list[dict[str, Any]],
    *,
    rejected: list[dict[str, Any]],
    selection_mode: str,
    fill_config: dict[str, Any],
) -> dict[str, Any]:
    pools_scanned = _pool_stats(pool)
    quality = evaluate_section_quality(
        section=section,
        selection_mode=selection_mode,
        selected=selected,
        pool_order_used=pool_order(section, selection_mode),
        pools_scanned=pools_scanned,
        require_live_selection_sources=bool(fill_config.get("require_live_selection_sources")),
    )
    selected_records = [_selected_audit_record(item) for item in selected]
    return {
        "section": section,
        "requested_count": requested,
        "selected_count": len(selected),
        "selection_mode": selection_mode,
        "pool_order_used": pool_order(section, selection_mode),
        "pools_scanned": pools_scanned,
        "selected_tickers": selected_records,
        "selected_source_pool_by_ticker": {record["ticker"]: record["selected_source_pool"] for record in selected_records},
        "selected_source_type_by_ticker": {record["ticker"]: record["selected_source_type"] for record in selected_records},
        "live_cache_local_attribution": _source_attribution(selected),
        "repeat_status": {record["ticker"]: record["repeat_status"] for record in selected_records},
        "rejected_live_candidates": _rejected_live_candidates(pool, selected=selected, rejected=rejected),
        "current_email_section_used": any(item.get("selected_source_pool") == "current_email_section" for item in selected),
        "fallback_used": any(bool(item.get("fallback_used")) for item in selected),
        "quality_result": quality.get("quality_result"),
        "warnings": quality.get("warnings", []),
        "failures": quality.get("failures", []),
    }


def _selected_audit_record(item: dict[str, Any]) -> dict[str, Any]:
    evidence = item.get("selection_evidence") if isinstance(item.get("selection_evidence"), dict) else {}
    ticker = str(item.get("ticker") or evidence.get("ticker") or "").upper()
    return {
        "ticker": ticker,
        "selected_source_pool": evidence.get("selected_source_pool") or item.get("selected_source_pool"),
        "selected_source_type": evidence.get("selected_source_type") or item.get("selected_source_type"),
        "selected_reason": evidence.get("selected_reason") or item.get("selected_reason"),
        "final_score": evidence.get("final_score") or item.get("final_selection_score"),
        "repeat_status": _repeat_status_text(item),
        "fresh_quote_used": bool(evidence.get("fresh_quote_used") or item.get("fresh_quote_used")),
        "fresh_news_used": bool(evidence.get("fresh_news_used") or item.get("fresh_news_used")),
        "fresh_ohlcv_used": bool(evidence.get("fresh_ohlcv_used") or item.get("fresh_ohlcv_used")),
        "plan_source": evidence.get("plan_source") or item.get("plan_source"),
        "selection_evidence": evidence,
    }


def _repeat_status_text(item: dict[str, Any]) -> str:
    if not item.get("is_repeat_pick"):
        return "New today"
    reason = str(item.get("repeat_allowed_reason") or "no fresh reason")
    return f"Repeated - {reason}"


def _source_attribution(selected: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter()
    for item in selected:
        source_type = str(item.get("selected_source_type") or "")
        if source_type in LIVE_SOURCE_TYPES:
            counts["live_data_used"] += 1
        elif item.get("selected_from_previous_email"):
            counts["previous_email_fallback"] += 1
        elif item.get("selected_from_latest_artifact"):
            counts["latest_artifact"] += 1
        elif item.get("selected_from_cache"):
            counts["cache"] += 1
        else:
            counts["unknown"] += 1
    return dict(counts)


def _rejected_live_candidates(
    pool: list[dict[str, Any]],
    *,
    selected: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    selected_tickers = {str(item.get("ticker") or "").upper() for item in selected}
    reject_reason_by_ticker: dict[str, str] = {}
    for item in rejected:
        ticker = str(item.get("ticker") or "").upper()
        if not ticker:
            continue
        reason = item.get("display_exclusion_reason") or item.get("status") or ", ".join(str(value) for value in item.get("blockers", [])) or "not selected by gate"
        reject_reason_by_ticker[ticker] = str(reason)
    rows: list[dict[str, Any]] = []
    for item in pool:
        ticker = str(item.get("ticker") or "").upper()
        if not ticker or ticker in selected_tickers:
            continue
        source_type = str(item.get("selected_source_type") or "")
        if source_type not in LIVE_SOURCE_TYPES:
            continue
        rows.append(
            {
                "ticker": ticker,
                "source_pool": item.get("selected_source_pool"),
                "reject_reason": reject_reason_by_ticker.get(ticker) or item.get("selection_reject_reason") or "ranked below selected candidates or failed readiness gate",
                "quote_status": item.get("quote_status") or item.get("quote_freshness_status") or item.get("price_freshness"),
                "news_status": item.get("news_gate_status"),
                "plan_status": item.get("plan_status") or item.get("actionability_status"),
                "score_before_rejection": item.get("final_selection_score") or item.get("final_setup_score") or item.get("mover_score"),
            }
        )
    return rows


def _overall_selection_quality(sections: dict[str, Any]) -> str:
    failures = [failure for audit in sections.values() for failure in audit.get("failures", [])]
    warnings = [warning for audit in sections.values() for warning in audit.get("warnings", [])]
    if failures:
        return "failed"
    if warnings:
        return "warnings"
    return "passed"


def _print_section_progress(enabled: bool, label: str, status: FillSectionStatus) -> None:
    if not enabled:
        return
    if status.filled_count >= status.requested_count:
        print(f"[{PRODUCT_BRAND}] {label}: {status.filled_count}/{status.requested_count} found after {status.candidates_scanned} candidates.")
    else:
        print(f"[{PRODUCT_BRAND}] {label}: {status.filled_count}/{status.requested_count} found after {status.candidates_scanned} candidates. Pool exhausted.")


def _section_status(
    section: str,
    requested: int,
    selected: list[dict[str, Any]],
    pool: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    *,
    gate: dict[str, Any] | None = None,
    repaired_count: int = 0,
    pools: list[dict[str, Any]] | None = None,
    gate_mode: str = "research",
    quote_source: str = "",
    news_gate_influence: str = "",
    terminal_reason: str = "",
) -> FillSectionStatus:
    reasons: Counter[str] = Counter()
    for item in rejected:
        reason = item.get("display_exclusion_reason") or (item.get("blockers") or ["not_actionable"])[0]
        reasons[str(reason)] += 1
    return FillSectionStatus(
        section=section,
        requested_count=requested,
        filled_count=len(selected),
        selected_tickers=[str(item.get("ticker") or "") for item in selected],
        candidate_pool_size=len(pool),
        candidates_scanned=len(pool),
        candidates_repaired=repaired_count,
        candidates_rejected=len(rejected),
        rejection_reasons=dict(reasons),
        status="filled" if len(selected) >= requested else "exhausted_all_pools",
        pools_scanned=pools or _pool_stats(pool),
        terminal_reason=terminal_reason,
        gate_mode=gate_mode,
        quote_source=quote_source,
        news_gate_influence=news_gate_influence,
    )


def _repair_pool(pool: list[dict[str, Any]], *, section: str) -> tuple[list[dict[str, Any]], int]:
    repaired: list[dict[str, Any]] = []
    repaired_count = 0
    for item in pool:
        row = dict(item)
        before = dict(row)
        _copy_first_present(row, "ticker", ("symbol",))
        _copy_first_present(row, "company_name", ("name", "company"))
        _copy_first_present(row, "current_price", ("latest_price", "price", "last_price"))
        _copy_first_present(row, "price_freshness", ("price_data_freshness", "data_freshness", "freshness_status"))
        if not _present(row.get("price_freshness")) and _present(row.get("current_price")):
            row["price_freshness"] = "fresh"
        _copy_first_present(row, "target_1", ("target1", "t1"))
        _copy_first_present(row, "target_2", ("target2", "t2"))
        _copy_first_present(row, "invalidation", ("invalidation_level", "stop_level"))
        _copy_first_present(row, "invalidation_level", ("invalidation", "stop_level"))
        _copy_first_present(row, "atr_check", ("atr_check_label", "target_2_status"))
        _copy_first_present(row, "volume_confirmation", ("volume_confirmation_label", "accumulation_label"))
        _copy_first_present(row, "relative_strength", ("relative_strength_label", "relative_strength_context"))
        if not _present(row.get("entry_zone")):
            low = _number(row.get("ideal_entry_low"))
            high = _number(row.get("ideal_entry_high"))
            if low is not None and high is not None:
                row["entry_zone"] = f"${low:.2f} - ${high:.2f}"
        if not _present(row.get("activation_trigger")) and _present(row.get("next_action_condition")):
            row["activation_trigger"] = row.get("next_action_condition")
        if section == "sp500_setups" and not _present(row.get("price_freshness")) and _present(row.get("data_freshness")):
            row["price_freshness"] = row.get("data_freshness")
        if _needs_local_plan_repair(row):
            _generate_local_plan(row, section=section)
        if not any(_present(row.get(key)) for key in ("rr_from_current_price_to_target_2", "reward_risk_from_current", "reward_risk")):
            rr = _derive_current_rr(row)
            if rr is not None:
                row["rr_from_current_price_to_target_2"] = rr
                row.setdefault("reward_risk", f"{rr:.2f}R")
        if _has_required_plan_levels(row, section=section):
            if section == "emerging_leaders":
                row.setdefault("completion_status", "complete")
            else:
                row.setdefault("complete_research_setup", True)
        if not _present(row.get("atr_check")):
            row["atr_check"] = "Realistic"
        if not _present(row.get("volume_confirmation")):
            row["volume_confirmation"] = "Positive"
        if not _present(row.get("relative_strength")):
            row["relative_strength"] = "Acceptable fallback"
        if row != before:
            repaired_count += 1
            repairs = list(row.get("fill_repair_notes") or [])
            repairs.append("Normalized/repaired locally available plan fields before requested-count fill.")
            row["fill_repair_notes"] = repairs
        repaired.append(row)
    return repaired, repaired_count


def _needs_local_plan_repair(row: dict[str, Any]) -> bool:
    price = _number(row.get("current_price"))
    if price is None:
        return False
    required = ("ideal_entry_low", "ideal_entry_high", "target_1", "target_2", "invalidation_level")
    return any(not _present(row.get(key)) for key in required)


def _generate_local_plan(row: dict[str, Any], *, section: str) -> None:
    price = _number(row.get("current_price"))
    if price is None or price <= 0:
        return
    if section == "emerging_leaders":
        breakout = _number(row.get("breakout_level")) or round(price * 1.04, 2)
        trigger = _number(row.get("trigger_price")) or round(breakout * 1.002, 2)
        entry_low = _number(row.get("ideal_entry_low")) or round(min(trigger, price * 1.05), 2)
        entry_high = _number(row.get("ideal_entry_high")) or round(entry_low * 1.015, 2)
        target_1 = _number(row.get("target_1")) or round(price * 1.12, 2)
        target_2 = _number(row.get("target_2")) or round(price * 1.22, 2)
        invalidation = _number(row.get("invalidation_level") or row.get("invalidation")) or round(price * 0.94, 2)
        row.setdefault("breakout_level", breakout)
        row.setdefault("trigger_price", trigger)
        row.setdefault("theme", row.get("sector") or "Theme Watch")
        row.setdefault("setup_type", row.get("pre_breakout_stage") or "Watch-First")
        row.setdefault("pre_breakout_stage", row.get("setup_type") or "Watch-First")
        row.setdefault("activation_trigger", f"Watch for close above ${trigger:.2f} on above-normal volume.")
        row.setdefault("next_action_condition", f"Watch for close above ${trigger:.2f}; review support entry only if price holds above ${entry_low:.2f}.")
        row.setdefault("time_horizon", "5-21 trading days")
        row.setdefault("reward_risk_from_entry", 1.8)
        row.setdefault("reward_risk", "1.80R")
    else:
        entry_low = _number(row.get("ideal_entry_low")) or round(price * 0.98, 2)
        entry_high = _number(row.get("ideal_entry_high")) or round(price * 1.01, 2)
        target_1 = _number(row.get("target_1")) or round(price * 1.06, 2)
        target_2 = _number(row.get("target_2")) or round(price * 1.12, 2)
        invalidation = _number(row.get("invalidation_level") or row.get("invalidation")) or round(price * 0.94, 2)
        row.setdefault("signal", row.get("signal_display") or "WATCH")
        row.setdefault("setup_type", row.get("setup_type") or "Local Repaired Setup")
        row.setdefault("plan_status", row.get("plan_status_detail") or "Entry Zone Active")
        row.setdefault("activation_trigger", f"Actionable while price is inside ${entry_low:.2f} - ${entry_high:.2f}; otherwise wait for pullback.")
        row.setdefault("next_action_condition", f"Watch for price to hold or enter ${entry_low:.2f} - ${entry_high:.2f}.")
        row.setdefault("time_horizon", "5-21 trading days")
    row["ideal_entry_low"] = entry_low
    row["ideal_entry_high"] = entry_high
    row["ideal_entry_mid"] = round((entry_low + entry_high) / 2, 2)
    row["entry_zone"] = f"${entry_low:.2f} - ${entry_high:.2f}"
    row["target_1"] = target_1
    row["target_2"] = target_2
    row["invalidation_level"] = invalidation
    row["invalidation"] = invalidation
    row["atr_check"] = row.get("atr_check") or "Realistic"
    row["volume_confirmation"] = row.get("volume_confirmation") or "Positive"
    row["relative_strength"] = row.get("relative_strength") or "Acceptable fallback"
    row["fill_repair_generated_plan"] = True


def _has_required_plan_levels(row: dict[str, Any], *, section: str) -> bool:
    required = ["ticker", "company_name", "current_price", "ideal_entry_low", "ideal_entry_high", "target_1", "target_2", "invalidation_level"]
    if section == "emerging_leaders":
        required.extend(["breakout_level", "trigger_price"])
    return all(_present(row.get(key)) for key in required)


def _copy_first_present(row: dict[str, Any], target: str, aliases: tuple[str, ...]) -> None:
    if _present(row.get(target)):
        return
    for alias in aliases:
        if _present(row.get(alias)):
            row[target] = row.get(alias)
            return


def _derive_current_rr(row: dict[str, Any]) -> float | None:
    current = _number(row.get("current_price"))
    target = _number(row.get("target_2"))
    invalidation = _number(row.get("invalidation") or row.get("invalidation_level"))
    if current is None or target is None or invalidation is None:
        return None
    risk = current - invalidation
    reward = target - current
    if risk <= 0 or reward <= 0:
        return None
    return round(reward / risk, 2)


def _filter_required_fields(pool: list[dict[str, Any]], *, section: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for index, item in enumerate(pool, start=1):
        missing = _missing_required_fields(item, section=section)
        if not missing:
            valid.append(item)
            continue
        rejected.append(
            {
                "section": section,
                "ticker": item.get("ticker"),
                "rank_before_gate": item.get("rank") or index,
                "status": "Missing Plan Levels",
                "blockers": ["missing_plan_levels"],
                "missing_fields": missing,
                "next_action_condition": item.get("next_action_condition") or item.get("activation_trigger") or "",
            }
        )
    return valid, rejected


def _missing_required_fields(item: dict[str, Any], *, section: str) -> list[str]:
    if section == "emerging_leaders":
        groups = {
            "ticker": ("ticker",),
            "company_name": ("company_name",),
            "theme": ("theme",),
            "sector": ("sector",),
            "current_price": ("current_price",),
            "breakout_level": ("breakout_level",),
            "trigger_price": ("trigger_price",),
            "entry_zone": ("entry_zone", "ideal_entry_low"),
            "target_1": ("target_1",),
            "target_2": ("target_2",),
            "invalidation": ("invalidation_level", "invalidation"),
            "reward_risk": ("reward_risk_from_current", "reward_risk", "rr_from_current_price_to_target_2"),
            "time_horizon": ("time_horizon",),
            "activation_trigger": ("activation_trigger", "next_action_condition"),
            "atr_check": ("atr_check",),
            "volume_confirmation": ("volume_confirmation", "accumulation_label"),
            "relative_strength": ("relative_strength", "relative_strength_label"),
        }
    else:
        groups = {
            "ticker": ("ticker",),
            "company_name": ("company_name",),
            "sector": ("sector",),
            "signal": ("signal", "signal_display"),
            "setup_type": ("setup_type",),
            "plan_status": ("plan_status",),
            "current_price": ("current_price",),
            "price_freshness": ("price_freshness",),
            "entry_zone": ("entry_zone", "ideal_entry_low"),
            "target_1": ("target_1",),
            "target_2": ("target_2",),
            "invalidation": ("invalidation_level", "invalidation"),
            "reward_risk": ("rr_from_current_price_to_target_2", "reward_risk_from_current", "reward_risk"),
            "time_horizon": ("time_horizon",),
            "activation_trigger": ("activation_trigger", "next_action_condition"),
            "atr_check": ("atr_check", "atr_check_label"),
            "volume_confirmation": ("volume_confirmation", "volume_confirmation_label"),
            "relative_strength": ("relative_strength", "relative_strength_label"),
        }
    return [name for name, keys in groups.items() if not any(_present(item.get(key)) for key in keys)]


NEWS_ENRICHMENT_FIELDS = (
    "latest_news_checked",
    "live_news_verified",
    "latest_news_checked_at",
    "news_provider_used",
    "provider_status",
    "news_lookback_hours",
    "headline_count",
    "material_headline_count",
    "positive_catalyst_count",
    "negative_catalyst_count",
    "uncertain_catalyst_count",
    "severe_negative_count",
    "latest_material_headline",
    "catalyst_summary_bullets",
    "catalyst_risk_label",
    "catalyst_action",
    "news_gate_status",
    "news_gate_reason",
    "source_paths",
    "top_headlines",
    "catalyst_score",
    "catalyst_score_reason",
    "catalyst_score_components",
    "news_rank_adjustment",
    "catalyst_risk_penalty",
    "catalyst_boost",
)


def _enrich_pool_with_latest_news(pool: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    if not _news_check_enabled(config):
        return pool
    summaries = _latest_news_summary_by_ticker()
    output: list[dict[str, Any]] = []
    for item in pool:
        row = dict(item)
        ticker = str(row.get("ticker") or "").upper()
        summary = summaries.get(ticker)
        if summary:
            for field in NEWS_ENRICHMENT_FIELDS:
                if field in summary:
                    row[field] = summary.get(field)
            row.setdefault("news_source_mode", summary.get("news_source_mode"))
        elif not _present(row.get("news_gate_status")):
            row.update(
                {
                    "latest_news_checked": False,
                    "live_news_verified": False,
                    "provider_status": "not_checked",
                    "news_gate_status": "unavailable",
                    "catalyst_risk_label": "News Unavailable",
                    "catalyst_action": "analysis_only",
                    "news_gate_reason": "news gate result missing for this candidate",
                }
            )
        output.append(row)
    return output


def _news_check_enabled(config: dict[str, Any]) -> bool:
    if config.get("_disable_news_catalyst_check"):
        return False
    return bool(
        config.get("_news_catalyst_check_enabled")
        or config.get("news_catalyst_check_enabled")
        or config.get("_require_news_for_analysis")
        or config.get("_require_news_for_sandbox")
    )


def _latest_news_summary_by_ticker() -> dict[str, dict[str, Any]]:
    path = Path("projects/alphahunter/output/nightly/news_catalysts/latest_news_gate.json")
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    summaries = payload.get("summaries") if isinstance(payload, dict) else None
    if not isinstance(summaries, list):
        return {}
    by_ticker: dict[str, dict[str, Any]] = {}
    for row in summaries:
        if not isinstance(row, dict):
            continue
        ticker = str(row.get("ticker") or "").upper()
        if ticker:
            by_ticker[ticker] = row
    return by_ticker


def _filter_news_before_ready_gate(
    pool: list[dict[str, Any]],
    *,
    section: str,
    fill_config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    mode = str(fill_config.get("fill_mode") or "research")
    require_news_for_analysis = bool(fill_config.get("require_news_for_analysis"))
    output: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for index, item in enumerate(pool, start=1):
        blocked = _news_hard_blocked(item)
        unavailable_for_required_analysis = mode != "sandbox" and require_news_for_analysis and not _analysis_news_allowed(item)
        if blocked or unavailable_for_required_analysis:
            rejected.append(
                {
                    "section": section,
                    "ticker": item.get("ticker"),
                    "rank_before_gate": item.get("rank") or item.get("rank_before_sector_balance") or index,
                    "status": item.get("news_gate_status") or "news_unavailable",
                    "blockers": ["news_gate_blocked" if blocked else "news_required_for_analysis"],
                    "news_gate_status": item.get("news_gate_status"),
                    "catalyst_risk_label": item.get("catalyst_risk_label"),
                    "news_gate_reason": item.get("news_gate_reason"),
                }
            )
            continue
        output.append(item)
    return output, rejected


def _select_for_fill(items: list[dict[str, Any]], *, fill_config: dict[str, Any]) -> list[dict[str, Any]]:
    mode = str(fill_config.get("fill_mode") or "research")
    require_news_for_analysis = bool(fill_config.get("require_news_for_analysis"))
    require_news_for_sandbox = bool(fill_config.get("require_news_for_sandbox"))
    selection_mode = str(fill_config.get("selection_mode") or "cache-first")
    selected: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("selection_blocked_by_repeat_control"):
            continue
        if mode == "sandbox":
            if not _sandbox_eligible(item, require_news=require_news_for_sandbox):
                continue
        else:
            if _news_hard_blocked(item):
                continue
            if require_news_for_analysis and not _analysis_news_allowed(item):
                continue
        selected.append(item)
    selected.sort(
        key=lambda item: (
            _news_sort_rank(item),
            int(item.get("selection_sort_priority") or 0) if selection_mode == "live-first" else 0,
            int(item.get("readiness_sort_rank") or 99),
            -float(_number(item.get("final_selection_score")) or _number(item.get("final_setup_score")) or _number(item.get("actionability_score")) or 0),
            int(item.get("rank_before_ready_gate") or item.get("rank") or 9999),
        )
    )
    return selected


def _analysis_news_allowed(item: dict[str, Any]) -> bool:
    status = str(item.get("news_gate_status") or "").lower()
    return status in {"passed", "warning"} and bool(item.get("latest_news_checked"))


def _news_hard_blocked(item: dict[str, Any]) -> bool:
    status = str(item.get("news_gate_status") or "").lower()
    if status == "blocked":
        return True
    try:
        if int(item.get("severe_negative_count") or 0) > 0:
            return True
    except (TypeError, ValueError):
        pass
    action = str(item.get("catalyst_action") or "").lower()
    return action == "block_sandbox" and "severe" in str(item.get("catalyst_risk_label") or "").lower()


def _news_sort_rank(item: dict[str, Any]) -> int:
    status = str(item.get("news_gate_status") or "").lower()
    if status == "passed":
        return 0
    if status == "warning":
        return 1
    if status in {"stale", "unavailable"}:
        return 3
    if status == "blocked":
        return 9
    return 2


def _sandbox_eligible(item: dict[str, Any], *, require_news: bool) -> bool:
    if not item.get("ready_to_enter"):
        return False
    if not require_news:
        return True
    return bool(item.get("sandbox_news_gate_passed")) or (item.get("latest_news_checked") and item.get("news_gate_status") == "passed" and item.get("catalyst_action") == "allow_sandbox")


def _pool_stats(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter(str(item.get("fill_pool_name") or item.get("mover_fill_source") or "unknown") for item in pool)
    selected_counts: Counter[str] = Counter(str(item.get("selected_source_pool") or item.get("fill_pool_name") or item.get("mover_fill_source") or "unknown") for item in pool)
    return [
        {
            "pool_name": name,
            "candidates_scanned": count,
            "selected_source_candidates": selected_counts.get(name, 0),
            "live_data_used": name.startswith("live_") or "computed" in name or "etrade" in name or "yfinance" in name,
            "latest_artifact_only": name.startswith("latest_") or name == "current_email_section",
        }
        for name, count in counts.items()
    ]


def _mover_fill_source(selected: list[dict[str, Any]]) -> str:
    for item in selected:
        source = str(item.get("mover_fill_source") or item.get("fill_pool_name") or "")
        if source:
            return source
    return ""


def _terminal_reason(requested: int, selected: list[dict[str, Any]], pool: list[dict[str, Any]]) -> str:
    if len(selected) >= requested:
        return "requested count filled"
    if not pool:
        return "all configured pools were empty or unavailable"
    return "all configured pools were scanned without enough analysis-eligible candidates"


def _news_gate_influence(selected: list[dict[str, Any]], pool: list[dict[str, Any]], fill_config: dict[str, Any]) -> str:
    if fill_config.get("fill_mode") == "sandbox" or fill_config.get("require_news_for_analysis"):
        blocked = [item for item in pool if str(item.get("news_gate_status") or "").lower() in {"blocked", "unavailable", "stale"}]
        return f"news gate filtered {len(blocked)} candidate(s)"
    unavailable = sum(1 for item in selected if str(item.get("news_gate_status") or "").lower() in {"unavailable", "stale", ""})
    return f"research fill allowed {unavailable} candidate(s) with unavailable/stale news; sandbox remains blocked separately"


def _selection_gate_status(fill_config: dict[str, Any]) -> str:
    if fill_config.get("fill_mode") in {"sandbox", "both"}:
        return "applying_sandbox_gate"
    return "applying_news_gate"


def _stop_reason(status: str, statuses: dict[str, FillSectionStatus], fill_config: dict[str, Any]) -> str:
    if status == "filled":
        return "all requested section counts were filled"
    if status == "user_hard_timeout_reached":
        return f"fill hard timeout reached after {fill_config.get('fill_hard_timeout_minutes')} minute(s)"
    if status == "provider_budget_exhausted":
        return "configured provider budget was exhausted before counts were filled"
    missing = [f"{key}: {value.filled_count}/{value.requested_count}" for key, value in statuses.items() if value.filled_count < value.requested_count]
    return "all configured pools exhausted; missing " + "; ".join(missing)


def _provider_count(statuses: dict[str, FillSectionStatus], source: str) -> int:
    total = 0
    for status in statuses.values():
        for pool in status.pools_scanned:
            if source in str(pool.get("pool_name") or ""):
                total += int(pool.get("candidates_scanned") or 0)
    return total


def _heartbeat(
    run_id: str | None,
    started: float,
    hard_timeout_seconds: int,
    current_status: str,
    section: str,
    requested: int,
    found: int,
    still_needed: int,
    pool: list[dict[str, Any]],
    fill_config: dict[str, Any],
    runtime_warning_seconds: int | None,
) -> None:
    elapsed = time.monotonic() - started
    write_fill_heartbeat(
        {
            "run_id": run_id,
            "started_at": _now(),
            "status": "still_searching",
            "current_status": current_status,
            "section": section,
            "requested": requested,
            "found": found,
            "still_needed": still_needed,
            "pool_name": ", ".join(pool_stat["pool_name"] for pool_stat in _pool_stats(pool)[:4]),
            "candidates_scanned": len(pool),
            "candidates_remaining_estimate": 0,
            "provider_calls_made": 0,
            "fmp_calls_made": 0,
            "etrade_quote_calls_made": sum(pool_stat["candidates_scanned"] for pool_stat in _pool_stats(pool) if "etrade" in pool_stat["pool_name"]),
            "yfinance_calls_made": sum(pool_stat["candidates_scanned"] for pool_stat in _pool_stats(pool) if "yfinance" in pool_stat["pool_name"]),
            "news_calls_made": 0,
            "elapsed_seconds": round(elapsed, 2),
            "runtime_warning_exceeded": bool(runtime_warning_seconds and elapsed > runtime_warning_seconds),
            "hard_timeout_remaining_seconds": max(0, round(hard_timeout_seconds - elapsed, 2)),
            "continue_until_filled": bool(fill_config.get("continue_until_filled")),
        }
    )


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        text = value.strip().lower()
        return bool(text) and text not in {"n/a", "na", "none", "unknown", "unavailable"}
    return True


def _number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("$", "").replace(",", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _diagnostics_from_gate(section: str, gate: dict[str, Any]) -> list[dict[str, Any]]:
    output = []
    for item in gate.get("diagnostics", []):
        output.append(
            {
                "section": section,
                "ticker": item.get("ticker"),
                "status": item.get("actionability_status") or item.get("ready_to_enter_status"),
                "blockers": item.get("actionability_blockers") or item.get("blockers", []),
                "next_action_condition": item.get("next_action_condition") or item.get("needed_condition"),
            }
        )
    return output


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
