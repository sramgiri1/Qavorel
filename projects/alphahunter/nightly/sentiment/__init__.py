"""Global market and sector sentiment regime layer for Qavorel."""

from .sentiment_config import SentimentConfig, sentiment_config_from_runtime
from .sentiment_gate import attach_sentiment_to_candidate, sentiment_enabled_for_execution_mode
from .sentiment_integration import (
    SentimentRuntime,
    apply_sentiment_to_candidates,
    run_sentiment_output_only,
)
from .sentiment_types import (
    CandidateSentimentEvidence,
    MarketSentimentSnapshot,
    SectorSentimentSnapshot,
)

__all__ = [
    "CandidateSentimentEvidence",
    "MarketSentimentSnapshot",
    "SectorSentimentSnapshot",
    "SentimentConfig",
    "SentimentRuntime",
    "apply_sentiment_to_candidates",
    "attach_sentiment_to_candidate",
    "run_sentiment_output_only",
    "sentiment_config_from_runtime",
    "sentiment_enabled_for_execution_mode",
]
