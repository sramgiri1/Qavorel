"""Collect volume behavior evidence from Phase 4 volume signals."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import make_signal_item, signal, signal_value

VOLUME_SIGNALS = [
    "relative_volume_30d",
    "relative_volume_90d",
    "dollar_volume_change_30d_vs_90d",
    "volume_trend_slope_30d",
    "average_dollar_volume_30d",
]


def _category(bundle: EvidenceInputBundle, signal_name: str) -> str:
    record = signal(bundle, signal_name)
    if record is None or record.get("error_state", {}).get("has_error"):
        return "negative"
    value = signal_value(record)
    if signal_name.startswith("relative_volume"):
        return "positive" if isinstance(value, (int, float)) and value >= 1 else "negative"
    return "positive" if isinstance(value, (int, float)) and value > 0 else "negative"


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    return [
        make_signal_item(
            bundle=bundle,
            linker=linker,
            claim_builder=claim_builder,
            generated_at=generated_at,
            category="volume",
            signal_name=signal_name,
            template="volume",
            evidence_category=_category(bundle, signal_name),
            relevance=0.72,
        )
        for signal_name in VOLUME_SIGNALS
    ]
