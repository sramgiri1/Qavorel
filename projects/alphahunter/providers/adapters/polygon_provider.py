"""Polygon provider stub.

TODO Phase 2+:
- Map Polygon ticker details, aggregate bars, news, and reference data.
- Preserve ticker, endpoint, and request metadata in source_reference.
- Normalize to canonical Phase 1 records before returning ProviderResult.
- Add rate-limit and authentication handling before enabling live calls.
"""

from __future__ import annotations

from base_provider import FutureProviderStub


class PolygonProvider(FutureProviderStub):
    provider_name = "polygon"
    display_name = "Polygon"
    supports_live_data = False
    requires_api_key = True
