from projects.alphahunter.nightly.production_hygiene import filter_fixture_records, is_fixture_ticker


def test_fixture_ticker_detection_blocks_test_and_mock_prefix():
    assert is_fixture_ticker("TEST")
    assert is_fixture_ticker("MOCKANY")
    assert not is_fixture_ticker("AAPL")


def test_fixture_records_filtered_in_forced_production_mode():
    records = [{"ticker": "TEST"}, {"ticker": "MOCKA"}, {"ticker": "AAPL"}]
    clean, warnings = filter_fixture_records(records, config={"force_production_hygiene": True}, context="test")
    assert [item["ticker"] for item in clean] == ["AAPL"]
    assert len(warnings) == 2

