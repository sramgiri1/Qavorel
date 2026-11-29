"""SEC provider stub.

TODO Phase 2+:
- Add CIK mapping and ticker resolution.
- Support company facts, 10-K, 10-Q, 8-K, Form 4, and institutional filings where applicable.
- Preserve accession numbers and construct durable filing URLs in source_reference.
- Normalize XBRL facts into Phase 1 fundamentals and insider transaction schemas.
- Implement SEC user-agent configuration and conservative rate-limit policy.
- Do not fetch SEC data until live integration is explicitly approved.
"""

from __future__ import annotations

from base_provider import FutureProviderStub


class SECProvider(FutureProviderStub):
    provider_name = "sec"
    display_name = "SEC EDGAR"
    supports_live_data = False
    requires_api_key = False
