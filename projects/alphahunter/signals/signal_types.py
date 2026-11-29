"""Signal dataclasses and signal record builders."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class SignalDefinition:
    signal_name: str
    signal_category: str
    description: str
    formula: str
    required_inputs: list[str]
    unit: str
    calculation_version: str
    minimum_data_required: str
    missing_data_behavior: str


@dataclass
class SignalInputBundle:
    ticker: str
    company: dict[str, Any] | None
    security: dict[str, Any] | None
    daily_prices: list[dict[str, Any]]
    quarterly_fundamentals: list[dict[str, Any]]
    annual_fundamentals: list[dict[str, Any]]
    universe_record: dict[str, Any]
    source_references: list[dict[str, Any]]


@dataclass(frozen=True)
class SignalCalculationContext:
    generated_at: str
    calculation_version: str
    signal_definitions: dict[str, SignalDefinition]
    price_lookbacks: dict[str, int]
    fundamental_lookbacks: dict[str, int]
    risk_thresholds: dict[str, float]
    provider_name: str


@dataclass
class SignalResult:
    record: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return self.record


@dataclass
class SignalBatchResult:
    generated_at: str
    universe_name: str
    signal_config_used: dict[str, Any]
    total_tickers: int
    successful_tickers: int
    partial_tickers: int
    failed_tickers: int
    signals: list[dict[str, Any]]
    errors: list[dict[str, Any]]
    warnings: list[str]
    audit_path: str | None
    output_paths: dict[str, str]


@dataclass
class SignalAuditRecord:
    signal_run_name: str
    generated_at: str
    config_hash: str
    universe_file_hash: str
    provider_name: str
    calculation_version: str
    total_tickers: int
    successful_tickers: int
    partial_tickers: int
    failed_tickers: int
    signal_counts_by_category: dict[str, int]
    missing_data_summary: dict[str, int]
    validation_error_summary: dict[str, int]
    ticker_level_status: dict[str, dict[str, Any]]
    warnings: list[str]
    errors: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


SignalCalculator = Callable[[SignalInputBundle, SignalCalculationContext], list[SignalResult]]


def build_source_reference(source_id: str, generated_at: str) -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "source_id": source_id,
        "source_provider": "alphahunter_signals",
        "source_type": "calculated",
        "retrieved_at": generated_at,
        "title": "AlphaHunter Core Signal Calculation",
        "reliability_score": 0.9,
        "notes": [
            "Calculated signal. Raw inputs are listed in source_inputs."
        ],
    }


def build_data_quality(
    *,
    generated_at: str,
    status: str = "valid",
    confidence: float = 0.9,
    validation_errors: list[str] | None = None,
    warnings: list[str] | None = None,
    missing_fields: list[str] | None = None,
) -> dict[str, Any]:
    validation_errors = validation_errors or []
    warnings = warnings or []
    missing_fields = missing_fields or []
    score = confidence if status in {"valid", "partial"} else 0.0
    return {
        "quality_status": status,
        "completeness_score": score,
        "freshness_score": score,
        "consistency_score": score,
        "validation_errors": validation_errors,
        "warnings": warnings,
        "stale": False,
        "missing_fields": missing_fields,
        "provider_conflicts": [],
        "last_validated_at": generated_at,
    }


def source_input(entity_type: str, entity_id: str, field: str, source_reference: dict[str, Any]) -> dict[str, Any]:
    return {
        "entity_type": entity_type,
        "entity_id": entity_id,
        "field": field,
        "source_reference": source_reference,
    }


def inputs_from_records(records: list[dict[str, Any]], entity_type: str, field: str) -> list[dict[str, Any]]:
    inputs: list[dict[str, Any]] = []
    for record in records:
        if record.get("source_reference"):
            inputs.append(source_input(entity_type, record.get("id", "unknown"), field, record["source_reference"]))
    return inputs


def build_signal(
    *,
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    signal_name: str,
    value: Any,
    unit: str,
    formula: str,
    input_fields: list[str],
    source_inputs: list[dict[str, Any]],
    category: str,
    period_start: str,
    period_end: str,
    confidence: float = 0.9,
    notes: list[str] | None = None,
    error_state: dict[str, Any] | None = None,
    data_quality: dict[str, Any] | None = None,
) -> SignalResult:
    signal_id = f"signal_{bundle.ticker}_{signal_name}_{context.calculation_version.replace('.', '_')}"
    source_reference = build_source_reference(signal_id, context.generated_at)
    data_quality = data_quality or build_data_quality(generated_at=context.generated_at, confidence=confidence)
    error_state = error_state or {"has_error": False}
    record = {
        "id": signal_id,
        "schema_version": "1.0.0",
        "created_at": context.generated_at,
        "updated_at": context.generated_at,
        "company_id": bundle.universe_record.get("company_id") or (bundle.company or {}).get("id") or f"company_{bundle.ticker}",
        "ticker": bundle.ticker,
        "signal_name": signal_name,
        "signal_category": category,
        "value": {
            "reported_value": value,
            "normalized_value": value,
            "unit": unit,
            "formula": formula,
            "input_fields": input_fields,
            "calculation_timestamp": context.generated_at,
            "calculation_version": context.calculation_version,
            "source_inputs": source_inputs,
            "confidence": confidence,
        },
        "unit": unit,
        "period_start": period_start,
        "period_end": period_end,
        "formula": formula,
        "input_fields": input_fields,
        "source_inputs": source_inputs,
        "calculation_timestamp": context.generated_at,
        "calculation_version": context.calculation_version,
        "confidence": confidence,
        "data_quality": data_quality,
        "error_state": error_state,
        "source_provider": "alphahunter_signals",
        "source_reference": source_reference,
        "fetched_at": context.generated_at,
        "notes": notes or [],
    }
    return SignalResult(record)


def build_error_signal(
    *,
    bundle: SignalInputBundle,
    context: SignalCalculationContext,
    signal_name: str,
    category: str,
    unit: str,
    formula: str,
    input_fields: list[str],
    missing_inputs: list[str],
    message: str,
    period_start: str | None = None,
    period_end: str | None = None,
    notes: list[str] | None = None,
) -> SignalResult:
    generated_date = context.generated_at[:10]
    return build_signal(
        bundle=bundle,
        context=context,
        signal_name=signal_name,
        value=None,
        unit=unit,
        formula=formula,
        input_fields=input_fields,
        source_inputs=[],
        category=category,
        period_start=period_start or generated_date,
        period_end=period_end or generated_date,
        confidence=0.1,
        notes=(notes or []) + [f"missing_inputs={','.join(missing_inputs)}"],
        error_state={
            "has_error": True,
            "error_code": "missing_or_invalid_inputs",
            "message": message,
        },
        data_quality=build_data_quality(
            generated_at=context.generated_at,
            status="partial",
            confidence=0.1,
            warnings=[message],
            missing_fields=missing_inputs,
        ),
    )
