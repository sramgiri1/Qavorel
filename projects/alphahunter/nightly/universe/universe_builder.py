"""M9 universe builder."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .universe_cleanup import build_cleanup_suggestions
from .universe_config import load_universe_config, load_universe_rules
from .universe_enrichment import enrich_candidates
from .universe_filters import apply_universe_filters
from .universe_persistence import write_universe_outputs
from .universe_sources import load_source_records


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class UniverseBuilder:
    def __init__(self, config_path: str | Path | None = None, *, provider_router: Any | None = None, mock_enrichment: dict[str, dict[str, Any]] | None = None) -> None:
        self.config = load_universe_config(config_path)
        self.rules = load_universe_rules(self.config)
        self.provider_router = provider_router
        self.mock_enrichment = mock_enrichment
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def run(self) -> dict[str, Any]:
        generated_at = utc_now()
        candidates, duplicates, manual_include, manual_exclude, persistent = load_source_records(self.config)
        enriched, failures = enrich_candidates(self.config, candidates, self.provider_router, self.mock_enrichment)
        eligible: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        if duplicates:
            self.warnings.append(f"deduplicated {len(duplicates)} repeated source rows")
        for record in enriched:
            passed, exclusions = apply_universe_filters(record, self.config, self.rules)
            excluded.extend(exclusions)
            if passed:
                eligible.append(record)
        cleanup_suggestions = build_cleanup_suggestions(self.config, excluded, enriched, failures)
        summary = self._summary(generated_at, candidates, enriched, eligible, excluded, manual_include, manual_exclude, persistent, len(duplicates))
        payload = {
            "generated_at": generated_at,
            "universe_name": self.config.get("universe_name", "alphahunter_m9_expanded_universe"),
            "config": {key: value for key, value in self.config.items() if not key.startswith("_")},
            "eligible": eligible,
            "excluded": excluded,
            "enriched": enriched,
            "cleanup_suggestions": cleanup_suggestions,
            "summary": summary,
            "warnings": self.warnings,
            "errors": self.errors,
            "output_paths": {},
        }
        output_paths = write_universe_outputs(payload, self.config)
        payload["output_paths"] = output_paths
        return payload

    def _summary(
        self,
        generated_at: str,
        candidates: list[dict[str, Any]],
        enriched: list[dict[str, Any]],
        eligible: list[dict[str, Any]],
        excluded: list[dict[str, Any]],
        manual_include: dict[str, dict[str, Any]],
        manual_exclude: dict[str, dict[str, Any]],
        persistent: dict[str, dict[str, Any]],
        duplicate_count: int,
    ) -> dict[str, Any]:
        return {
            "generated_at": generated_at,
            "universe_name": self.config.get("universe_name", "alphahunter_m9_expanded_universe"),
            "source_symbol_count": len(candidates),
            "unique_symbol_count": len({item.get("ticker") for item in candidates}),
            "enriched_symbol_count": len(enriched),
            "eligible_count": len(eligible),
            "excluded_count": len(excluded),
            "final_universe_path": self.config["output"]["final_universe_csv"],
            "final_compat_universe_path": self.config["output"].get("final_compat_universe_csv"),
            "exclusion_counts_by_reason": dict(Counter(item.get("reason_code", "unknown") for item in excluded)),
            "sector_counts": dict(Counter(item.get("sector") or "unknown" for item in eligible)),
            "industry_counts": dict(Counter(item.get("industry") or "unknown" for item in eligible)),
            "market_cap_distribution": _market_cap_distribution(eligible),
            "liquidity_distribution": _liquidity_distribution(eligible),
            "provider_quality_distribution": dict(Counter(item.get("provider_quality_band") or "unknown" for item in eligible)),
            "manual_include_count": len(manual_include),
            "manual_exclude_count": len(manual_exclude),
            "persistent_exclusion_count": len(persistent),
            "duplicate_source_row_count": duplicate_count,
            "warnings": self.warnings + _sector_warnings(eligible, self.config),
            "errors": self.errors,
        }


def _market_cap_distribution(rows: list[dict[str, Any]]) -> dict[str, int]:
    buckets = {"missing": 0, "small": 0, "mid": 0, "large": 0, "mega": 0}
    for row in rows:
        value = row.get("market_cap")
        if not isinstance(value, (int, float)):
            buckets["missing"] += 1
        elif value < 2_000_000_000:
            buckets["small"] += 1
        elif value < 10_000_000_000:
            buckets["mid"] += 1
        elif value < 50_000_000_000:
            buckets["large"] += 1
        else:
            buckets["mega"] += 1
    return buckets


def _liquidity_distribution(rows: list[dict[str, Any]]) -> dict[str, int]:
    buckets = {"missing": 0, "below_5m": 0, "5m_to_25m": 0, "25m_to_100m": 0, "above_100m": 0}
    for row in rows:
        value = row.get("average_dollar_volume_30d")
        if not isinstance(value, (int, float)):
            buckets["missing"] += 1
        elif value < 5_000_000:
            buckets["below_5m"] += 1
        elif value < 25_000_000:
            buckets["5m_to_25m"] += 1
        elif value < 100_000_000:
            buckets["25m_to_100m"] += 1
        else:
            buckets["above_100m"] += 1
    return buckets


def _sector_warnings(rows: list[dict[str, Any]], config: dict[str, Any]) -> list[str]:
    settings = config.get("sector_coverage", {})
    if not settings.get("enabled", True) or not rows:
        return []
    total = len(rows)
    warnings = []
    counts = Counter(row.get("sector") or "unknown" for row in rows)
    for sector, count in counts.items():
        pct = count / total
        if pct > settings.get("warn_if_sector_above_percentage", 0.35):
            warnings.append(f"sector concentration warning: {sector} is {pct:.1%} of eligible universe")
        if sector != "unknown" and pct < settings.get("warn_if_sector_below_percentage", 0.02):
            warnings.append(f"sector coverage warning: {sector} is {pct:.1%} of eligible universe")
    return warnings
