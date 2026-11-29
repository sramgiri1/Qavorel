"""Finnhub provider stub.

TODO Phase 2+:
- Map Finnhub company profile, candles, fundamentals, earnings, news, and insider endpoints.
- Preserve endpoint/document IDs in source_reference.
- Normalize to Phase 1 schemas only; do not leak Finnhub response shapes downstream.
- Add API-key, rate-limit, and validation handling before enabling live calls.
"""

from __future__ import annotations

from base_provider import FutureProviderStub


class FinnhubProvider(FutureProviderStub):
    provider_name = "finnhub"
    display_name = "Finnhub"
    supports_live_data = False
    requires_api_key = True
