"""Shared execution candidate fill engine."""

from __future__ import annotations

import time
from typing import Any, Callable

from projects.alphahunter.broker.broker_audit import write_audit_event
from projects.alphahunter.broker.broker_errors import BrokerOrderError
from projects.alphahunter.analysis.semantics import attach_row_decision_semantics, structural_only_blocks_execution
from projects.alphahunter.nightly.sentiment import SentimentRuntime, sentiment_config_from_runtime, sentiment_enabled_for_execution_mode
from projects.alphahunter.trading.sandbox_paper_ledger import compute_positions

from .execution_candidate_producers import DEFAULT_BATCH_SIZE, ExecutionCandidateProducer, build_default_candidate_producers
from .execution_evidence import evidence_from_candidate, mark_skipped, mark_tradeable
from .execution_fill_diagnostics import write_execution_fill_outputs
from .execution_fill_types import ExecutionCandidateEvidence, ExecutionFillRequest, ExecutionFillResult
from .execution_rejection import rejection_record


QuoteValidator = Callable[[list[dict[str, Any]], dict[str, Any]], None]
NewsValidator = Callable[[list[dict[str, Any]], dict[str, Any]], None]
TicketBuilder = Callable[[dict[str, Any], str, str, int, str], Any]


def run_execution_fill(
    request: ExecutionFillRequest,
    candidates: list[dict[str, Any]],
    *,
    automation_config: dict[str, Any] | None = None,
    quote_validator: QuoteValidator | None = None,
    news_validator: NewsValidator | None = None,
    ticket_builder: TicketBuilder | None = None,
    account_id_key_source: str = "unresolved",
    write_outputs: bool = True,
    producers: list[ExecutionCandidateProducer] | None = None,
    broker_client: Any | None = None,
    account_id_key: str | None = None,
) -> ExecutionFillResult:
    """Build execution-eligible tickets from candidate pools without weakening gates."""

    started = time.monotonic()
    config = dict(automation_config or {})
    mode = request.mode_value()
    config.setdefault("_market_sentiment", bool(request.market_sentiment_enabled))
    config.setdefault("_sector_sentiment", bool(request.sector_sentiment_enabled))
    config.setdefault("_sentiment_risk_mode", request.sentiment_risk_mode)
    if request.require_fresh_sentiment:
        if mode in {"sandbox_preview", "sandbox_place", "finnhub_paper"}:
            config["_require_fresh_sentiment_for_sandbox"] = True
        elif mode == "production_preview":
            config.setdefault("sentiment", {})["fresh_sentiment_data_required_for_production_preview"] = True
    if request.unknown_sentiment_blocks:
        if mode in {"sandbox_preview", "sandbox_place", "finnhub_paper"}:
            config.setdefault("sentiment", {})["unknown_sentiment_blocks_sandbox"] = True
        elif mode == "production_preview":
            config.setdefault("sentiment", {})["unknown_sentiment_blocks_production_preview"] = True
    warnings = list(request.warnings)
    errors = list(request.errors)
    write_audit_event(
        "execution_fill_started",
        environment=request.broker_environment,
        status="started",
        details={"run_id": request.run_id, "profile": request.profile_name, "execution_mode": mode, "target_ticket_count": request.target_ticket_count},
    )
    if request.require_broker_preflight and request.preflight_errors:
        result = ExecutionFillResult(
            request=request,
            terminal_status="broker_preflight_failed",
            search_terminal_status="broker_preflight_failed",
            placement_release_status="blocked_preflight",
            warnings=warnings,
            errors=errors + list(request.preflight_errors),
            execution_candidate_attempt_limit=request.max_total_candidates,
            allow_partial_execution_batch=bool(request.allow_partial_execution_batch),
        )
        if write_outputs:
            write_execution_fill_outputs(result)
        return result

    if ticket_builder is None:
        raise BrokerOrderError("Execution fill requires a ticket builder.")

    selected_sections = set(request.selected_section_groups) if request.selected_section_groups else None
    active_producers = producers or build_default_candidate_producers(
        candidates,
        selection_mode=request.selection_mode,
        selected_sections=selected_sections,
        allow_unscored_fallback_pools=bool(request.allow_unscored_fallback_pools),
    )
    sentiment_config = sentiment_config_from_runtime(config)
    sentiment_runtime = (
        SentimentRuntime(run_id=request.run_id, config=sentiment_config)
        if sentiment_enabled_for_execution_mode(mode, sentiment_config) and (request.market_sentiment_enabled or request.sector_sentiment_enabled)
        else None
    )
    sentiment_rows: list[dict[str, Any]] = []
    open_positions = _open_position_map(request) if request.exclude_existing_holdings else {}
    open_order_tickers = _open_order_ticker_set(request, broker_client=broker_client, account_id_key=account_id_key) if request.exclude_open_orders else set()
    evidence: list[ExecutionCandidateEvidence] = []
    rejections: list[dict[str, Any]] = []
    skipped_existing: list[dict[str, Any]] = []
    built_tickets: list[Any] = []
    selected_pools: list[str] = []
    candidates_attempted = 0
    candidate_seeds_loaded = 0
    validation_attempts = 0
    duplicate_seed_skips = 0
    duplicate_ticket_skips = 0
    built_tickers: set[str] = set()
    seen_tickers: set[str] = set()
    pools_scanned: list[str] = []
    stopped_by_timeout = False
    stopped_by_limit = False

    target = max(0, int(request.target_ticket_count))
    attempt_limit = int(request.max_total_candidates or 0)
    for producer in active_producers:
        if len(built_tickets) >= target:
            break
        if _timeout_reached(started, request.max_runtime_seconds):
            stopped_by_timeout = True
            break
        if attempt_limit > 0 and candidates_attempted >= attempt_limit:
            stopped_by_limit = True
            break
        while producer.has_more():
            if len(built_tickets) >= target:
                break
            if _timeout_reached(started, request.max_runtime_seconds):
                stopped_by_timeout = True
                break
            batch = producer.next_batch(DEFAULT_BATCH_SIZE)
            candidate_seeds_loaded += len(batch)
            if not batch:
                producer.mark_exhausted("empty_batch")
                break
            for candidate in batch:
                if len(built_tickets) >= target:
                    break
                if _timeout_reached(started, request.max_runtime_seconds):
                    stopped_by_timeout = True
                    break
                if attempt_limit > 0 and candidates_attempted >= attempt_limit:
                    stopped_by_limit = True
                    break
                row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
                ticker = str(row.get("ticker") or "").upper().strip()
                source_pool = str(candidate.get("source_pool") or "unknown")
                producer_name = str(candidate.get("producer_name") or getattr(producer, "name", "") or "unknown")
                if source_pool not in request.source_sections:
                    request.source_sections.append(source_pool)
                if source_pool not in pools_scanned:
                    pools_scanned.append(source_pool)
                if request.exclude_already_tested_tickers and ticker and ticker in seen_tickers:
                    duplicate_seed_skips += 1
                    producer.seeds_rejected_before_validation = getattr(producer, "seeds_rejected_before_validation", 0) + 1
                    ev = evidence_from_candidate(candidate, execution_mode=mode)
                    ev.producer_name = producer_name
                    mark_skipped(ev, "duplicate_same_run_candidate")
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, "duplicate_same_run_candidate"))
                    continue
                if ticker:
                    seen_tickers.add(ticker)
                candidates_attempted += 1
                producer.seeds_attempted = getattr(producer, "seeds_attempted", 0) + 1
                ev = evidence_from_candidate(candidate, execution_mode=mode)
                ev.producer_name = producer_name
                ev.existing_holding_status = "not_held" if request.exclude_existing_holdings else "not_checked"
                excluded = {str(item).upper() for item in request.excluded_tickers if str(item).strip()}
                watchlist = {str(item).upper() for item in request.watchlist_tickers if str(item).strip()}
                if ticker and ticker in excluded:
                    reason = "excluded_ticker"
                    mark_skipped(ev, reason)
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, reason))
                    continue
                if ticker and watchlist and ticker not in watchlist:
                    reason = "outside_custom_watchlist"
                    mark_skipped(ev, reason)
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, reason))
                    continue
                if ticker and ticker in open_positions:
                    position = open_positions[ticker]
                    item = {
                        "ticker": ticker,
                        "source_section": candidate.get("source_section"),
                        "source_pool": candidate.get("source_pool"),
                        "producer_name": producer_name,
                        "reason": "existing_holding_excluded",
                        "existing_quantity": position.get("net_quantity"),
                    }
                    skipped_existing.append(item)
                    ev.existing_holding_status = "excluded"
                    ev.existing_quantity = int(_number(position.get("net_quantity")) or 0)
                    mark_skipped(ev, "existing_holding_excluded")
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, "existing_holding_excluded"))
                    write_audit_event("execution_candidate_existing_holding_excluded", environment=request.broker_environment, status="blocked", details=item)
                    continue
                ev.open_order_status = "not_checked" if not request.exclude_open_orders else "none"
                if ticker and ticker in open_order_tickers:
                    item = {
                        "ticker": ticker,
                        "source_section": candidate.get("source_section"),
                        "source_pool": candidate.get("source_pool"),
                        "producer_name": producer_name,
                        "reason": "open_order_excluded",
                    }
                    ev.open_order_status = "excluded"
                    mark_skipped(ev, "open_order_excluded")
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, "open_order_excluded"))
                    write_audit_event("execution_candidate_open_order_excluded", environment=request.broker_environment, status="blocked", details=item)
                    continue
                if request.strict_live_source_requirement and request.selection_mode == "live-first" and source_pool in {"current_email_section", "latest_artifact_only", "stale_cache"}:
                    reason = "current_email_fallback_not_allowed_as_live_source"
                    mark_skipped(ev, reason)
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, reason))
                    continue
                if ticker in built_tickers:
                    duplicate_ticket_skips += 1
                    reason = "duplicate_same_run_ticket"
                    mark_skipped(ev, reason)
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, reason))
                    continue
                single_candidate = [candidate]
                validation_attempts += 1
                if quote_validator:
                    quote_validator(single_candidate, config)
                    ev = evidence_from_candidate(candidate, execution_mode=mode)
                    ev.producer_name = producer_name
                    ev.existing_holding_status = "not_held" if request.exclude_existing_holdings else "not_checked"
                    _mark_repair_attempt_fields(ev, row)
                if news_validator:
                    before_news = str(row.get("news_gate_status") or "")
                    news_validator(single_candidate, config)
                    ev = evidence_from_candidate(candidate, execution_mode=mode)
                    ev.producer_name = producer_name
                    ev.existing_holding_status = "not_held" if request.exclude_existing_holdings else "not_checked"
                    _mark_repair_attempt_fields(ev, row)
                    _mark_news_refresh_fields(ev, row, before_news)
                if sentiment_runtime is not None:
                    sentiment_runtime.attach(row, execution_mode=mode)
                    sentiment_rows.append(row)
                    ev = evidence_from_candidate(candidate, execution_mode=mode)
                    ev.producer_name = producer_name
                    ev.existing_holding_status = "not_held" if request.exclude_existing_holdings else "not_checked"
                    _mark_repair_attempt_fields(ev, row)
                    if str(row.get("sentiment_gate_status") or "").lower() == "blocked" and mode not in {"live_canary_locked", "live_place_locked", "execution_manifest_only"}:
                        reason = f"sentiment_gate_blocked:{row.get('sentiment_gate_reason') or 'blocked'}"
                        mark_skipped(ev, reason)
                        evidence.append(ev)
                        rejections.append(rejection_record(candidate, reason))
                        write_audit_event(
                            "execution_candidate_rejected",
                            environment=request.broker_environment,
                            status="blocked",
                            details={"run_id": request.run_id, "ticker": ticker, "reason": reason, "source_pool": source_pool, "producer_name": producer_name},
                        )
                        continue
                validation = row.get("ticker_validation_status") if isinstance(row.get("ticker_validation_status"), dict) else {}
                if validation.get("validation_status") == "failed" or row.get("validation_failed"):
                    reason = "ticker_validation_failed"
                    details = validation.get("fatal_errors") or validation.get("first_failed_rule_reason") or row.get("ticker_validation_errors")
                    if details:
                        reason = f"{reason}:{details}"
                    mark_skipped(ev, reason)
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, reason))
                    write_audit_event(
                        "execution_candidate_rejected",
                        environment=request.broker_environment,
                        status="blocked",
                        details={"run_id": request.run_id, "ticker": ticker, "reason": reason, "source_pool": source_pool, "producer_name": producer_name},
                    )
                    continue
                semantics = attach_row_decision_semantics(
                    row,
                    source_workflow=request.profile_name or mode,
                    source_section=str(candidate.get("source_section") or source_pool),
                    primary_timeframe="swing",
                    broker_requested=mode in {"sandbox_preview", "sandbox_place", "finnhub_paper", "production_preview"},
                    config=config,
                )
                _attach_semantics_to_evidence(ev, semantics)
                if mode in {"sandbox_preview", "sandbox_place", "finnhub_paper", "production_preview"} and structural_only_blocks_execution(row) and _candidate_entry_context_active(row):
                    reason = "structural_only_invalidation_blocks_execution"
                    mark_skipped(ev, reason)
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, reason))
                    write_audit_event(
                        "execution_candidate_rejected",
                        environment=request.broker_environment,
                        status="blocked",
                        details={"run_id": request.run_id, "ticker": ticker, "reason": reason, "source_pool": source_pool, "producer_name": producer_name},
                    )
                    continue
                try:
                    ticket = ticket_builder(row, request.run_id, str(candidate.get("source_section") or "unknown"), int(request.quantity), account_id_key_source)
                    built_tickets.append(ticket)
                    built_tickers.add(ticker)
                    selected_pools.append(source_pool)
                    producer.tickets_built = getattr(producer, "tickets_built", 0) + 1
                    mark_tradeable(ev, ticket=ticket)
                    _attach_execution_source(ticket, candidate, ev)
                    evidence.append(ev)
                    write_audit_event(
                        "execution_ticket_built",
                        environment=request.broker_environment,
                        status="succeeded",
                        details={"run_id": request.run_id, "ticker": ticker, "execution_mode": mode, "source_pool": source_pool, "producer_name": producer_name},
                    )
                except Exception as exc:
                    reason = _precise_rejection_reason(row, str(exc) or type(exc).__name__)
                    _mark_repair_attempt_fields(ev, row, reason=reason)
                    _mark_news_refresh_fields(ev, row, str(row.get("news_gate_status") or ""))
                    mark_skipped(ev, reason)
                    evidence.append(ev)
                    rejections.append(rejection_record(candidate, reason))
                    write_audit_event(
                        "execution_candidate_rejected",
                        environment=request.broker_environment,
                        status="blocked",
                        details={"run_id": request.run_id, "ticker": ticker, "reason": reason, "source_pool": source_pool, "producer_name": producer_name},
                    )
            if stopped_by_timeout or stopped_by_limit or len(built_tickets) >= target:
                break
        if stopped_by_timeout or stopped_by_limit:
            break

    producer_stats = [producer.to_stats() for producer in active_producers]
    search_terminal_status = _search_terminal_status(
        request,
        built_tickets,
        stopped_by_timeout=stopped_by_timeout,
        stopped_by_limit=stopped_by_limit,
        producers=active_producers,
    )
    placement_release_status = _placement_release_status(request, built_tickets, search_terminal_status)
    tickets_for_broker = list(built_tickets)
    if placement_release_status in {"blocked_partial_batch", "blocked_preflight", "blocked_live_locked", "blocked_production_place_disabled"}:
        tickets_for_broker = []
    if placement_release_status == "blocked_partial_batch":
        warnings.append("Execution batch underfilled and partial execution is disabled; no tickets released to broker workflow.")
        warnings.append(f"Search stopped with {search_terminal_status}; {len(built_tickets)} of {target} tickets were eligible.")
    if skipped_existing:
        warnings.append("Existing holdings were excluded and replacement search continued.")
    result = ExecutionFillResult(
        request=request,
        terminal_status=search_terminal_status,
        search_terminal_status=search_terminal_status,
        placement_release_status=placement_release_status,
        built_tickets=built_tickets,
        tickets_for_broker=tickets_for_broker,
        evidence=evidence,
        rejections=rejections,
        skipped_existing_holdings=skipped_existing,
        selected_source_pools=selected_pools,
        pools_scanned=pools_scanned,
        candidates_attempted=candidates_attempted,
        candidate_seeds_loaded=candidate_seeds_loaded,
        unique_candidates_attempted=candidates_attempted,
        validation_attempts=validation_attempts,
        duplicate_seed_skips=duplicate_seed_skips,
        duplicate_ticket_skips=duplicate_ticket_skips,
        eligible_tickets_built=len(built_tickets),
        execution_rejections=len(rejections),
        candidate_producers=producer_stats,
        producer_order_used=[getattr(producer, "name", "unknown") for producer in active_producers],
        producers_exhausted_count=len([item for item in producer_stats if item.get("exhausted")]),
        producers_not_started_count=len([item for item in producer_stats if not item.get("started") and not item.get("skipped")]),
        producers_skipped_count=len([item for item in producer_stats if item.get("skipped")]),
        execution_candidate_attempt_limit=request.max_total_candidates,
        execution_candidate_seeds_remaining_estimate=_remaining_seed_estimate(producer_stats),
        budget_exhausted="max_total_candidates" if stopped_by_limit else None,
        place_only_when_requested_count_filled=True,
        allow_partial_execution_batch=bool(request.allow_partial_execution_batch),
        warnings=warnings,
        errors=errors,
    )
    if sentiment_runtime is not None and write_outputs:
        try:
            sentiment_runtime.write_outputs(sentiment_rows)
        except Exception as exc:
            result.warnings.append(f"Sentiment report write failed: {type(exc).__name__}: {exc}")
    if write_outputs:
        write_execution_fill_outputs(result)
    write_audit_event(
        "execution_fill_completed",
        environment=request.broker_environment,
        status=search_terminal_status,
        details={
            "run_id": request.run_id,
            "profile": request.profile_name,
            "requested": request.target_ticket_count,
            "built": len(built_tickets),
            "released_to_broker": len(tickets_for_broker),
            "search_terminal_status": search_terminal_status,
            "placement_release_status": placement_release_status,
        },
    )
    return result


