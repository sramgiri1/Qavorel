"""Integrate earnings OHLCV/technical refresh with the setup pipeline."""

from __future__ import annotations

from typing import Any

from .earnings_ohlcv_refresh import refresh_ohlcv_for_earnings_candidates
from .earnings_setup_quality import build_earnings_setup_diagnostics, write_earnings_setup_diagnostics
from .earnings_setup_types import EarningsSetupRefreshConfig
from .earnings_technical_refresh import rebuild_earnings_technicals


def prepare_earnings_setup_inputs(
    candidates: list[dict[str, Any]],
    *,
    plan_config: dict[str, Any],
    provider_config: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    prepared = [dict(row) for row in candidates]
    refresh_config = EarningsSetupRefreshConfig.from_config(plan_config)
    ohlcv_payload = refresh_ohlcv_for_earnings_candidates(prepared, plan_config=plan_config, provider_config=provider_config, refresh_config=refresh_config)
    technical_payload = rebuild_earnings_technicals(prepared)
    return prepared, ohlcv_payload, technical_payload


def finalize_earnings_setup_outputs(candidates: list[dict[str, Any]], *, ohlcv_payload: dict[str, Any] | None = None, technical_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    diagnostics = build_earnings_setup_diagnostics(candidates, ohlcv_payload=ohlcv_payload, technical_payload=technical_payload)
    paths = write_earnings_setup_diagnostics(diagnostics)
    diagnostics["output_paths"] = paths
    return diagnostics

