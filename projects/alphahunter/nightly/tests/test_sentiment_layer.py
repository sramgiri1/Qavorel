from __future__ import annotations

from projects.alphahunter.automation.smart_profiles.profile_defaults import profile_definitions
from projects.alphahunter.nightly.sentiment.sector_mapping import sector_etf_for
from projects.alphahunter.nightly.sentiment.sentiment_gate import attach_sentiment_to_candidate
from projects.alphahunter.nightly.sentiment.sentiment_score import market_label, sector_label
from projects.alphahunter.nightly.sentiment.sentiment_types import MarketSentimentSnapshot, SectorSentimentSnapshot


def _market(label: str, score: float | None = 30.0, freshness: str = "fresh") -> MarketSentimentSnapshot:
    return MarketSentimentSnapshot(
        run_id="RUN",
        generated_at="2026-06-04T10:00:00Z",
        trading_session="regular",
        market_date="2026-06-04",
        provider_mode="test",
        quote_provider="fixture",
        data_freshness=freshness,
        market_sentiment_score=score,
        market_regime_label=label,
    )


def _sector(label: str, score: float | None = 30.0, freshness: str = "fresh") -> SectorSentimentSnapshot:
    return SectorSentimentSnapshot(
        run_id="RUN",
        generated_at="2026-06-04T10:00:00Z",
        sector_name="Information Technology",
        sector_etf="XLK",
        quote_provider="fixture",
        data_freshness=freshness,
        sector_sentiment_score=score,
        sector_regime_label=label,
    )


def test_sentiment_score_labels_cover_regimes():
    assert market_label(70) == "Strong Risk-On"
    assert market_label(30) == "Constructive"
    assert market_label(0) == "Mixed"
    assert market_label(-30) == "Risk-Off"
    assert market_label(-70) == "Severe Risk-Off"
    assert sector_label(70) == "Sector Leadership"
    assert sector_label(-70) == "Sector Severe Headwind"


def test_sector_map_defaults_to_spy_for_unknown_sector():
    assert sector_etf_for("Information Technology") == "XLK"
    assert sector_etf_for("Not A Sector") == "SPY"


def test_sandbox_conservative_blocks_severe_risk_off():
    row = {"ticker": "AAPL", "sector_name": "Information Technology"}
    evidence = attach_sentiment_to_candidate(
        row,
        execution_mode="sandbox_place",
        config={"_sentiment_risk_mode": "conservative"},
        market_snapshot=_market("Severe Risk-Off", -80),
        sector_snapshot=_sector("Sector Supportive", 35),
    )
    assert evidence.sentiment_gate_status == "blocked"
    assert "Severe Risk-Off" in evidence.sentiment_gate_reason
    assert row["sentiment_gate_status"] == "blocked"


def test_sandbox_conservative_blocks_sector_severe_headwind():
    row = {"ticker": "AAPL", "sector_name": "Information Technology"}
    evidence = attach_sentiment_to_candidate(
        row,
        execution_mode="sandbox_place",
        config={"_sentiment_risk_mode": "conservative"},
        market_snapshot=_market("Constructive", 35),
        sector_snapshot=_sector("Sector Severe Headwind", -80),
    )
    assert evidence.sentiment_gate_status == "blocked"
    assert "Sector" in evidence.sentiment_gate_reason


def test_unknown_sentiment_warns_for_sandbox_by_default():
    row = {"ticker": "AAPL", "sector_name": "Information Technology"}
    evidence = attach_sentiment_to_candidate(
        row,
        execution_mode="sandbox_place",
        config={"_sentiment_risk_mode": "conservative"},
        market_snapshot=_market("Unknown", None, "unavailable"),
        sector_snapshot=None,
    )
    assert evidence.sentiment_gate_status == "warning"
    assert evidence.unavailable_reason == "unknown_sentiment"


def test_strict_sandbox_sentiment_blocks_unknown_or_unfresh():
    row = {"ticker": "AAPL", "sector_name": "Information Technology"}
    evidence = attach_sentiment_to_candidate(
        row,
        execution_mode="sandbox_place",
        config={"_require_fresh_sentiment_for_sandbox": True},
        market_snapshot=_market("Unknown", None, "unavailable"),
        sector_snapshot=None,
    )
    assert evidence.sentiment_gate_status == "blocked"
    assert evidence.unavailable_reason == "unknown_sentiment_strict_block"


def test_earnings_sentiment_does_not_override_event_risk_path():
    row = {"ticker": "AAPL", "sector_name": "Information Technology"}
    evidence = attach_sentiment_to_candidate(
        row,
        execution_mode="earnings",
        config={"_sentiment_risk_mode": "conservative"},
        market_snapshot=_market("Severe Risk-Off", -80),
        sector_snapshot=_sector("Sector Severe Headwind", -80),
    )
    assert evidence.sentiment_gate_status in {"penalized", "warning"}
    assert evidence.sentiment_evidence_required is False


def test_smart_profiles_enable_sentiment_by_default():
    profiles = profile_definitions()
    for name in ["research-5", "sandbox-preview-5", "sandbox-5", "earnings-tomorrow", "portfolio", "prod-preview-1", "live-canary-dry-run"]:
        profile = profiles[name]
        assert profile.sentiment_defaults["market_sentiment"] is True
        assert profile.sentiment_defaults["sector_sentiment"] is True