def _open_position_map(request: ExecutionFillRequest) -> dict[str, dict[str, Any]]:
    if request.broker_environment == "finnhub_paper":
        from projects.alphahunter.trading.finnhub_paper_ledger import compute_positions as compute_finnhub_paper_positions

        positions = compute_finnhub_paper_positions()
    elif request.broker_environment == "sandbox":
        positions = compute_positions()
    else:
        return {}
    return {
        str(position.get("ticker") or "").upper(): position
        for position in positions
        if int(_number(position.get("net_quantity")) or 0) > 0
    }


def _open_order_ticker_set(
    request: ExecutionFillRequest,
    *,
    broker_client: Any | None = None,
    account_id_key: str | None = None,
) -> set[str]:
    tickers = {str(item).upper() for item in request.open_order_tickers if str(item).strip()}
    if request.open_orders_loaded or tickers:
        request.open_orders_loaded = True
        request.open_order_tickers = sorted(tickers)
        return tickers
    loaded = _fetch_broker_open_order_tickers(broker_client, account_id_key)
    if loaded is None:
        loaded = _read_cached_open_order_tickers()
    request.open_order_tickers = sorted(loaded)
    request.open_orders_loaded = True
    return set(loaded)


def _fetch_broker_open_order_tickers(broker_client: Any | None, account_id_key: str | None) -> list[str] | None:
    if broker_client is None or not account_id_key:
        return None
    try:
        from projects.alphahunter.trading.broker_account_state import load_account_snapshot, open_order_tickers

        snapshot = load_account_snapshot(broker_client, str(account_id_key))
        return [ticker for ticker in open_order_tickers(snapshot.get("open_orders") or []) if ticker]
    except Exception:
        return None


