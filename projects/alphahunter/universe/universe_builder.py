"""Stock Universe Builder for AlphaHunter."""

from __future__ import annotations

import sys
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from universe_audit import build_audit_record, write_audit_file
from universe_config import (
    DEFAULT_CONFIG_PATH,
    assign_market_cap_bucket,
    load_market_cap_buckets,
    load_seed_symbols,
    load_universe_config,
    resolve_path,
)
from universe_filters import (
    has_acceptable_data_quality,
    has_sufficient_price_history,
    has_valid_company_profile,
    has_valid_security_record,
    has_valid_ticker,
    is_active_security,
    is_allowed_exchange,
    is_allowed_security_type,
    is_country_allowed,
    is_not_excluded_security_type,
    is_primary_listing,
    no_duplicate_share_class_conflict,
    passes_average_daily_dollar_volume,
    passes_market_cap_range,
    passes_min_share_price,
)
from universe_io import DEFAULT_OUTPUT_DIR, ensure_output_dir, relative_path, write_json, write_text
from universe_types import (
    UniverseBuildResult,
    UniverseCandidate,
    UniverseConfig,
    UniverseExclusionReason,
    UniverseFilterResult,
    UniverseRecord,
)

UNIVERSE_DIR = Path(__file__).resolve().parent
ALPHAHUNTER_DIR = UNIVERSE_DIR.parent
PROVIDERS_DIR = ALPHAHUNTER_DIR / "providers"

if str(PROVIDERS_DIR) not in sys.path:
    sys.path.insert(0, str(PROVIDERS_DIR))

from adapters.mock_provider import MockProvider
from provider_registry import build_default_registry
from provider_types import ProviderResult, ProviderStatus


