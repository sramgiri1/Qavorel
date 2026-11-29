"""Sector, industry, and tailwind concentration diagnostics."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .calibration_types import SectorDiagnostic


def build_sector_diagnostics(candidates: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    thresholds = config.get("thresholds", {})
    max_sector = float(thresholds.get("maximum_sector_concentration_top_25", 0.35))
    total = max(len(candidates), 1)
    sectors = Counter(item.get("signals", {}).get("sector") or "unknown" for item in candidates)
    industries = Counter(item.get("signals", {}).get("industry") or "unknown" for item in candidates)
    tailwinds = Counter(item.get("tailwind", {}).get("category", "none_or_unknown") for item in candidates)
    sector_rows = [_diagnostic("sector", name, count, total, max_sector) for name, count in sectors.most_common()]
    industry_rows = [_diagnostic("industry", name, count, total, 0.25) for name, count in industries.most_common()]
    tailwind_rows = [_diagnostic("tailwind", name, count, total, 1.0) for name, count in tailwinds.most_common()]
    warnings = [row.warning for row in [*sector_rows, *industry_rows] if row.warning]
    if len(tailwinds) == 1 and candidates:
        warnings.append("all_candidates_share_one_tailwind_category")
    if sectors.get("unknown", 0) / total > 0.25:
        warnings.append("sector_data_missing_for_many_candidates")
    return {
        "sector_diagnostics": [row.to_dict() for row in sector_rows],
        "industry_diagnostics": [row.to_dict() for row in industry_rows],
        "tailwind_diagnostics": [row.to_dict() for row in tailwind_rows],
        "warnings": warnings,
    }


def _diagnostic(group_type: str, name: str, count: int, total: int, limit: float) -> SectorDiagnostic:
    percentage = count / total if total else 0.0
    warning = None
    if group_type == "sector" and percentage > limit:
        warning = "sector_concentration_above_threshold"
    if group_type == "industry" and percentage > limit:
        warning = "industry_concentration_above_threshold"
    return SectorDiagnostic(group_type, name, count, round(percentage, 3), warning)