def _read_cached_open_order_tickers() -> list[str]:
    from pathlib import Path
    import json

    candidates = [
        Path("projects/alphahunter/output/broker/etrade/latest_account_snapshot.json"),
        Path("projects/alphahunter/output/trading/latest_account_snapshot.json"),
        Path("projects/alphahunter/output/trading/sandbox_paper/latest_account_snapshot.json"),
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        orders = payload.get("open_orders") if isinstance(payload, dict) else None
        if not isinstance(orders, list):
            continue
        tickers = []
        for item in orders:
            if isinstance(item, dict):
                ticker = str(item.get("ticker") or item.get("symbol") or "").upper()
            else:
                ticker = str(item or "").upper()
            if ticker:
                tickers.append(ticker)
        return tickers
    return []


def _search_terminal_status(
    request: ExecutionFillRequest,
    built_tickets: list[Any],
    *,
    stopped_by_timeout: bool,
    stopped_by_limit: bool,
    producers: list[ExecutionCandidateProducer],
) -> str:
    target = max(0, int(request.target_ticket_count))
    if stopped_by_timeout:
        return "hard_timeout_reached"
    if len(built_tickets) >= target:
        return "filled"
    if stopped_by_limit:
        return "max_candidates_reached"
    if all((not producer.has_more()) for producer in producers):
        return "exhausted_all_candidate_producers"
    return "internal_error"


def _placement_release_status(request: ExecutionFillRequest, built_tickets: list[Any], search_terminal_status: str) -> str:
    target = max(0, int(request.target_ticket_count))
    mode = request.mode_value()
    if search_terminal_status == "broker_preflight_failed":
        return "blocked_preflight"
    if mode in {"live_canary_locked", "live_place_locked"}:
        return "blocked_live_locked"
    if request.production_place_allowed:
        return "blocked_production_place_disabled"
    if request.preview_only and not request.place_allowed:
        if len(built_tickets) >= target:
            return "not_applicable_preview_only"
        if request.allow_partial_execution_batch and built_tickets and search_terminal_status != "internal_error":
            return "released_partial_batch_by_explicit_override"
        return "blocked_partial_batch" if built_tickets else "not_applicable_preview_only"
    if len(built_tickets) >= target:
        return "released_full_batch"
    if request.allow_partial_execution_batch and built_tickets and search_terminal_status in {"exhausted_all_candidate_producers", "max_candidates_reached", "hard_timeout_reached"}:
        return "released_partial_batch_by_explicit_override"
    return "blocked_partial_batch"


def _attach_execution_source(ticket: Any, candidate: dict[str, Any], evidence: ExecutionCandidateEvidence) -> None:
    additions = {
        "source_pool": candidate.get("source_pool"),
        "selected_source_pool": candidate.get("source_pool"),
        "selected_reason": candidate.get("source_type"),
        "why_tradeable_now": evidence.why_tradeable_now,
        "market_regime_label": evidence.market_regime_label,
        "market_sentiment_score": evidence.market_sentiment_score,
        "market_action": evidence.market_action,
        "sector_name": evidence.sector_name,
        "sector_etf": evidence.sector_etf,
        "sector_regime_label": evidence.sector_regime_label,
        "sector_sentiment_score": evidence.sector_sentiment_score,
        "sector_action": evidence.sector_action,
        "sentiment_boost": evidence.sentiment_boost,
        "sentiment_penalty": evidence.sentiment_penalty,
        "sentiment_gate_status": evidence.sentiment_gate_status,
        "sentiment_gate_reason": evidence.sentiment_gate_reason,
        "sentiment_check_attempted": evidence.sentiment_check_attempted,
        "sentiment_evidence_required": evidence.sentiment_evidence_required,
        "sentiment_evidence_available": evidence.sentiment_evidence_available,
        "fresh_sentiment_data_available": evidence.fresh_sentiment_data_available,
        "trend_view": evidence.trend_view,
        "trade_action": evidence.trade_action,
        "execution_readiness": evidence.execution_readiness,
        "primary_timeframe": evidence.primary_timeframe,
        "stop_framework": evidence.stop_framework,
        "reward_risk_framework": evidence.reward_risk_framework,
        "event_reaction": evidence.event_reaction,
        "news_reaction_state": evidence.news_reaction_state,
        "volatility_profile": evidence.volatility_profile,
        "precision_policy": evidence.precision_policy,
        "decision_semantics": evidence.decision_semantics,
    }
    if hasattr(ticket, "__dict__"):
        for key, value in additions.items():
            try:
                setattr(ticket, key, value)
            except Exception:
                pass


def _attach_semantics_to_evidence(evidence: ExecutionCandidateEvidence, semantics: dict[str, Any]) -> None:
    evidence.decision_semantics = semantics
    evidence.trend_view = semantics.get("trend_view")
    evidence.trade_action = semantics.get("trade_action")
    evidence.execution_readiness = semantics.get("execution_readiness")
    evidence.primary_timeframe = semantics.get("primary_timeframe")
    evidence.stop_framework = semantics.get("stop_framework", {})
    evidence.reward_risk_framework = semantics.get("reward_risk_framework", {})
    evidence.event_reaction = semantics.get("event_reaction", {})
    evidence.news_reaction_state = semantics.get("news_reaction_state")
    evidence.volatility_profile = semantics.get("volatility_profile", {})
    evidence.precision_policy = semantics.get("precision_policy", {})
    if semantics.get("reason_summary"):
        evidence.warnings.append(str(semantics.get("reason_summary")))


def _timeout_reached(started: float, max_runtime_seconds: int | None) -> bool:
    return bool(max_runtime_seconds and max_runtime_seconds > 0 and (time.monotonic() - started) >= max_runtime_seconds)


def _mark_repair_attempt_fields(evidence: ExecutionCandidateEvidence, row: dict[str, Any], *, reason: str | None = None) -> None:
    repair_status = str(row.get("plan_repair_status") or "").lower()
    missing_plan = _missing_plan_reason(reason or "") or _missing_plan_row(row)
    if repair_status or missing_plan:
        row["repair_attempted"] = True
        evidence.repair_attempted = True
        row["ohlcv_refresh_attempted"] = bool(row.get("ohlcv_refresh_attempted") or row.get("requires_setup_rebuild") or missing_plan)
        row["technical_rebuild_attempted"] = bool(row.get("technical_rebuild_attempted") or row.get("requires_setup_rebuild") or missing_plan)
        evidence.ohlcv_refresh_attempted = bool(row.get("ohlcv_refresh_attempted"))
        evidence.technical_rebuild_attempted = bool(row.get("technical_rebuild_attempted"))
        evidence.repair_succeeded = repair_status in {"repaired", "reanchored", "passed", "succeeded"}
        row["repair_succeeded"] = evidence.repair_succeeded
        if not evidence.repair_succeeded:
            row["repair_failure_reason"] = str(row.get("plan_repair_reason") or reason or repair_status or "missing_plan_levels")
            evidence.repair_failure_reason = str(row.get("repair_failure_reason") or "")


def _mark_news_refresh_fields(evidence: ExecutionCandidateEvidence, row: dict[str, Any], before_news: str) -> None:
    before = str(before_news or "").lower()
    after = str(row.get("news_gate_status") or "").lower()
    stale_or_missing = before in {"", "stale", "unavailable"}
    if stale_or_missing or row.get("news_refresh_attempted"):
        evidence.news_refresh_attempted = True
        evidence.news_refresh_succeeded = after not in {"", "stale", "unavailable"}
        if not evidence.news_refresh_succeeded:
            evidence.news_refresh_failure_reason = str(row.get("news_gate_reason") or row.get("news_provider_status") or "news_refresh_unavailable")


def _precise_rejection_reason(row: dict[str, Any], reason: str) -> str:
    parts = [part.strip() for part in str(reason or "").split(";") if part.strip()]
    if not parts:
        return reason
    enriched: list[str] = []
    for part in parts:
        if part in {"not_active_entry_status", "entry_timing_not_acceptable"}:
            precise = _entry_precision_reason(row, part)
            if precise not in enriched:
                enriched.append(precise)
            continue
        enriched.append(part)
    return "; ".join(enriched)


def _entry_precision_reason(row: dict[str, Any], fallback: str) -> str:
    current = _number(row.get("current_price") or row.get("final_quote_price"))
    low = _number(row.get("ideal_entry_low") or row.get("entry_low"))
    high = _number(row.get("ideal_entry_high") or row.get("entry_high"))
    status = str(row.get("readiness_after_refresh") or row.get("readiness_badge") or row.get("plan_status") or "").lower()
    if current is not None and high is not None and current > high:
        return "price_above_entry_zone_wait_for_pullback"
    if current is not None and low is not None and current < low:
        return "price_below_entry_zone"
    if "breakout" in status and "active" not in status:
        return "breakout_not_active"
    if "retest" in status and "active" not in status:
        return "retest_not_active"
    if fallback == "entry_timing_not_acceptable":
        return "entry_timing_outside_zone"
    return "entry_status_not_active"


def _candidate_entry_context_active(row: dict[str, Any]) -> bool:
    current = _number(row.get("current_price") or row.get("final_quote_price"))
    low = _number(row.get("ideal_entry_low") or row.get("entry_low"))
    high = _number(row.get("ideal_entry_high") or row.get("entry_high"))
    status = str(row.get("readiness_after_refresh") or row.get("readiness_badge") or row.get("plan_status") or row.get("trade_action") or "").lower()
    if current is not None and low is not None and high is not None:
        return low <= current <= high
    return any(token in status for token in ["entry zone active", "breakout active", "support entry active", "retest entry active", "entry ready"])


def _missing_plan_reason(reason: str) -> bool:
    tokens = {"missing_entry_zone", "missing_target_1", "missing_target_2", "missing_invalidation", "plan_repair_needed", "missing_required_plan_levels_for_sandbox_paper_ticket"}
    normalized = str(reason or "").lower().replace(" ", "_")
    return any(token in normalized for token in tokens)


def _missing_plan_row(row: dict[str, Any]) -> bool:
    return not all(
        row.get(key) is not None and str(row.get(key)).strip() != ""
        for key in ("current_price", "target_1", "target_2")
    ) or not (row.get("ideal_entry_low") or row.get("entry_low") or row.get("entry_zone"))


def _remaining_seed_estimate(producer_stats: list[dict[str, Any]]) -> int:
    remaining = 0
    for item in producer_stats:
        try:
            remaining += max(0, int(item.get("seeds_available") or 0) - int(item.get("seeds_loaded") or 0))
        except (TypeError, ValueError):
            continue
    return remaining


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
