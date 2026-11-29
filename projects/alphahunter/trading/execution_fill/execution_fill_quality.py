"""Quality checks for execution fill artifacts."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.nightly.sentiment.sentiment_quality import execution_sentiment_failures


def quality_payload(payload: dict[str, Any]) -> dict[str, Any]:
    failures: list[str] = []
    warnings: list[str] = list(payload.get("warnings", []))
    request = payload.get("request") if isinstance(payload.get("request"), dict) else {}
    tickets = payload.get("tickets", [])
    evidence = payload.get("evidence", [])
    built = int(payload.get("execution_built_count") or 0)
    requested = int(payload.get("execution_requested_count") or 0)
    search_status = str(payload.get("search_terminal_status") or payload.get("terminal_status") or "")
    if any(ticket for ticket in tickets if not isinstance(ticket, dict)):
        failures.append("ticket_payload_invalid")
    if len(evidence) < int(payload.get("candidates_attempted") or 0):
        failures.append("missing_execution_evidence")
    if search_status == "partially_filled_not_allowed":
        failures.append("partial_release_status_used_as_search_terminal_status")
    if built < requested and not search_status:
        failures.append("missing_search_terminal_status_for_underfill")
    if built < requested and search_status == "partially_filled_not_allowed":
        failures.append("underfill_search_status_masked_by_partial_batch")
    producers = payload.get("candidate_producers", [])
    if built < requested and not producers:
        failures.append("underfill_missing_candidate_producer_table")
    if built < requested and int(payload.get("candidates_attempted") or 0) < int(payload.get("max_total_candidates") or 0):
        remaining = int(payload.get("execution_candidate_seeds_remaining_estimate") or 0)
        if remaining > 0 and search_status not in {"filled", "hard_timeout_reached", "max_candidates_reached"}:
            failures.append("search_stopped_with_available_candidate_producer_seeds")
    if request.get("selection_mode") == "live-first":
        pools = payload.get("pools_scanned", [])
        if "current_email_section" in pools:
            prior = [pool for pool in pools[: pools.index("current_email_section")] if pool not in {"current_email_section"}]
            if not prior:
                failures.append("current_email_section_used_before_live_pools")
            warnings.append("current_email_section_used_in_live_first")
        producer_names = [str(item.get("producer_name") or "") for item in producers if isinstance(item, dict)]
        expanded = [name for name in producer_names if name.endswith("_expanded") or "expanded" in name]
        if built < requested and not expanded:
            failures.append("live_first_underfill_missing_expanded_producers")
    if int(payload.get("execution_ticket_count") or 0) < int(payload.get("execution_requested_count") or 0):
        warnings.append("execution_underfilled")
    if request.get("production_place_allowed"):
        failures.append("production_place_allowed_true")
    if request.get("live_place_allowed"):
        failures.append("live_place_allowed_true")
    failures.extend(execution_sentiment_failures(payload))
    return {
        "status": "failed" if failures else "passed_with_warnings" if warnings else "passed",
        "failures": failures,
        "warnings": warnings,
        "execution_requested_count": payload.get("execution_requested_count"),
        "execution_ticket_count": payload.get("execution_ticket_count"),
        "terminal_status": payload.get("terminal_status"),
        "search_terminal_status": payload.get("search_terminal_status"),
        "placement_release_status": payload.get("placement_release_status"),
    }
