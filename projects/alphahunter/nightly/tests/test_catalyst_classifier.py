import pytest

from projects.alphahunter.nightly.news.catalyst_classifier import classify_news_item
from projects.alphahunter.nightly.news.news_config import load_catalyst_rules
from projects.alphahunter.nightly.news.news_types import NormalizedNewsItem


@pytest.mark.parametrize(
    ("title", "category"),
    [
        ("Test launches next generation platform", "product_launch"),
        ("Test announces partnership with cloud vendor", "partnership"),
        ("Test awarded multi-year contract", "customer_win_contract"),
        ("Test raises guidance on strong demand", "guidance_positive"),
        ("Test lowers guidance due to weak demand", "guidance_negative"),
        ("Analyst upgrade and price target raised for Test", "analyst_positive"),
        ("Test earnings beat expectations", "earnings_positive"),
        ("Test faces SEC investigation", "legal_regulatory_risk"),
        ("Test announces secondary offering", "financing_dilution_risk"),
    ],
)
def test_catalyst_classifier_detects_categories(title, category):
    item = classify_news_item(NormalizedNewsItem(news_id="n", ticker="TEST", title=title), load_catalyst_rules())
    assert category in item.catalyst_categories

