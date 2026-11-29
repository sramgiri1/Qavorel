# AlphaHunter Data Foundation

Phase 1 defines the canonical data layer for Nexus AlphaHunter. It creates normalized, auditable, reproducible schemas for market data, company data, research inputs, derived signals, scores, evidence packages, and research reports.

This phase does not fetch live data, integrate with providers, build agents, score stocks, execute trades, or create a dashboard.

## Schema Organization

Schemas live in `schemas/` and examples live in `examples/`.

Core entities:

- `company.schema.json`: operating company identity.
- `security.schema.json`: traded instrument linked to a company.
- `daily_price.schema.json`: daily OHLCV market data.
- `quarterly_fundamentals.schema.json`: quarterly reported financial metrics.
- `annual_fundamentals.schema.json`: annual reported financial metrics.
- `earnings_event.schema.json`: earnings release events and estimate comparisons.
- `earnings_transcript.schema.json`: transcript text with section, paragraph, and line citations.
- `news_event.schema.json`: normalized news and event metadata.
- `analyst_event.schema.json`: analyst action events.
- `institutional_holding.schema.json`: institutional ownership records.
- `insider_transaction.schema.json`: insider transaction records.
- `signal.schema.json`: derived research signal records.
- `score.schema.json`: reproducible score and component score records.
- `evidence_package.schema.json`: evidence supporting scores and reports.
- `research_report.schema.json`: human-readable reports with evidence links and disclaimers.
- `source_reference.schema.json`: reusable citation object.
- `data_quality.schema.json`: reusable validation, freshness, and conflict status object.

## Data Lineage

Every major entity includes common audit fields:

- `id`
- `schema_version`
- `created_at`
- `updated_at`
- `source_provider`
- `source_reference`
- `fetched_at`
- `confidence`
- `data_quality`
- `notes`

External and derived records keep source lineage through embedded `source_reference` objects. Financial metrics include period context, currency, unit, reported value, optional normalized value, and source references so downstream systems do not have to guess what a number means.

## Reproducible Scores

Scores are designed to be reproduced from stored inputs. A score must include:

- `component_scores`
- `raw_signal_values`
- `formulas_used`
- `score_version`
- `generated_at`
- `confidence`
- `data_quality`

The score schema does not permit opaque scores. Each component identifies formulas, input signals, and evidence references.

## Evidence Packages

Evidence packages prevent unsupported conclusions by linking research claims to:

- raw data references
- derived signal IDs
- score component references
- source references
- positive, negative, and neutral evidence
- missing data notes

Every evidence item must include a claim, evidence type, source reference, confidence, and relevance. Research reports cite evidence IDs and source references from the evidence package.

## Missing, Stale, and Conflicting Data

`data_quality.schema.json` represents validation state for every major object. It captures:

- quality status
- completeness score
- freshness score
- consistency score
- validation errors
- warnings
- stale status and stale reason
- missing fields
- provider conflicts
- last validation timestamp

Missing data should be represented explicitly instead of silently omitted from research conclusions.

## Provider Normalization

Future providers should normalize into these schemas rather than exposing provider-specific shapes directly to AlphaHunter components.

Provider adapters should:

- preserve the original provider identity in `source_provider`
- populate `source_reference` with durable source metadata
- record retrieval time in `fetched_at`
- map provider fields into canonical field names
- include data quality warnings for missing, stale, or conflicting fields
- avoid hard-coding a single provider as the only supported source

Provider adapters must not add trading functionality or generate buy, sell, hold, timing, allocation, or return-promise outputs.

## Validators

The repository does not currently define a Python dependency management pattern, so Phase 1 validators use only the Python standard library.

Run schema validation:

```bash
python3 projects/alphahunter/data/validators/validate_schema.py
```

Run example validation:

```bash
python3 projects/alphahunter/data/validators/validate_examples.py
```

The validators check schema syntax, local schema references, required audit fields, and example conformance to the matching schema.

## Tests

Run the Phase 1 tests with `unittest`:

```bash
python3 -m unittest discover -s projects/alphahunter/data/tests
```

The tests verify:

- required schema files exist
- required example files exist
- every example validates against its matching schema
- major entities include audit fields
- embedded source references validate
- evidence package claims include source references
- score objects include formulas and raw signal values
- research reports include disclaimer and human review status

## Guardrails

Phase 1 intentionally does not include:

- live provider integrations
- API keys
- live market data fetching
- stock scoring execution
- agents
- dashboards
- trading functionality
- buy, sell, hold, timing, allocation, or return-promise recommendations

