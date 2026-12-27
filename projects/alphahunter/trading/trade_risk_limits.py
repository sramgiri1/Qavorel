"""Trading risk limit checks."""

from __future__ import annotations

from .trade_types import TradeRiskLimitResult, TradeTicket


def check_trade_risk_limits(
    ticket: TradeTicket,
    config: dict,
    *,
    new_positions_today: int = 0,
    daily_notional_used: float = 0.0,
    open_position_count: int = 0,
    symbol_position_notional: float = 0.0,
    sector_exposure_increase: float = 0.0,
) -> TradeRiskLimitResult:
    limits = config.get("limits", {})
    failed: list[str] = []
    if ticket.notional > float(limits.get("max_single_order_notional", 500)):
        failed.append("max_single_order_notional")
    if daily_notional_used + ticket.notional > float(limits.get("max_daily_order_notional", 1000)):
        failed.append("max_daily_order_notional")
    if new_positions_today >= int(limits.get("max_new_positions_per_day", 1)):
        failed.append("max_new_positions_per_day")
    max_open_positions = limits.get("max_open_qavorel_positions", limits.get("max_open_alphahunter_positions", 5))
    if open_position_count >= int(max_open_positions):
        failed.append("max_open_qavorel_positions")
    if symbol_position_notional + ticket.notional > float(limits.get("max_symbol_position_notional", 1000)):
        failed.append("max_symbol_position_notional")
    if sector_exposure_increase > float(limits.get("max_sector_exposure_increase", 0.15)):
        failed.append("max_sector_exposure_increase")
    return TradeRiskLimitResult(
        passed=not failed,
        failed=failed,
        details={
            "ticket": ticket.to_dict(),
            "new_positions_today": new_positions_today,
            "daily_notional_used": daily_notional_used,
            "open_position_count": open_position_count,
            "symbol_position_notional": symbol_position_notional,
            "sector_exposure_increase": sector_exposure_increase,
        },
    )

