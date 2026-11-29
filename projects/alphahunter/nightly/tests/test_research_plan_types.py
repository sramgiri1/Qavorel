from projects.alphahunter.nightly.research_plans.research_plan_types import ResearchPlanCard


def test_research_plan_card_serializes():
    card = ResearchPlanCard(ticker="ABC", signal="BUY", current_price=10.0)
    payload = card.to_dict()
    assert payload["ticker"] == "ABC"
    assert payload["provider_calls_made"] == 0
    assert payload["local_only_mode"] is True

