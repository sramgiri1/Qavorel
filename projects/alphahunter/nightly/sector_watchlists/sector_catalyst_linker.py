"""Link local catalyst records to sector watchlist candidates."""

from __future__ import annotations

from typing import Any


def catalysts_by_ticker(payload: Any) -> dict[str, list[dict[str, Any]]]:
    rows = payload.get("catalysts", payload if isinstance(payload, list) else []) if isinstance(payload, dict) else payload
    output: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(rows, list):
        return output
    for item in rows:
        if isinstance(item, dict) and item.get("ticker"):
            output.setdefault(str(item["ticker"]).upper(), []).append(item)
    for ticker, items in output.items():
        items.sort(key=lambda item: (item.get("materiality_score") or 0, abs(item.get("catalyst_score_impact") or 0) + abs(item.get("risk_score_impact") or 0)), reverse=True)
    return output


def top_catalyst_summary(items: list[dict[str, Any]]) -> str:
    if not items:
        return ""
    top = items[0]
    category = str(top.get("category") or "catalyst")
    title = str(top.get("title") or "").strip()
    return f"{category}: {title}" if title else category

