"""Collect risk evidence from risk signals and risk penalty component."""

from __future__ import annotations

from claim_builder import ClaimBuilder
from evidence_types import EvidenceInputBundle, EvidenceItem
from source_linker import SourceLinker

from collectors._helpers import item_id, make_component_item, signal, signal_source, signal_value

RISK_SIGNALS = [
    "negative_revenue_growth_flag",
    "negative_free_cash_flow_flag",
    "negative_fcf_margin_flag",
    "high_debt_to_equity_flag",
    "declining_gross_margin_yoy_flag",
    "declining_operating_margin_yoy_flag",
    "share_dilution_flag",
    "insufficient_price_history_flag",
    "missing_fundamentals_flag",
    "stale_data_flag",
]


def _risk_penalty_from_notes(score_record: dict) -> float:
    for note in score_record.get("notes", []):
        if note.startswith("risk_penalty="):
            try:
                return float(note.split("=", 1)[1])
            except ValueError:
                return 0.0
    return 0.0


def collect(bundle: EvidenceInputBundle, claim_builder: ClaimBuilder, linker: SourceLinker, generated_at: str) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    risk_penalty = _risk_penalty_from_notes(bundle.score_record)
    items.append(
        make_component_item(
            bundle=bundle,
            linker=linker,
            claim_builder=claim_builder,
            generated_at=generated_at,
            component_name="risk_penalty",
            template="risk_total",
            evidence_category="negative" if risk_penalty < 0 else "neutral",
            evidence_type="red_flag" if risk_penalty < 0 else "score_component",
            relevance=0.9,
            extra_values={"risk_penalty": risk_penalty},
        )
    )
    for signal_name in RISK_SIGNALS:
        record = signal(bundle, signal_name)
        value = signal_value(record)
        if record is None or record.get("error_state", {}).get("has_error") or value is True:
            source_reference = signal_source(bundle, linker, signal_name)
            confidence = float(record.get("confidence", 0.35)) if record else 0.35
            items.append(
                EvidenceItem(
                    evidence_id=item_id(bundle.ticker, "risk", signal_name),
                    claim=claim_builder.build("risk", risk_signal_name=signal_name, risk_signal_value=value),
                    evidence_type="red_flag",
                    evidence_category="negative",
                    source_reference=source_reference,
                    signal_name=signal_name,
                    raw_value={"value": value, "unit": None if record is None else record.get("unit")},
                    derived_value={"formula": None if record is None else record.get("formula")},
                    formula=None if record is None else record.get("formula"),
                    confidence=confidence,
                    relevance=0.9,
                    notes=[] if record else [f"Missing risk signal: {signal_name}"],
                )
            )
    return items
