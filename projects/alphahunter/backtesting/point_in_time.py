"""Point-in-time filters to prevent lookahead bias."""

from __future__ import annotations

from typing import Any


def _date(value: str | None) -> str:
    return value or ""


def _records_from_latest_snapshot(snapshot_records: list[dict[str, Any]], rebalance_date: str) -> list[dict[str, Any]]:
    snapshot = find_latest_snapshot_before_date(snapshot_records, rebalance_date)
    if not snapshot:
        return []
    return [record.copy() for record in snapshot.get("records", [])]


def find_latest_snapshot_before_date(records: list[dict[str, Any]], rebalance_date: str) -> dict[str, Any] | None:
    available = [
        record
        for record in records
        if _date(record.get("available_at")) <= rebalance_date
        and _date(record.get("snapshot_date", record.get("generated_at"))) <= rebalance_date
    ]
    if not available:
        return None
    return sorted(available, key=lambda item: (item.get("available_at", ""), item.get("snapshot_date", "")))[-1]


def filter_available_universe(snapshot_records: list[dict[str, Any]], rebalance_date: str) -> list[dict[str, Any]]:
    return _records_from_latest_snapshot(snapshot_records, rebalance_date)


def filter_available_signals(signal_records: list[dict[str, Any]], rebalance_date: str) -> list[dict[str, Any]]:
    snapshot_records = _records_from_latest_snapshot(signal_records, rebalance_date)
    return [
        record
        for record in snapshot_records
        if _date(record.get("available_at")) <= rebalance_date
        and _date(record.get("generated_at")) <= rebalance_date
    ]


def filter_available_scores(score_records: list[dict[str, Any]], rebalance_date: str) -> list[dict[str, Any]]:
    snapshot_records = _records_from_latest_snapshot(score_records, rebalance_date)
    return [
        record
        for record in snapshot_records
        if _date(record.get("available_at")) <= rebalance_date
        and _date(record.get("generated_at")) <= rebalance_date
    ]


def assert_no_future_selection_data(selection_inputs: list[dict[str, Any]], rebalance_date: str) -> list[str]:
    errors = []
    for record in selection_inputs:
        ticker = record.get("ticker", "UNKNOWN")
        if record.get("available_at") and record["available_at"] > rebalance_date:
            errors.append(f"{ticker} available_at is after rebalance date {rebalance_date}")
        if record.get("generated_at") and record["generated_at"] > rebalance_date:
            errors.append(f"{ticker} generated_at is after rebalance date {rebalance_date}")
    return errors
