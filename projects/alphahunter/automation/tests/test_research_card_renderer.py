from projects.alphahunter.automation.digest.research_card_renderer import (
    render_research_card_email_html,
    render_research_card_static_html,
    research_card_from_emerging_leader,
    research_card_from_sp500_setup,
)
from projects.alphahunter.automation.digest.research_card_types import QavorelResearchCard


def _sp500_setup() -> dict:
    return {
        "rank": 1,
        "ticker": "BWA",
        "company_name": "BorgWarner",
        "sector": "Consumer Discretionary",
        "signal": "WATCH",
        "setup_type": "Balanced Setup",
        "plan_status": "Entry Zone Active",
        "current_price": 71.82,
        "entry_zone": "$70.00 - $72.00",
        "target_1": 76.0,
        "target_2": 82.0,
        "invalidation": 68.0,
        "reward_risk": "2.00R",
        "time_horizon": "5-21 trading days",
        "activation_trigger": "Review while price remains inside entry zone.",
        "activation_trigger_bullets": ["Current price is inside the preferred entry zone."],
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "relative_strength": "Mixed, longer-term outperforming peer group",
        "setup_quality_band": "Good",
        "setup_quality_score": 82,
        "event_risk_label": "Event data unavailable",
        "price_freshness": "Fresh",
        "price_vs_entry_bullets": ["Current price is inside the preferred entry zone."],
        "top5_selection_bullets": ["Complete research plan available."],
        "thesis_bullets": ["Price is inside the preferred entry zone."],
        "why_watch_not_buy_bullets": ["Directional signal has not upgraded to Buy."],
        "review_signals": ["Reassess near Target 1."],
        "caution_bullets": ["Confirm latest price before use."],
        "data_freshness_bullets": ["Price data: Fresh."],
        "next_check_bullets": ["Check price remains in entry zone."],
    }


def _emerging_leader() -> dict:
    return {
        "rank": 1,
        "ticker": "SMCI",
        "company_name": "Super Micro Computer",
        "sector": "Information Technology",
        "theme": "AI Infrastructure / Datacenter Hardware",
        "pre_breakout_stage": "Tight consolidation",
        "setup_type": "Pre-Breakout Base",
        "current_price": 46.09,
        "breakout_level": 50.0,
        "distance_to_breakout_pct": 8.5,
        "entry_zone": "$50.20 - $51.40",
        "trigger_price": 50.2,
        "target_1": 56.0,
        "target_2": 62.0,
        "invalidation_level": 44.0,
        "reward_risk": "2.10R",
        "reward_risk_from_current": 1.2,
        "time_horizon": "5-21 trading days",
        "activation_trigger": "Close above breakout level on above-normal volume.",
        "activation_trigger_bullets": ["Price must close above the breakout level."],
        "atr_check": "Realistic",
        "volume_confirmation": "Positive",
        "accumulation_label": "Positive accumulation",
        "relative_strength": "Outperforming",
        "emerging_score": 84,
        "event_risk_label": "Event data unavailable",
        "data_freshness": "saved local OHLCV",
        "why_emerging_bullets": ["Base quality is constructive."],
        "thesis_bullets": ["Relative strength remains constructive before breakout."],
        "review_signals": ["Setup improves if breakout occurs on above-normal volume."],
        "caution_bullets": ["Setup has not triggered yet."],
        "next_check_bullets": ["Watch breakout level."],
    }


def test_shared_research_card_type_exists():
    card = QavorelResearchCard(card_kind="sp500_setup", ticker="BWA")
    assert card.card_kind == "sp500_setup"
    assert card.ticker == "BWA"


def test_sp500_setup_converts_and_renders_shared_sections():
    card = research_card_from_sp500_setup(_sp500_setup())
    html = render_research_card_email_html(card)

    assert card.card_kind == "sp500_setup"
    assert 'data-research-card-kind="sp500_setup"' in html
    assert "Plan Snapshot" in html
    assert "Price vs Entry" in html
    assert "Activation Trigger" in html
    assert "Reward/Risk" in html
    assert "Setup Quality" in html
    assert "Why This Made Top 5" in html
    assert "The Thesis" in html
    assert "Why Watch, Not Buy" in html
    assert "Review Signals" in html
    assert "Caution" in html
    assert "Event Risk" in html
    assert "Data Freshness" in html


def test_emerging_leader_converts_and_renders_same_pattern():
    card = research_card_from_emerging_leader(_emerging_leader())
    html = render_research_card_email_html(card)

    assert card.card_kind == "emerging_leader"
    assert 'data-research-card-kind="emerging_leader"' in html
    assert "Plan Snapshot" in html
    assert "Price vs Breakout / Entry" in html
    assert "Breakout Level" in html
    assert "Distance to Breakout" in html
    assert "Activation Trigger" in html
    assert "Reward/Risk" in html
    assert "Setup Quality" in html
    assert "Why This Surfaced" in html
    assert "The Thesis" in html
    assert "Why Watch-First" in html
    assert "Review Signals" in html
    assert "Caution" in html
    assert "Event Risk" in html
    assert "Data Freshness" in html


def test_static_renderer_uses_metric_panel_for_both_card_types():
    setup_html = render_research_card_static_html(research_card_from_sp500_setup(_sp500_setup()))
    emerging_html = render_research_card_static_html(research_card_from_emerging_leader(_emerging_leader()))

    assert "qavorel-metric-panel" in setup_html
    assert "qavorel-metric-panel" in emerging_html
    assert "Why It Matters" not in emerging_html

