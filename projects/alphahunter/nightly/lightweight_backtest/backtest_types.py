"""Dataclasses for M11 lightweight historical backtests."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class BacktestCandidate:
    ticker: str
    company_name: str
    selection_date: str
    selection_rank: int
    brain_v2_score: float | None
    base_score: float | None
    confidence: float | None
    data_quality: float | None
    quality_status: str
    sector: str | None
    industry: str | None
    tailwind_category: str
    risk_flags: list[str] = field(default_factory=list)
    missing_data: list[str] = field(default_factory=list)
    price_above_200dma: bool | None = None
    breakout_flag: bool = False
    volume_surge_flag: bool = False
    new_entrant_flag: bool = False
    review_queue_priority: float | None = None
    selection_price: float | None = None
    selection_price_date: str | None = None
    source_paths: dict[str, str] = field(default_factory=dict)
    outcome_context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestSelection:
    strategy_name: str
    candidate: dict[str, Any]
    selected_rank: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StrategyDefinition:
    strategy_name: str
    description: str
    selection_rules: list[str]
    filter_rules: list[str]
    ranking_rules: list[str]
    top_n: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateForwardReturn:
    ticker: str
    selection_date: str
    window_name: str
    trading_days: int
    selection_price: float | None
    target_price: float | None
    target_price_date: str | None
    forward_return: float | None
    benchmark_return: float | None
    excess_return: float | None
    status: str
    transaction_cost: float | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class WindowResult:
    window_name: str
    trading_days: int
    completed_candidate_count: int
    pending_candidate_count: int
    average_return: float | None
    median_return: float | None
    hit_rate: float | None
    average_excess_return: float | None
    median_excess_return: float | None
    benchmark_average_return: float | None
    best_candidate: dict[str, Any] | None
    worst_candidate: dict[str, Any] | None
    average_max_drawdown: float | None
    sample_size_warning: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StrategyResult:
    strategy_name: str
    description: str
    selected_candidate_count: int
    completed_candidate_count: int
    cohort_count: int
    windows: dict[str, dict[str, Any]]
    average_score: float | None
    average_confidence: float | None
    risk_flag_summary: dict[str, int]
    sector_summary: dict[str, int]
    selections: list[dict[str, Any]] = field(default_factory=list)
    forward_returns: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BenchmarkWindowResult:
    symbol: str
    selection_date: str
    window_name: str
    trading_days: int
    start_price: float | None
    target_price: float | None
    target_price_date: str | None
    benchmark_return: float | None
    status: str
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


FilterComparisonResult = dict[str, Any]
CohortBacktestResult = dict[str, Any]
LightweightBacktestRunResult = dict[str, Any]
BacktestWarning = dict[str, Any]
BacktestError = dict[str, Any]
LightweightBacktestConfig = dict[str, Any]
