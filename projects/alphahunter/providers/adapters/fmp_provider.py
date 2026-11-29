"""Financial Modeling Prep provider stub.

TODO Phase 2+:
- Map FMP profile, quote, price, financial statement, earnings, analyst, and holder endpoints.
- Populate source URL and endpoint metadata in source_reference.
- Normalize all responses into Phase 1 schemas before returning ProviderResult.
- Add rate-limit and authentication handling without exposing raw provider payloads downstream.
"""

from __future__ import annotations

from base_provider import FutureProviderStub


class FMPProvider(FutureProviderStub):
    provider_name = "fmp"
    display_name = "Financial Modeling Prep"
    supports_live_data = False
    requires_api_key = True
