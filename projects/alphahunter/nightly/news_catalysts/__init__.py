"""Live news/catalyst gate for Qavorel nightly candidates."""

from .news_config import NewsCatalystConfig, config_from_args, config_from_dict
from .news_types import NewsCatalystEvent, NewsCatalystSummary

__all__ = [
    "NewsCatalystConfig",
    "NewsCatalystEvent",
    "NewsCatalystSummary",
    "apply_news_gate_to_earnings_analysis",
    "apply_news_gate_to_sp500_payload",
    "build_news_gate",
    "config_from_args",
    "config_from_dict",
    "run_news_catalyst_gate_for_candidates",
    "summarize_ticker_news",
]


def __getattr__(name: str):
    if name in {"build_news_gate", "summarize_ticker_news"}:
        from . import news_gate

        return getattr(news_gate, name)
    if name in {"apply_news_gate_to_earnings_analysis", "apply_news_gate_to_sp500_payload", "run_news_catalyst_gate_for_candidates"}:
        from . import news_integration

        return getattr(news_integration, name)
    raise AttributeError(name)
