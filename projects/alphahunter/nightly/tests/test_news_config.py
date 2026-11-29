from projects.alphahunter.nightly.news.news_config import load_catalyst_rules, load_news_config, news_enabled


def test_news_config_loads():
    config = load_news_config()
    assert config["news_system_name"] == "alphahunter_m14_news_catalyst_lite"
    assert config["limits"]["max_tickers"] == 50
    assert news_enabled({"use_news_catalyst_lite": True}, config)


def test_catalyst_rules_config_loads():
    rules = load_catalyst_rules()
    categories = {item["category_name"] for item in rules["categories"]}
    assert "product_launch" in categories
    assert "legal_regulatory_risk" in categories

