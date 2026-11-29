"""Alpha Vantage provider stub.

TODO Phase 2+:
- Map overview, time series, income statement, balance sheet, cash flow, and news sentiment endpoints.
- Preserve endpoint metadata and provider request IDs in source_reference when available.
- Normalize records into Phase 1 schemas before returning ProviderResult.
- Add API-key and rate-limit handling before live integration.
"""

from __future__ import annotations

from base_provider import FutureProviderStub


class AlphaVantageProvider(FutureProviderStub):
    provider_name = "alpha_vantage"
    display_name = "Alpha Vantage"
    supports_live_data = False
    requires_api_key = True
