"""Manual CSV provider stub for offline research and backtesting datasets.

TODO Phase 2+:
- Define CSV templates for company profiles, price history, fundamentals, news, insiders, and holders.
- Add local file discovery and schema-aware CSV parsing.
- Preserve file path, row number, checksum, and import timestamp in source_reference.
- Normalize rows into Phase 1 schemas and return structured validation errors for bad rows.
"""

from __future__ import annotations

from base_provider import FutureProviderStub


class ManualCSVProvider(FutureProviderStub):
    provider_name = "manual_csv"
    display_name = "Manual CSV"
    supports_live_data = False
    requires_api_key = False
