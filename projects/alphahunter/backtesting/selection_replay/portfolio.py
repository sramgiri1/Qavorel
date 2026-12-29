"""Daily portfolio marks with a 5-name cap and no overlapping capital above 100%."""

from __future__ import annotations

from typing import Any

from .simulate import simulate_trade


MAX_POSITIONS = 5


def run_sleeve(
    *,
    sample_picks: list[dict[str, Any]],
    histories: dict[str, list[dict[str, Any]]],
    sessions: list[str],
    start_value: float,
    end_date: str,
) -> dict[str, Any]:
    picks_by_date = {row["date"]: row.get("plans") or [] for row in sample_picks}
    cash = start_value
    positions: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []
    curve: list[dict[str, Any]] = []
    exposures: list[float] = []
    pending: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for session in sessions:
        # Realize exits due today.
        still_open = []
        for pos in positions:
            if pos["exit_date"] <= session:
                cash += pos["shares"] * pos["exit_price"]
                trades.append(pos["trade"])
            else:
                still_open.append(pos)
        positions = still_open

        # Enter new names from the latest selection, without exceeding 5 names or 100% capital.
        if session in picks_by_date or pending:
            if session in picks_by_date:
                pending = list(picks_by_date[session])
            open_tickers = {pos["ticker"] for pos in positions}
            slots = max(0, MAX_POSITIONS - len(positions))
            equity = cash + _mark_positions(positions, histories, session)
            budget = equity / MAX_POSITIONS if MAX_POSITIONS else 0.0
            entered = []
            for plan in pending:
                if slots <= 0 or cash <= 0:
                    break
                ticker = str(plan.get("ticker") or "").upper()
                if not ticker or ticker in open_tickers:
                    continue
                history = histories.get(ticker) or []
                trade = simulate_trade(plan, history, as_of=plan.get("signal_date") or session, until_date=end_date)
                if trade and trade.get("rejected"):
                    rejected.append(trade)
                    entered.append(ticker)
                    continue
                if not trade or trade["entry_date"] != session:
                    continue
                price = float(trade["entry_price"])
                if price <= 0:
                    continue
                allocation = min(cash, budget, equity)
                shares = int(allocation // price)
                if shares <= 0:
                    continue
                cost = shares * price
                if cost > cash + 1e-9:
                    continue
                cash -= cost
                positions.append(
                    {
                        "ticker": ticker,
                        "shares": shares,
                        "exit_date": trade["exit_date"],
                        "exit_price": trade["exit_price"],
                        "trade": trade,
                    }
                )
                open_tickers.add(ticker)
                slots -= 1
                entered.append(ticker)
            pending = [plan for plan in pending if str(plan.get("ticker") or "").upper() not in set(entered)]

        invested = _mark_positions(positions, histories, session)
        equity = cash + invested
        curve.append({"date": session, "value": round(equity, 4)})
        exposures.append((invested / equity) if equity else 0.0)

    # Close anything still open on the end date.
    for pos in positions:
        cash += pos["shares"] * pos["exit_price"]
        trades.append(pos["trade"])
    if curve:
        curve[-1]["value"] = round(cash, 4)
    return {"equity_curve": curve, "trades": trades, "exposures": exposures, "end_value": cash, "rejected": rejected}


def buy_and_hold_curve(history: list[dict[str, Any]], sessions: list[str], start_value: float) -> list[dict[str, Any]]:
    by_date = {str(row.get("date"))[:10]: row for row in history}
    start_px = None
    curve = []
    for session in sessions:
        row = by_date.get(session)
        if not row:
            continue
        px = float(row.get("close") or row.get("adjusted_close") or 0)
        if not px:
            continue
        if start_px is None:
            start_px = px
        curve.append({"date": session, "value": round(start_value * (px / start_px), 4)})
    return curve


def equal_weight_curve(
    histories: dict[str, list[dict[str, Any]]],
    members_by_date: dict[str, list[str]],
    sessions: list[str],
    start_value: float,
) -> list[dict[str, Any]]:
    value = start_value
    curve = []
    prev_prices: dict[str, float] = {}
    for session in sessions:
        members = members_by_date.get(session) or []
        prices = {}
        rets = []
        for ticker in members:
            px = _price_on(histories.get(ticker) or [], session)
            if px:
                prices[ticker] = px
                if ticker in prev_prices and prev_prices[ticker]:
                    rets.append(px / prev_prices[ticker] - 1.0)
        if rets:
            value *= 1.0 + (sum(rets) / len(rets))
        prev_prices = prices
        curve.append({"date": session, "value": round(value, 4)})
    return curve


def _mark_positions(positions: list[dict[str, Any]], histories: dict[str, list[dict[str, Any]]], session: str) -> float:
    total = 0.0
    for pos in positions:
        px = _price_on(histories.get(pos["ticker"]) or [], session)
        if px:
            total += pos["shares"] * px
    return total


def _price_on(history: list[dict[str, Any]], session: str) -> float | None:
    last = None
    for row in history:
        date = str(row.get("date") or "")[:10]
        if date > session:
            break
        last = row.get("close") or row.get("adjusted_close")
    return None if last is None else float(last)
