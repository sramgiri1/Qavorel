"""Core Signal Engine for AlphaHunter Phase 4."""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from signal_audit import file_hash, stable_hash, write_audit_file
from signal_config import DEFAULT_SIGNAL_CONFIG_PATH, load_signal_config, resolve_path
from signal_io import DEFAULT_OUTPUT_DIR, ensure_output_dir, read_json, write_json, write_text
from signal_registry import build_default_signal_registry
from signal_types import (
    SignalAuditRecord,
    SignalBatchResult,
    SignalCalculationContext,
    SignalInputBundle,
    utc_now,
)

SIGNALS_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = SIGNALS_DIR.parent
PROVIDERS_DIR = ALPHAHUNTER_DIR / "providers"

if str(PROVIDERS_DIR) not in sys.path:
    sys.path.insert(0, str(PROVIDERS_DIR))

from adapters.mock_provider import MockProvider
from normalization.schema_validator import validate_record
from provider_registry import build_default_registry
from provider_types import ProviderResult


DISCLAIMER = (
    "Raw AlphaHunter signals are factual calculations for research workflow inputs only. "
    "They are not investment advice, not trade recommendations, not rankings, "
    "and not promises of returns."
)


class SignalEngine:
    def __init__(
        self,
        config_path: str | Path = DEFAULT_SIGNAL_CONFIG_PATH,
        *,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        generated_at: str | None = None,
    ) -> None:
        self.config_path = resolve_path(config_path)
        self.config = load_signal_config(self.config_path)
        self.output_dir = Path(output_dir)
        self.generated_at = generated_at or utc_now()
        self.registry = build_default_signal_registry()

    def run(self, *, write_outputs: bool = True) -> SignalBatchResult:
        universe_path = resolve_path(self.config["universe_file"])
        universe_records = self._load_universe(universe_path)
        universe_name = self._load_universe_name(universe_path)
        provider = self._get_provider(self.config["provider_name"])
        context = SignalCalculationContext(
            generated_at=self.generated_at,
            calculation_version=self.config["calculation_version"],
            signal_definitions=self.registry.definitions,
            price_lookbacks=self.config["price_lookbacks"],
            fundamental_lookbacks=self.config["fundamental_lookbacks"],
            risk_thresholds=self.config["risk_thresholds"],
            provider_name=provider.provider_name,
        )

        all_signals: list[dict[str, Any]] = []
        warnings: list[str] = []
        errors: list[dict[str, Any]] = []
        ticker_level_status: dict[str, dict[str, Any]] = {}
        validation_error_summary: Counter[str] = Counter()

        for universe_record in universe_records:
            ticker = universe_record["ticker"]
            bundle, provider_results = self._build_input_bundle(provider, universe_record)
            provider_errors = [error for result in provider_results for error in result.errors]
            provider_warnings = [warning for result in provider_results for warning in result.warnings]
            warnings.extend(provider_warnings)
            for error in provider_errors:
                errors.append({"ticker": ticker, "signal_name": None, "error_state": "provider_error", "message": error})

            signal_results = self.registry.run_all(bundle, context)
            ticker_signals = [result.to_dict() for result in signal_results]
            ticker_error_count = 0
            validation_errors: list[str] = []

            for signal_record in ticker_signals:
                record_errors = validate_record(signal_record, "signal.schema.json")
                if record_errors:
                    ticker_error_count += 1
                    validation_error_summary[signal_record["signal_name"]] += len(record_errors)
                    validation_errors.extend(record_errors)
                    signal_record["error_state"] = {
                        "has_error": True,
                        "error_code": "validation_error",
                        "message": "; ".join(record_errors),
                    }
                    signal_record["data_quality"]["quality_status"] = "invalid"
                    signal_record["data_quality"]["validation_errors"] = record_errors
                elif signal_record["error_state"].get("has_error"):
                    ticker_error_count += 1
                all_signals.append(signal_record)

            ticker_level_status[ticker] = {
                "signal_count": len(ticker_signals),
                "error_signal_count": ticker_error_count,
                "provider_statuses": {
                    result.request.capability.value if result.request else "unknown": result.status.value
                    for result in provider_results
                },
                "validation_errors": validation_errors,
            }

        status_counts = self._ticker_status_counts(ticker_level_status)
        signal_counts_by_category = dict(Counter(signal["signal_category"] for signal in all_signals))
        missing_data_summary = self._missing_data_summary(all_signals)
        signal_errors = self._signal_error_entries(all_signals)
        errors.extend(signal_errors)

        audit_record = SignalAuditRecord(
            signal_run_name=self.config["signal_run_name"],
            generated_at=self.generated_at,
            config_hash=stable_hash(self.config),
            universe_file_hash=file_hash(universe_path),
            provider_name=provider.provider_name,
            calculation_version=self.config["calculation_version"],
            total_tickers=len(universe_records),
            successful_tickers=status_counts["success"],
            partial_tickers=status_counts["partial"],
            failed_tickers=status_counts["failed"],
            signal_counts_by_category=signal_counts_by_category,
            missing_data_summary=missing_data_summary,
            validation_error_summary=dict(validation_error_summary),
            ticker_level_status=ticker_level_status,
            warnings=sorted(set(warnings)),
            errors=errors,
        )

        audit_path: str | None = None
        output_paths: dict[str, str] = {}
        if write_outputs:
            audit_path_obj = write_audit_file(audit_record, output_dir=self.output_dir)
            output_paths = self._write_outputs(
                signals=all_signals,
                signal_errors=signal_errors,
                universe_name=universe_name,
                signal_counts_by_category=signal_counts_by_category,
                missing_data_summary=missing_data_summary,
                status_counts=status_counts,
                warnings=sorted(set(warnings)),
                errors=errors,
                audit_path=audit_path_obj,
            )
            audit_path = str(audit_path_obj)

        return SignalBatchResult(
            generated_at=self.generated_at,
            universe_name=universe_name,
            signal_config_used=self.config,
            total_tickers=len(universe_records),
            successful_tickers=status_counts["success"],
            partial_tickers=status_counts["partial"],
            failed_tickers=status_counts["failed"],
            signals=all_signals,
            errors=errors,
            warnings=sorted(set(warnings)),
            audit_path=audit_path,
            output_paths=output_paths,
        )

    def _get_provider(self, provider_name: str):
        registry = build_default_registry()
        if provider_name == "mock":
            registry.register_provider(
                "mock",
                MockProvider(config={"extra_fixture_dir": str(SIGNALS_DIR / "fixtures")}),
            )
        return registry.get_provider(provider_name)

    def _load_universe(self, universe_path: Path) -> list[dict[str, Any]]:
        records = read_json(universe_path)
        if not isinstance(records, list):
            raise ValueError("Universe file must contain a list of included universe records.")
        return [record for record in records if record.get("included", True)]

    def _load_universe_name(self, universe_path: Path) -> str:
        summary_path = universe_path.parent / "latest_summary.json"
        if summary_path.exists():
            summary = read_json(summary_path)
            if isinstance(summary, dict) and summary.get("universe_name"):
                return summary["universe_name"]
        return "unknown_universe"

    def _build_input_bundle(self, provider, universe_record: dict[str, Any]) -> tuple[SignalInputBundle, list[ProviderResult]]:
        ticker = universe_record["ticker"]
        company_result = provider.get_company_profile(ticker)
        security_result = provider.get_security(ticker)
        price_result = provider.get_price_history(ticker, "1900-01-01", "2999-12-31")
        quarterly_result = provider.get_quarterly_fundamentals(ticker)
        annual_result = provider.get_annual_fundamentals(ticker)
        provider_results = [company_result, security_result, price_result, quarterly_result, annual_result]
        source_references = self._source_references(provider_results)
        return (
            SignalInputBundle(
                ticker=ticker,
                company=company_result.data if company_result.success else None,
                security=security_result.data if security_result.success else None,
                daily_prices=price_result.data if price_result.success and isinstance(price_result.data, list) else [],
                quarterly_fundamentals=quarterly_result.data if quarterly_result.success and isinstance(quarterly_result.data, list) else [],
                annual_fundamentals=annual_result.data if annual_result.success and isinstance(annual_result.data, list) else [],
                universe_record=universe_record,
                source_references=source_references,
            ),
            provider_results,
        )

    def _source_references(self, provider_results: list[ProviderResult]) -> list[dict[str, Any]]:
        references: dict[str, dict[str, Any]] = {}
        for result in provider_results:
            if result.source_reference:
                references[result.source_reference["source_id"]] = result.source_reference
            data = result.data
            if isinstance(data, dict) and data.get("source_reference"):
                references[data["source_reference"]["source_id"]] = data["source_reference"]
            if isinstance(data, list):
                for record in data[:2] + data[-2:]:
                    if isinstance(record, dict) and record.get("source_reference"):
                        references[record["source_reference"]["source_id"]] = record["source_reference"]
        return list(references.values())

    def _ticker_status_counts(self, ticker_level_status: dict[str, dict[str, Any]]) -> dict[str, int]:
        counts = {"success": 0, "partial": 0, "failed": 0}
        for status in ticker_level_status.values():
            signal_count = status["signal_count"]
            error_count = status["error_signal_count"]
            if error_count == 0:
                counts["success"] += 1
            elif error_count >= signal_count:
                counts["failed"] += 1
            else:
                counts["partial"] += 1
        return counts

    def _missing_data_summary(self, signals: list[dict[str, Any]]) -> dict[str, int]:
        counter: Counter[str] = Counter()
        for signal in signals:
            for field in signal.get("data_quality", {}).get("missing_fields", []):
                counter[field] += 1
        return dict(counter)

    def _signal_error_entries(self, signals: list[dict[str, Any]]) -> list[dict[str, Any]]:
        entries = []
        for signal in signals:
            if not signal.get("error_state", {}).get("has_error"):
                continue
            entries.append(
                {
                    "ticker": signal["ticker"],
                    "signal_name": signal["signal_name"],
                    "error_state": signal["error_state"],
                    "missing_inputs": signal.get("data_quality", {}).get("missing_fields", []),
                    "data_quality": signal.get("data_quality", {}),
                    "notes": signal.get("notes", []),
                }
            )
        return entries

    def _write_outputs(
        self,
        *,
        signals: list[dict[str, Any]],
        signal_errors: list[dict[str, Any]],
        universe_name: str,
        signal_counts_by_category: dict[str, int],
        missing_data_summary: dict[str, int],
        status_counts: dict[str, int],
        warnings: list[str],
        errors: list[dict[str, Any]],
        audit_path: Path,
    ) -> dict[str, str]:
        output_dir = ensure_output_dir(self.output_dir)
        signals_path = output_dir / "latest_signals.json"
        markdown_path = output_dir / "latest_signals.md"
        summary_path = output_dir / "latest_signal_summary.json"
        errors_path = output_dir / "latest_signal_errors.json"
        summary = {
            "generated_at": self.generated_at,
            "signal_run_name": self.config["signal_run_name"],
            "universe_name": universe_name,
            "total_tickers": status_counts["success"] + status_counts["partial"] + status_counts["failed"],
            "signal_count": len(signals),
            "signal_counts_by_category": signal_counts_by_category,
            "successful_tickers": status_counts["success"],
            "partial_tickers": status_counts["partial"],
            "failed_tickers": status_counts["failed"],
            "missing_data_summary": missing_data_summary,
            "provider_name": self.config["provider_name"],
            "calculation_version": self.config["calculation_version"],
            "warnings": warnings,
            "errors": errors,
            "disclaimer": DISCLAIMER,
        }
        write_json(signals_path, signals)
        write_json(summary_path, summary)
        write_json(errors_path, signal_errors)
        write_text(markdown_path, self._markdown(summary))
        return {
            "latest_signals": str(signals_path),
            "latest_signals_md": str(markdown_path),
            "latest_signal_summary": str(summary_path),
            "latest_signal_errors": str(errors_path),
            "audit": str(audit_path),
        }

    def _markdown(self, summary: dict[str, Any]) -> str:
        lines = [
            f"# {summary['signal_run_name']} Signals",
            "",
            f"Build timestamp: `{summary['generated_at']}`",
            f"Universe: `{summary['universe_name']}`",
            f"Provider: `{summary['provider_name']}`",
            f"Calculation version: `{summary['calculation_version']}`",
            f"Ticker count: `{summary['total_tickers']}`",
            f"Signal count: `{summary['signal_count']}`",
            "",
            "## Signal Categories",
            "",
        ]
        for category, count in sorted(summary["signal_counts_by_category"].items()):
            lines.append(f"- `{category}`: {count}")
        lines.extend(["", "## Missing Data Summary", ""])
        if summary["missing_data_summary"]:
            for field, count in sorted(summary["missing_data_summary"].items()):
                lines.append(f"- `{field}`: {count}")
        else:
            lines.append("- None")
        lines.extend(["", "## Warning Summary", ""])
        if summary["warnings"]:
            lines.extend(f"- {warning}" for warning in summary["warnings"])
        else:
            lines.append("- None")
        lines.extend(["", "## Disclaimer", "", DISCLAIMER, ""])
        return "\n".join(lines)


def calculate_signals(
    config_path: str | Path = DEFAULT_SIGNAL_CONFIG_PATH,
    *,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    generated_at: str | None = None,
    write_outputs: bool = True,
) -> SignalBatchResult:
    return SignalEngine(
        config_path=config_path,
        output_dir=output_dir,
        generated_at=generated_at,
    ).run(write_outputs=write_outputs)
