from projects.alphahunter.nightly.news.catalyst_rules import risk_categories, rules_by_category
from projects.alphahunter.nightly.news.news_config import load_catalyst_rules


def test_catalyst_rules_lookup_helpers():
    rules = load_catalyst_rules()
    by_category = rules_by_category(rules)
    assert by_category["customer_win_contract"]["materiality_default"] >= 0.6
    assert "legal_regulatory_risk" in risk_categories(rules)