DISCLAIMER = (
    "Universe membership only means a security is eligible for AlphaHunter scanning. "
    "It is not investment advice, not a trade instruction, "
    "and not a promise of returns."
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class UniverseBuilder:
    def __init__(
        self,
        config_path: str | Path = DEFAULT_CONFIG_PATH,
        *,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        generated_at: str | None = None,
    ) -> None:
        self.config_path = resolve_path(config_path)
        self.config = load_universe_config(self.config_path)
        self.output_dir = Path(output_dir)
        self.generated_at = generated_at or utc_now()
        self.market_cap_buckets = load_market_cap_buckets()

    def build(self, *, write_outputs: bool = True) -> UniverseBuildResult:
        if self.config.input_mode not in {"seed_file", "provider"}:
            raise ValueError(f"Unsupported universe input mode: {self.config.input_mode}")

        seed_path = resolve_path(self.config.seed_file)
        symbols = load_seed_symbols(seed_path)
        provider = self._get_provider(self.config)

        included_records: list[UniverseRecord] = []
        excluded_records: list[UniverseRecord] = []
        warnings: list[str] = []
        errors: list[str] = []
        provider_status_summary: Counter[str] = Counter()
        filter_results_by_ticker: dict[str, list[dict[str, Any]]] = {}
        source_references_by_ticker: dict[str, list[dict[str, Any]]] = {}
        seen_company_ids: set[str] = set()

        for symbol in symbols:
            candidate, provider_results = self._fetch_candidate(provider, symbol)
            for result in provider_results:
                provider_status_summary[result.status.value] += 1
                warnings.extend(result.warnings)

            metrics = self._calculate_price_metrics(candidate.price_history, self.config.filters)
            market_cap = self._metric_value(candidate.security, "market_cap")
            bucket = assign_market_cap_bucket(market_cap, self.market_cap_buckets)
            data_quality = self._combined_data_quality(candidate, provider_results)
            source_references = self._source_references(provider_results, candidate)
            confidence = self._combined_confidence(provider_results)
            filter_results = self._apply_filters(
                candidate,
                metrics=metrics,
                market_cap=market_cap,
                data_quality=data_quality,
                seen_company_ids=seen_company_ids,
            )
            filter_results.extend(self._provider_filter_results(provider_results))
            exclusion_reasons = [
                UniverseExclusionReason(
                    reason_code=result.reason_code,
                    reason_message=result.reason_message,
                    observed_value=result.observed_value,
                    required_value=result.required_value,
                    severity=result.severity,
                ).to_dict()
                for result in filter_results
                if not result.passed
            ]
            included = not exclusion_reasons

            record = UniverseRecord(
                ticker=symbol,
                company_id=None if candidate.company is None else candidate.company.get("id"),
                security_id=None if candidate.security is None else candidate.security.get("id"),
                company_name=None if candidate.company is None else candidate.company.get("company_name"),
                exchange=None if candidate.security is None else candidate.security.get("exchange"),
                country=None if candidate.company is None else candidate.company.get("country"),
                sector=None if candidate.company is None else candidate.company.get("sector"),
                industry=None if candidate.company is None else candidate.company.get("industry"),
                security_type=None if candidate.security is None else candidate.security.get("security_type"),
                currency=None if candidate.security is None else candidate.security.get("currency"),
                active=None if candidate.security is None else candidate.security.get("active"),
                primary_listing=None if candidate.security is None else candidate.security.get("primary_listing"),
                market_cap=market_cap,
                share_price=metrics["latest_share_price"],
                average_daily_volume=metrics["average_daily_volume"],
                average_daily_dollar_volume=metrics["average_daily_dollar_volume"],
                price_history_days=metrics["price_history_days"],
                market_cap_bucket=bucket,
                included=included,
                exclusion_reasons=exclusion_reasons,
                data_quality=data_quality,
                confidence=confidence,
                source_references=source_references,
                generated_at=self.generated_at,
            )

            filter_results_by_ticker[symbol] = [result.to_dict() for result in filter_results]
            source_references_by_ticker[symbol] = source_references

            if included:
                included_records.append(record)
                if record.company_id:
                    seen_company_ids.add(record.company_id)
            else:
                excluded_records.append(record)

        summary_by_bucket = dict(Counter(record.market_cap_bucket for record in included_records))
        summary_by_sector = dict(Counter(record.sector or "unknown" for record in included_records))
        summary_by_exclusion_reason = dict(
            Counter(
                reason["reason_code"]
                for record in excluded_records
                for reason in record.exclusion_reasons
            )
        )

        audit_record = build_audit_record(
            universe_name=self.config.universe_name,
            generated_at=self.generated_at,
            config_used=self._config_dict(),
            seed_file_path=seed_path,
            provider_name=provider.provider_name,
            provider_status_summary=dict(provider_status_summary),
            total_candidates=len(symbols),
            included_count=len(included_records),
            excluded_count=len(excluded_records),
            inclusion_summary=summary_by_bucket,
            exclusion_summary=summary_by_exclusion_reason,
            filter_results_by_ticker=filter_results_by_ticker,
            source_references_by_ticker=source_references_by_ticker,
            warnings=sorted(set(warnings)),
            errors=errors,
        )

        output_paths: dict[str, str] = {}
        audit_path: str | None = None
        result = UniverseBuildResult(
            universe_name=self.config.universe_name,
            generated_at=self.generated_at,
            config_used=self._config_dict(),
            provider_name=provider.provider_name,
            total_candidates=len(symbols),
            included_count=len(included_records),
            excluded_count=len(excluded_records),
            included_records=included_records,
            excluded_records=excluded_records,
            summary_by_bucket=summary_by_bucket,
            summary_by_sector=summary_by_sector,
            summary_by_exclusion_reason=summary_by_exclusion_reason,
            warnings=sorted(set(warnings)),
            errors=errors,
            audit_path=audit_path,
            output_paths=output_paths,
            filter_results_by_ticker=filter_results_by_ticker,
            source_references_by_ticker=source_references_by_ticker,
        )

        if write_outputs:
            audit_path_obj = write_audit_file(audit_record, output_dir=self.output_dir)
            output_paths = self._write_outputs(result, audit_path_obj)
            result.audit_path = str(audit_path_obj)
            result.output_paths = output_paths

        return result

    def _get_provider(self, config: UniverseConfig):
        registry = build_default_registry()
        if config.provider_name == "mock":
            registry.register_provider(
                "mock",
                MockProvider(config={"extra_fixture_dir": str(UNIVERSE_DIR / "fixtures")}),
            )
        return registry.get_provider(config.provider_name)

    def _fetch_candidate(self, provider, symbol: str) -> tuple[UniverseCandidate, list[ProviderResult]]:
        company_result = provider.get_company_profile(symbol)
        security_result = provider.get_security(symbol)
        price_result = provider.get_price_history(symbol, "1900-01-01", "2999-12-31")
        provider_results = [company_result, security_result, price_result]
        provider_errors = [error for result in provider_results for error in result.errors]
        provider_warnings = [warning for result in provider_results for warning in result.warnings]
        price_history = price_result.data if price_result.success and isinstance(price_result.data, list) else []
        return (
            UniverseCandidate(
                ticker=symbol,
                company=company_result.data if company_result.success else None,
                security=security_result.data if security_result.success else None,
                price_history=price_history,
                company_result_status=company_result.status.value,
                security_result_status=security_result.status.value,
                price_result_status=price_result.status.value,
                provider_errors=provider_errors,
                provider_warnings=provider_warnings,
            ),
            provider_results,
        )

    def _apply_filters(
        self,
        candidate: UniverseCandidate,
        *,
        metrics: dict[str, Any],
        market_cap: float | None,
        data_quality: dict[str, Any],
        seen_company_ids: set[str],
    ) -> list[UniverseFilterResult]:
        filters = self.config.filters
        return [
            has_valid_ticker(candidate),
            has_valid_company_profile(candidate),
            has_valid_security_record(candidate),
            is_active_security(candidate, filters["active_only"]),
            is_allowed_security_type(candidate, filters["allowed_security_types"]),
            is_not_excluded_security_type(candidate, filters["excluded_security_types"]),
            is_allowed_exchange(candidate, filters["excluded_exchanges"], filters["allow_otc"]),
            is_primary_listing(candidate, filters["primary_listing_only"]),
            is_country_allowed(candidate, filters["country"]),
            passes_market_cap_range(
                market_cap,
                min_market_cap=filters["min_market_cap"],
                max_market_cap=filters["max_market_cap"],
                allow_missing_market_cap=filters["allow_missing_market_cap"],
            ),
            passes_min_share_price(metrics["latest_share_price"], filters["min_share_price"]),
            has_sufficient_price_history(metrics["price_history_days"], filters["min_price_history_days"]),
            passes_average_daily_dollar_volume(
                metrics["average_daily_dollar_volume"],
                min_average_daily_dollar_volume=filters["min_average_daily_dollar_volume"],
                allow_missing_volume=filters["allow_missing_volume"],
            ),
            no_duplicate_share_class_conflict(
                candidate,
                seen_company_ids,
                filters["allow_duplicate_share_classes"],
            ),
            has_acceptable_data_quality(data_quality),
        ]

    def _provider_filter_results(self, provider_results: list[ProviderResult]) -> list[UniverseFilterResult]:
        results: list[UniverseFilterResult] = []
        for result in provider_results:
            if result.status == ProviderStatus.NO_DATA:
                results.append(
                    UniverseFilterResult(
                        False,
                        "provider_no_data",
                        "Provider returned no data for a required universe input.",
                        result.request.capability.value if result.request else "unknown",
                        "provider success",
                    )
                )
            elif result.status == ProviderStatus.VALIDATION_ERROR:
                results.append(
                    UniverseFilterResult(
                        False,
                        "provider_validation_error",
                        "Provider returned data that failed schema validation.",
                        result.errors,
                        "valid Phase 1 schema record",
                    )
                )
        return results

    def _calculate_price_metrics(self, price_history: list[dict[str, Any]], filters: dict[str, Any]) -> dict[str, Any]:
        ordered = sorted(price_history, key=lambda record: record["date"])
        if not ordered:
            return {
                "latest_share_price": None,
                "average_daily_volume": None,
                "average_daily_dollar_volume": None,
                "price_history_days": 0,
            }
        lookback = ordered[-filters["average_volume_lookback_days"] :]
        latest = ordered[-1]
        latest_share_price = self._price_value(latest)
        volumes = [self._number_metric(record, "volume") for record in lookback]
        volumes = [value for value in volumes if value is not None]
        dollar_values = []
        for record in lookback:
            price = self._price_value(record)
            volume = self._number_metric(record, "volume")
            if price is not None and volume is not None:
                dollar_values.append(price * volume)
        return {
            "latest_share_price": latest_share_price,
            "average_daily_volume": sum(volumes) / len(volumes) if volumes else None,
            "average_daily_dollar_volume": sum(dollar_values) / len(dollar_values) if dollar_values else None,
            "price_history_days": len(ordered),
        }

    def _price_value(self, price_record: dict[str, Any]) -> float | None:
        return self._number_metric(price_record, "adjusted_close") or self._number_metric(price_record, "close")

    def _number_metric(self, record: dict[str, Any], field: str) -> float | None:
        metric = record.get(field)
        if not isinstance(metric, dict):
            return None
        value = metric.get("normalized_value", metric.get("reported_value"))
        return float(value) if value is not None else None

    def _metric_value(self, record: dict[str, Any] | None, field: str) -> float | None:
        if record is None:
            return None
        metric = record.get(field)
        if not isinstance(metric, dict):
            return None
        value = metric.get("normalized_value", metric.get("reported_value"))
        return float(value) if value is not None else None

    def _combined_data_quality(
        self,
        candidate: UniverseCandidate,
        provider_results: list[ProviderResult],
    ) -> dict[str, Any]:
        qualities = [result.data_quality for result in provider_results if isinstance(result.data_quality, dict)]
        statuses = [quality.get("quality_status", "unknown") for quality in qualities]
        validation_errors = [error for result in provider_results for error in result.errors]
        warnings = [warning for result in provider_results for warning in result.warnings]
        completeness_scores = [quality.get("completeness_score", 0) for quality in qualities]
        freshness_scores = [quality.get("freshness_score", 0) for quality in qualities]
        consistency_scores = [quality.get("consistency_score", 0) for quality in qualities]
        quality_status = "valid"
        if validation_errors:
            quality_status = "partial"
        if "invalid" in statuses:
            quality_status = "invalid"
        return {
            "quality_status": quality_status,
            "completeness_score": min(completeness_scores) if completeness_scores else 0,
            "freshness_score": min(freshness_scores) if freshness_scores else 0,
            "consistency_score": min(consistency_scores) if consistency_scores else 0,
            "validation_errors": validation_errors,
            "warnings": warnings,
            "stale": False,
            "missing_fields": self._missing_fields(candidate),
            "provider_conflicts": [],
            "last_validated_at": self.generated_at,
        }

    def _missing_fields(self, candidate: UniverseCandidate) -> list[str]:
        missing = []
        if candidate.company is None:
            missing.append("company_profile")
        if candidate.security is None:
            missing.append("security_record")
        if not candidate.price_history:
            missing.append("price_history")
        return missing

    def _combined_confidence(self, provider_results: list[ProviderResult]) -> float:
        confidences = [result.confidence for result in provider_results if result.confidence > 0]
        return min(confidences) if confidences else 0.0

    def _source_references(
        self,
        provider_results: list[ProviderResult],
        candidate: UniverseCandidate,
    ) -> list[dict[str, Any]]:
        references: list[dict[str, Any]] = []
        for result in provider_results:
            if result.source_reference:
                references.append(result.source_reference)
        if candidate.price_history:
            for record in candidate.price_history[:3]:
                if record.get("source_reference"):
                    references.append(record["source_reference"])
        unique: dict[str, dict[str, Any]] = {}
        for reference in references:
            unique[reference["source_id"]] = reference
        return list(unique.values())

    def _config_dict(self) -> dict[str, Any]:
        return asdict(self.config)

    def _write_outputs(self, result: UniverseBuildResult, audit_path: Path) -> dict[str, str]:
        output_dir = ensure_output_dir(self.output_dir)
        included_path = output_dir / "latest_universe.json"
        exclusions_path = output_dir / "latest_exclusions.json"
        summary_path = output_dir / "latest_summary.json"
        markdown_path = output_dir / "latest_universe.md"

        summary = {
            "generated_at": result.generated_at,
            "universe_name": result.universe_name,
            "total_candidates": result.total_candidates,
            "included_count": result.included_count,
            "excluded_count": result.excluded_count,
            "included_by_market_cap_bucket": result.summary_by_bucket,
            "included_by_sector": result.summary_by_sector,
            "excluded_by_reason": result.summary_by_exclusion_reason,
            "provider_name": result.provider_name,
            "config_used": result.config_used,
            "warnings": result.warnings,
            "errors": result.errors,
            "disclaimer": DISCLAIMER,
        }

        write_json(included_path, [record.to_dict() for record in result.included_records])
        write_json(exclusions_path, [record.to_dict() for record in result.excluded_records])
        write_json(summary_path, summary)
        write_text(markdown_path, self._markdown(result, summary))

        return {
            "latest_universe": str(included_path),
            "latest_exclusions": str(exclusions_path),
            "latest_summary": str(summary_path),
            "latest_universe_md": str(markdown_path),
            "audit": str(audit_path),
        }

    def _markdown(self, result: UniverseBuildResult, summary: dict[str, Any]) -> str:
        lines = [
            f"# {result.universe_name} Universe",
            "",
            f"Build timestamp: `{result.generated_at}`",
            f"Provider: `{result.provider_name}`",
            f"Included count: `{result.included_count}`",
            f"Excluded count: `{result.excluded_count}`",
            "",
            "## Config Summary",
            "",
            f"- Market cap range: `{self.config.filters['min_market_cap']}` to `{self.config.filters['max_market_cap']}`",
            f"- Minimum share price: `{self.config.filters['min_share_price']}`",
            f"- Minimum average daily dollar volume: `{self.config.filters['min_average_daily_dollar_volume']}`",
            f"- Minimum price history days: `{self.config.filters['min_price_history_days']}`",
            "",
            "## Included Securities",
            "",
            "| Ticker | Company | Sector | Market Cap Bucket | Price | Avg Dollar Volume |",
            "| --- | --- | --- | --- | ---: | ---: |",
        ]
        for record in result.included_records:
            lines.append(
                f"| {record.ticker} | {record.company_name} | {record.sector} | "
                f"{record.market_cap_bucket} | {record.share_price:.2f} | "
                f"{record.average_daily_dollar_volume:.2f} |"
            )
        lines.extend(["", "## Exclusion Summary", ""])
        for reason, count in sorted(result.summary_by_exclusion_reason.items()):
            lines.append(f"- `{reason}`: {count}")
        lines.extend(["", "## Warnings", ""])
        if result.warnings:
            lines.extend(f"- {warning}" for warning in result.warnings)
        else:
            lines.append("- None")
        lines.extend(["", "## Disclaimer", "", DISCLAIMER, ""])
        return "\n".join(lines)


def build_universe(
    config_path: str | Path = DEFAULT_CONFIG_PATH,
    *,
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    generated_at: str | None = None,
    write_outputs: bool = True,
) -> UniverseBuildResult:
    return UniverseBuilder(
        config_path=config_path,
        output_dir=output_dir,
        generated_at=generated_at,
    ).build(write_outputs=write_outputs)
