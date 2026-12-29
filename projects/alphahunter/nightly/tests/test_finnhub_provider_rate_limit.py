from __future__ import annotations

from unittest.mock import patch

from projects.alphahunter.nightly.providers.finnhub_provider import FinnhubProvider


def test_finnhub_provider_uses_shared_http_helper() -> None:
    provider = FinnhubProvider({"enabled": True, "api_key_env": "ALPHAHUNTER_FINNHUB_API_KEY"}, {})
    with patch.dict("os.environ", {"ALPHAHUNTER_FINNHUB_API_KEY": "test"}), patch(
        "projects.alphahunter.trading.finnhub_http.finnhub_get_json",
        side_effect=[
            {"name": "Test Systems Inc.", "finnhubIndustry": "Technology", "marketCapitalization": 1000, "shareOutstanding": 100},
            {"c": 10.5, "t": 1},
            {"metric": {"revenueGrowthTTMYoy": 0.2}},
        ],
    ) as mocked:
        result = provider.get_all_data("TEST")
    assert result.success
    assert mocked.call_count == 3
