"""Integration helpers for global market and sector sentiment."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from projects.alphahunter.broker.broker_redaction import redact
from projects.alphahunter.branding.brand import brand_metadata

from .market_sentiment import compute_market_sentiment
from .sector_mapping import sector_from_candidate
from .sector_sentiment import compute_sector_sentiment
from .sentiment_config import SentimentConfig, sentiment_config_from_runtime
from .sentiment_gate import attach_sentiment_to_candidate, sentiment_enabled_for_execution_mode
from .sentiment_quality import sentiment_quality_payload
from .sentiment_renderer import (
    render_market_sentiment_html,
    render_sector_sentiment_html,
    render_sentiment_diagnostics_html,
    render_sentiment_gate_html,
)
from .sentiment_types import CandidateSentimentEvidence, MarketSentimentSnapshot, SectorSentimentSnapshot

OUT = Path("projects/alphahunter/output/nightly/sentiment")


class SentimentRuntime:
    """Cached sentiment context for one Qavorel run."""

    def __init__(self, *, run_id: str, config: dict[str, Any] | SentimentConfig | None = None) -> None:
        self.run_id = run_id
        self.config = config if isinstance(config, SentimentConfig) else sentiment_config_from_runtime(config or {})
        self.market_snapshot: MarketSentimentSnapshot | None = None
        self.sector_snapshots: dict[str, SectorSentimentSnapshot] = {}

    def market(self) -> MarketSentimentSnapshot:
        if self.market_snapshot is None:
            self.market_snapshot = compute_market_sentiment(
                run_id=self.run_id,
                provider_mode=self.config.provider_mode,
                provider=self.config.sentiment_provider,
            )
        return self.market_snapshot

    def sector(self, sector_name: str) -> SectorSentimentSnapshot:
        key = str(sector_name or "Unknown")
        if key not in self.sector_snapshots:
            self.sector_snapshots[key] = compute_sector_sentiment(
                key,
                run_id=self.run_id,
                market_snapshot=self.market(),
                provider_mode=self.config.provider_mode,
            )
        return self.sector_snapshots[key]

    def attach(self, row: dict[str, Any], *, execution_mode: str) -> CandidateSentimentEvidence:
        sector_name = sector_from_candidate(row)
        return attach_sentiment_to_candidate(
            row,
            execution_mode=execution_mode,
            config=self.config,
            market_snapshot=self.market(),
            sector_snapshot=self.sector(sector_name),
        )

    def write_outputs(self, candidates: list[dict[str, Any]] | None = None) -> dict[str, str]:
        return write_sentiment_outputs(
            market=self.market(),
            sectors=list(self.sector_snapshots.values()),
            candidates=candidates or [],
            config=self.config,
        )


def apply_sentiment_to_candidates(
    candidates: list[dict[str, Any]],
    *,
    run_id: str,
    execution_mode: str,
    config: dict[str, Any] | None = None,
    runtime: SentimentRuntime | None = None,
    write_outputs: bool = True,
) -> list[CandidateSentimentEvidence]:
    if not sentiment_enabled_for_execution_mode(execution_mode, config):
        return []
    ctx = runtime or SentimentRuntime(run_id=run_id, config=config)
    evidences: list[CandidateSentimentEvidence] = []
    rows: list[dict[str, Any]] = []
    for item in candidates:
        row = item.get("row") if isinstance(item, dict) and isinstance(item.get("row"), dict) else item if isinstance(item, dict) else None
        if not isinstance(row, dict):
            continue
        evidences.append(ctx.attach(row, execution_mode=execution_mode))
        rows.append(row)
    if write_outputs:
        ctx.write_outputs(rows)
    return evidences


def run_sentiment_output_only(config: dict[str, Any], *, run_id: str) -> dict[str, Any]:
    runtime = SentimentRuntime(run_id=run_id, config=config)
    market = runtime.market()
    common_sectors = [
        "Information Technology",
        "Communication Services",
        "Consumer Discretionary",
        "Consumer Staples",
        "Health Care",
        "Financials",
        "Industrials",
        "Energy",
        "Utilities",
        "Materials",
        "Real Estate",
    ]
    for sector in common_sectors:
        runtime.sector(sector)
    paths = runtime.write_outputs([])
    return {
        **brand_metadata(),
        "status": "sentiment_output_only",
        "run_id": run_id,
        "market": market.to_dict(),
        "sectors": [item.to_dict() for item in runtime.sector_snapshots.values()],
        "output_paths": paths,
        "scanner_invoked": False,
        "broker_call_occurred": False,
        "preview_occurred": False,
        "place_occurred": False,
    }


def write_sentiment_outputs(
    *,
    market: MarketSentimentSnapshot,
    sectors: list[SectorSentimentSnapshot],
    candidates: list[dict[str, Any]],
    config: SentimentConfig,
) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    market_payload = {**brand_metadata(), **market.to_dict()}
    sector_payload = {**brand_metadata(), "run_id": market.run_id, "generated_at": market.generated_at, "sectors": [item.to_dict() for item in sectors]}
    gate_candidates = [row.get("sentiment_evidence", row) for row in candidates]
    gate_payload = {**brand_metadata(), "run_id": market.run_id, "generated_at": market.generated_at, "candidates": gate_candidates}
    diagnostics = {
        **brand_metadata(),
        "run_id": market.run_id,
        "generated_at": market.generated_at,
        "symbols_fetched": _symbols_from_sectors(sectors),
        "providers_used": sorted({market.quote_provider, *[item.quote_provider for item in sectors]}),
        "market_score_components": {
            "breadth": market.market_breadth_score,
            "risk_on": market.risk_on_score,
            "volatility": market.volatility_score,
            "headline": market.headline_score,
        },
        "sector_score_components": {item.sector_name: {"score": item.sector_sentiment_score, "relative_5d": item.sector_vs_spy_5d} for item in sectors},
        "sector_map_coverage": len([item for item in sectors if item.sector_regime_label != "Unknown"]),
        "candidates_blocked_by_sentiment": len([item for item in gate_candidates if isinstance(item, dict) and item.get("sentiment_gate_status") == "blocked"]),
        "candidates_warned_by_sentiment": len([item for item in gate_candidates if isinstance(item, dict) and item.get("sentiment_gate_status") == "warning"]),
        "candidates_penalized_by_sentiment": len([item for item in gate_candidates if isinstance(item, dict) and item.get("sentiment_gate_status") == "penalized"]),
        "candidates_boosted_by_sentiment": len([item for item in gate_candidates if isinstance(item, dict) and float(item.get("sentiment_boost") or 0) > 0]),
        "config": config.to_dict(),
        "quality": sentiment_quality_payload(gate_payload),
        "warnings": market.warnings + [warning for sector in sectors for warning in sector.warnings],
        "errors": market.errors + [error for sector in sectors for error in sector.errors],
    }
    paths = {
        "market_json": OUT / "latest_market_sentiment.json",
        "market_html": OUT / "latest_market_sentiment.html",
        "sector_json": OUT / "latest_sector_sentiment.json",
        "sector_html": OUT / "latest_sector_sentiment.html",
        "gate_json": OUT / "latest_sentiment_gate.json",
        "gate_html": OUT / "latest_sentiment_gate.html",
        "diagnostics_json": OUT / "latest_sentiment_diagnostics.json",
        "diagnostics_html": OUT / "latest_sentiment_diagnostics.html",
    }
    safe_market = redact(market_payload)
    safe_sector = redact(sector_payload)
    safe_gate = redact(gate_payload)
    safe_diag = redact(diagnostics)
    paths["market_json"].write_text(json.dumps(safe_market, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["market_html"].write_text(render_market_sentiment_html(safe_market), encoding="utf-8")
    paths["sector_json"].write_text(json.dumps(safe_sector, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["sector_html"].write_text(render_sector_sentiment_html(safe_sector), encoding="utf-8")
    paths["gate_json"].write_text(json.dumps(safe_gate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["gate_html"].write_text(render_sentiment_gate_html(safe_gate), encoding="utf-8")
    paths["diagnostics_json"].write_text(json.dumps(safe_diag, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths["diagnostics_html"].write_text(render_sentiment_diagnostics_html(safe_diag), encoding="utf-8")
    return {key: str(value) for key, value in paths.items()}


def _symbols_from_sectors(sectors: list[SectorSentimentSnapshot]) -> list[str]:
    return sorted({"SPY", "QQQ", "IWM", "DIA", "^VIX", *[item.sector_etf for item in sectors]})
