"""Walk-forward replay of the live Qavorel trading rules."""

from __future__ import annotations

from typing import Any

from projects.alphahunter.trading.event_risk import event_risk_blockers
from projects.alphahunter.trading.sandbox_paper_ticket_builder import sandbox_ticket_blockers
from projects.alphahunter.trading.trade_config import DEFAULT_TRADE_CONFIG
from projects.alphahunter.trading.trade_eligibility import evaluate_trade_candidate

from .entry_fill_simulator import simulate_entry_fill
from .exit_rule_simulator import simulate_exit
from .same_day_exit_validator import same_day_exit_violations
from .trade_strategy_config import DEFAULT_STRATEGY_VALIDATION_CONFIG


def replay_trading_rules(
    sessions: list[dict[str, Any]],
    *,
    config: dict[str, Any] | None = None,
    trade_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Replay Top setups + ready gate + LIMIT entry + blockers + costs as one system."""

    cfg = {**DEFAULT_STRATEGY_VALIDATION_CONFIG, **(config or {})}
    gates = trade_config or DEFAULT_TRADE_CONFIG
    trades: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    equity = float(cfg.get("initial_capital") or 50_000)
    for session in sessions:
        as_of = str(session.get("date") or session.get("as_of") or "")[:10]
        bars_by_ticker = session.get("bars_by_ticker") if isinstance(session.get("bars_by_ticker"), dict) else {}
        setups = [row for row in session.get("top_setups") or session.get("candidates") or [] if isinstance(row, dict)]
        for setup in setups:
            plan = dict(setup)
            plan.setdefault("plan_date", as_of)
            plan.setdefault("plan_timestamp", as_of)
            eligibility = evaluate_trade_candidate(plan, gates)
            sandbox_blockers = sandbox_ticket_blockers(plan, source_section=str(plan.get("source_section") or "S&P 500 Ready Setup"))
            event_blockers = event_risk_blockers(plan, block_days=int((gates.get("trade_quality_gate") or {}).get("block_event_risk_within_days", 3) or 0))
            ready = bool(plan.get("ready_to_enter") or str(plan.get("readiness_badge") or "") in {"Ready Now", "Entry Zone Active", "Breakout Active"})
            if not eligibility.eligible or sandbox_blockers or event_blockers or not ready:
                blocked.append(
                    {
                        "ticker": plan.get("ticker"),
                        "date": as_of,
                        "eligibility_failed": eligibility.failed,
                        "sandbox_blockers": sandbox_blockers,
                        "event_blockers": event_blockers,
                        "ready": ready,
                    }
                )
                continue
            ticker = str(plan.get("ticker") or "").upper()
            bars = list(bars_by_ticker.get(ticker) or plan.get("price_history") or [])
            entry = simulate_entry_fill(
                plan,
                bars,
                slippage_bps=float(cfg.get("slippage_bps") or 0),
                commission_per_trade=float(cfg.get("transaction_cost") or 0),
            )
            if not entry.get("filled"):
                blocked.append({"ticker": ticker, "date": as_of, "reason": entry.get("reason"), "stage": "limit_entry"})
                continue
            exit_result = simulate_exit(
                plan,
                bars,
                start_index=int(entry.get("fill_index") or 0),
                slippage_bps=float(cfg.get("slippage_bps") or 0),
                commission_per_trade=float(cfg.get("transaction_cost") or 0),
                entry_price=float(entry.get("fill_price") or 0),
            )
            r_multiple = exit_result.get("r_multiple")
            commission = float(entry.get("commission") or 0) + float(exit_result.get("commission") or 0)
            trades.append(
                {
                    "ticker": ticker,
                    "signal_date": as_of,
                    "entry_date": entry.get("fill_date"),
                    "entry_price": entry.get("fill_price"),
                    "exit_date": exit_result.get("exit_date"),
                    "outcome": exit_result.get("outcome"),
                    "completed": bool(exit_result.get("completed")),
                    "r_multiple": r_multiple,
                    "commission": commission,
                    "slippage_bps": cfg.get("slippage_bps"),
                    "order_type": "LIMIT",
                }
            )
            if isinstance(r_multiple, (int, float)):
                equity += float(r_multiple) * float(cfg.get("risk_unit") or 100) - commission
    completed = [trade for trade in trades if trade.get("completed")]
    violations = same_day_exit_violations(completed)
    return {
        "mode": "walk_forward_replay",
        "session_count": len(sessions),
        "trade_count": len(trades),
        "completed_trades": len(completed),
        "blocked_count": len(blocked),
        "blocked": blocked,
        "trades": trades,
        "same_day_exit_count": len(violations),
        "final_equity": round(equity, 2),
        "rules": [
            "top_setups",
            "ready_gate",
            "limit_entry",
            "sandbox_live_blockers",
            "event_risk",
            "fees_and_slippage",
        ],
    }
