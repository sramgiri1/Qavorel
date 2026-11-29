"""Typed structures for AlphaHunter backtesting."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class BacktestConfig:
    schema_version: str
    backtest_name: str
    backtest_version: str
    mode: str
    start_date: str
    end_date: str
    initial_capital: float
    base_currency: str
    rebalance_frequency: str
    rebalance_day: str
    holding_count: int
    position_weighting: str
    max_position_weight: float
    min_position_weight: float
    allow_fractional_shares: bool
    cash_drag_enabled: bool
    benchmark_symbol: str
    universe_snapshots_file: str
    signal_snapshots_file: str
    score_snapshots_file: str
    price_history_file: str
    benchmark_price_file: str
    transaction_costs: dict[str, float]
    bias_controls: dict[str, Any]
    strategies: list[str]
    output: dict[str, bool]


@dataclass
class BacktestRunContext:
    generated_at: str
    config: dict[str, Any]
    strategy_definitions: dict[str, Any]
    rebalance_dates: list[str]


@dataclass
class HistoricalUniverseSnapshot:
    snapshot_date: str
    available_at: str
    records: list[dict[str, Any]]


@dataclass
class HistoricalSignalSnapshot:
    snapshot_date: str
    available_at: str
    records: list[dict[str, Any]]


@dataclass
class HistoricalScoreSnapshot:
    snapshot_date: str
    available_at: str
    records: list[dict[str, Any]]


@dataclass
class HistoricalPriceRecord:
    ticker: str
    date: str
    close: float
    adjusted_close: float | None = None


@dataclass
class RebalanceEvent:
    rebalance_date: str
    available_universe_count: int
    available_score_count: int
    selected_tickers: list[str]
    warnings: list[str] = field(default_factory=list)


@dataclass
class StrategySelection:
    strategy_name: str
    rebalance_date: str
    selected_tickers: list[str]
    weights: dict[str, float]
    selection_inputs: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)


@dataclass
class PortfolioPosition:
    ticker: str
    shares: float
    cost_basis: float
    weight: float = 0.0


@dataclass
class PortfolioSnapshot:
    date: str
    total_value: float
    cash: float
    positions: dict[str, dict[str, Any]]


@dataclass
class TradeRecord:
    timestamp: str
    ticker: str
    quantity: float
    price: float
    cost: float
    action: str
    notional: float


@dataclass
class TransactionCostRecord:
    commission: float
    slippage: float
    market_impact: float
    total_cost: float


@dataclass
class PerformanceMetrics:
    total_return: float
    cagr: float
    volatility: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: float
    win_rate: float
    average_winner: float | None
    average_loser: float | None
    profit_factor: float | None
    turnover: float
    average_holding_period: float | None
    exposure_percentage: float
    cash_percentage: float
    trade_count: int


@dataclass
class BenchmarkResult:
    benchmark_symbol: str
    final_value: float
    total_return: float
    cagr: float
    volatility: float
    max_drawdown: float
    alpha_vs_benchmark: float
    beta_vs_benchmark: float | None
    correlation: float | None
    information_ratio: float | None
    excess_return: float


@dataclass
class DrawdownRecord:
    start_date: str
    trough_date: str
    recovery_date: str | None
    drawdown: float
    duration_days: int


@dataclass
class BiasCheckResult:
    check_name: str
    status: str
    severity: str
    message: str
    affected_tickers: list[str] = field(default_factory=list)
    affected_dates: list[str] = field(default_factory=list)
    recommended_action: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StrategyBacktestResult:
    strategy_name: str
    start_date: str
    end_date: str
    initial_capital: float
    final_value: float
    total_return: float
    cagr: float
    volatility: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: float
    win_rate: float
    average_winner: float | None
    average_loser: float | None
    alpha_vs_benchmark: float
    beta_vs_benchmark: float | None
    information_ratio: float | None
    turnover: float
    average_holding_period: float | None
    trade_count: int
    transaction_costs_total: float
    equity_curve: list[dict[str, Any]]
    trades: list[dict[str, Any]]
    holdings_by_rebalance: list[dict[str, Any]]
    monthly_returns: dict[str, float]
    annual_returns: dict[str, float]
    warnings: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestResult:
    backtest_name: str
    backtest_version: str
    generated_at: str
    start_date: str
    end_date: str
    initial_capital: float
    final_value: float
    benchmark_final_value: float
    strategies: list[dict[str, Any]]
    benchmark: dict[str, Any]
    assumptions: dict[str, Any]
    bias_warnings: list[dict[str, Any]]
    validation_status: str
    audit_path: str | None
    output_paths: dict[str, str]
    warnings: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestAuditRecord:
    backtest_name: str
    backtest_version: str
    generated_at: str
    config_hash: str
    universe_snapshots_hash: str
    signal_snapshots_hash: str
    score_snapshots_hash: str
    price_history_hash: str
    benchmark_price_hash: str
    strategy_definitions_hash: str
    transaction_cost_assumptions: dict[str, Any]
    slippage_assumptions: dict[str, Any]
    rebalance_dates: list[str]
    strategies_run: list[str]
    point_in_time_validation: list[dict[str, Any]]
    bias_check_summary: dict[str, int]
    metric_summary: dict[str, Any]
    warnings: list[str]
    errors: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestValidationResult:
    passed: bool
    errors: list[str]
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
