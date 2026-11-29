# AlphaHunter Provider Abstraction Layer

Phase 2 defines the provider abstraction layer for Nexus AlphaHunter. It lets future components request normalized company, security, price, fundamentals, earnings, transcript, news, analyst, institution, and insider data without depending on any vendor-specific API shape.

This phase does not fetch live financial data, require API keys, score stocks, run agents, build dashboards, execute trades, or generate recommendations.

## Why Providers Are Abstracted

Downstream AlphaHunter systems must not use raw provider payloads. Vendor APIs differ in field names, timestamp formats, identifiers, adjustment policies, licensing metadata, and error behavior. The provider layer absorbs those differences and returns only canonical Phase 1 schema records.

Provider-specific formats stop inside `adapters/`. Public provider methods return `ProviderResult` objects containing normalized data.

## Provider Interface

All providers implement `AlphaHunterProvider` from `base_provider.py`:

- `get_company_profile(symbol)`
- `get_security(symbol)`
- `get_price_history(symbol, start_date, end_date)`
- `get_quarterly_fundamentals(symbol)`
- `get_annual_fundamentals(symbol)`
- `get_earnings_events(symbol)`
- `get_earnings_transcripts(symbol)`
- `get_news(symbol, start_date, end_date)`
- `get_analyst_events(symbol)`
- `get_institutional_holdings(symbol)`
- `get_insider_transactions(symbol)`

Every method returns data normalized to the matching Phase 1 schema.

## ProviderResult

`ProviderResult` is defined in `provider_types.py` and includes:

- `success`
- `status`
- `provider_name`
- `data`
- `errors`
- `warnings`
- `fetched_at`
- `source_reference`
- `confidence`
- `data_quality`
- `raw_record_count`
- `normalized_record_count`
- `request`

Provider methods should return structured errors instead of raw exceptions. Validation failures return `status = validation_error`. Future live adapters return `status = not_implemented` until their integrations are explicitly built.

## Provider Registry

`provider_registry.py` supports:

- `register_provider(name, provider_instance)`
- `get_provider(name)`
- `list_providers()`
- `list_capabilities(provider_name)`
- `find_providers_for_capability(capability)`
- `get_default_provider()`
- `load_from_config(config_path)`

The Phase 2 default provider is `mock`.

Example:

```python
from provider_registry import build_default_registry

registry = build_default_registry()
provider = registry.get_default_provider()
result = provider.get_company_profile("TEST")
```

## Mock Provider

`adapters/mock_provider.py` is fully functional offline and uses fixtures from `fixtures/`.

It supports the fake ticker `TEST` for:

- company profile
- security
- price history
- quarterly fundamentals
- annual fundamentals
- earnings events
- earnings transcripts
- news
- analyst events
- institutional holdings
- insider transactions

Unknown tickers return `ProviderResult` with `success = false`, `status = no_data`, structured errors, and empty data for list methods.

## Future Providers

The following adapters exist as clean stubs:

- Financial Modeling Prep
- Finnhub
- Polygon
- Alpha Vantage
- SEC EDGAR
- Manual CSV

They define provider names, configuration hooks, capabilities, and TODOs for future live implementation. They do not make network calls in Phase 2.

Future adapters must:

- accept provider configuration without hard-coded secrets
- keep raw payloads private to the adapter
- normalize records through `normalization/`
- build `source_reference` and `data_quality`
- validate normalized records against Phase 1 schemas
- return structured `ProviderResult` errors

## Source References

`normalization/source_reference_builder.py` creates source references matching `data/schemas/source_reference.schema.json`.

Mock data uses:

- `source_provider = mock`
- source types such as `manual_upload`, `exchange_data`, `sec_filing`, and `calculated`
- fixture retrieval timestamps
- reliability scores below or equal to `1.0`
- notes stating that data is mock fixture data

For future API providers, adapters should map endpoint names, document IDs, source URLs, retrieval timestamps, publication timestamps, and filing accession numbers when available.

## Data Quality

`normalization/data_quality_builder.py` creates data quality objects matching `data/schemas/data_quality.schema.json`.

Data quality captures:

- completeness
- freshness
- consistency
- validation errors
- warnings
- stale status
- missing fields
- provider conflicts
- validation timestamp

Provider outputs must not silently ignore missing or invalid data.

## Schema Validation

`normalization/schema_validator.py` reuses the Phase 1 validator logic. Mock provider outputs validate against the Phase 1 schemas before being returned as successful results.

If validation fails:

- `success = false`
- `status = validation_error`
- `errors` contains validation details
- bad records are not returned as successful normalized data

## Configuration

Use `provider_config.example.json` as the template for future configuration. It contains environment variable names only, such as:

```json
{
  "fmp": {
    "enabled": false,
    "api_key_env": "FMP_API_KEY"
  }
}
```

Do not create or commit a real `provider_config.json` with secrets.

## Run Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s projects/alphahunter/providers/tests
```

## Run Smoke Test

```bash
PYTHONDONTWRITEBYTECODE=1 python3 projects/alphahunter/providers/scripts/provider_smoke_test.py
```

The smoke test loads the default mock provider, fetches every supported data type for `TEST`, validates normalized outputs, and prints a pass/fail summary.

## Phase 2 Guardrails

Phase 2 intentionally does not include:

- live API calls
- API keys
- real provider integrations
- trading functionality
- buy, sell, hold, timing, allocation, or return-promise outputs
- scoring execution
- signal generation
- agents
- dashboards

