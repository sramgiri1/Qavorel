# AlphaHunter Evidence Package Generator

Phase 6 turns Phase 4 signals and Phase 5 Alpha Scores into auditable evidence packages. The goal is traceability: every claim in an evidence package must point back to a score component, signal, formula, raw input reference, or explicit missing-data entry.

Evidence packages are research support artifacts, not investment advice.

## Inputs

The builder reads:

- Phase 3 universe output: `projects/alphahunter/output/universe/latest_universe.json`
- Phase 4 signal output: `projects/alphahunter/output/signals/latest_signals.json`
- Phase 5 score output: `projects/alphahunter/output/scores/latest_scores.json`
- Phase 5 top score output: `projects/alphahunter/output/scores/top_50.json`
- Evidence config: `projects/alphahunter/evidence/config/evidence_config.example.json`

No provider API, API key, network request, agent workflow, or dashboard code is used in this phase.

## Evidence Package Schema

Each package validates against `projects/alphahunter/data/schemas/evidence_package.schema.json`.

Top-level package fields include:

- `linked_score_id`
- `positive_evidence`
- `negative_evidence`
- `neutral_evidence`
- `missing_data`
- `source_references`
- `raw_data_references`
- `derived_signal_ids`
- `score_component_references`
- `confidence`
- `data_quality`
- `audit_status`

The Phase 1 schema is the canonical contract. Phase 6 does not introduce a competing evidence schema.

## Evidence Items

Each evidence item includes:

- `evidence_id`
- `claim`
- `evidence_type`
- `source_reference`
- `raw_value`, when available
- `derived_value`, when available
- `confidence`
- `relevance`

Internal collectors may use detailed categories such as growth, technical, or valuation, but exported evidence item types stay within the Phase 1 schema enums.

## Collectors

Evidence is gathered by focused collectors under `collectors/`:

- `score_evidence_collector.py`
- `growth_evidence_collector.py`
- `acceleration_evidence_collector.py`
- `profitability_evidence_collector.py`
- `technical_evidence_collector.py`
- `volume_evidence_collector.py`
- `valuation_evidence_collector.py`
- `tailwind_evidence_collector.py`
- `risk_evidence_collector.py`
- `missing_data_collector.py`

Claims are generated from deterministic templates in `config/claim_templates.json`. No LLM-generated claims are used.

## Source Linking

`source_linker.py` connects evidence items to signal `source_inputs`, signal `source_reference` objects, and score component source references.

When a source reference is missing, the linker does not invent an external citation. It creates a low-reliability calculated placeholder, records the missing source, and lets the missing-data analyzer reduce confidence.

Source references are deduplicated before package output.

## Missing Data

`missing_data_analyzer.py` identifies:

- missing critical score inputs
- missing non-critical score inputs
- missing source references
- stale inputs
- structured signal errors
- unavailable formulas
- unavailable raw signal values
- validation warnings

Missing data is written explicitly to the package `missing_data` array and to the run audit.

## Confidence And Data Quality

Evidence package confidence starts from the linked score confidence. Missing data, stale inputs, structured errors, and validation failures are represented through `data_quality` and audit records rather than hidden.

If validation fails, the package is marked with `audit_status = failed`.

## Outputs

The builder writes:

- `projects/alphahunter/output/evidence/latest_evidence_index.json`
- `projects/alphahunter/output/evidence/latest_evidence_summary.json`
- `projects/alphahunter/output/evidence/latest_evidence_errors.json`
- `projects/alphahunter/output/evidence/latest_evidence_summary.md`
- `projects/alphahunter/output/evidence/audit_{timestamp}.json`
- `projects/alphahunter/output/evidence/packages/{ticker}_evidence.json`
- `projects/alphahunter/output/evidence/packages/{ticker}_evidence.md`

Per-ticker Markdown summaries include the linked score, component summary, positive evidence, negative evidence, missing data, source references, confidence, audit status, and disclaimer.

## Validation

`evidence_validator.py` checks:

- Phase 1 schema compliance
- linked score ID presence
- required evidence item fields
- source reference presence or explicit missing-source handling
- deduplicated source references
- valid audit status
- explicit missing-data representation
- prohibited recommendation language

Invalid packages are not silently passed.

## Run Evidence Generation

```bash
python3 projects/alphahunter/evidence/scripts/build_evidence_packages.py
```

Pass a config path to override the default:

```bash
python3 projects/alphahunter/evidence/scripts/build_evidence_packages.py projects/alphahunter/evidence/config/evidence_config.example.json
```

## Run Smoke Test

```bash
python3 projects/alphahunter/evidence/scripts/evidence_smoke_test.py
```

The smoke test uses existing mock Phase 3, Phase 4, and Phase 5 outputs and does not make network calls.

## Run Tests

```bash
python3 -m unittest discover projects/alphahunter/evidence/tests
```

## Future Use

Phase 10 can use evidence packages to verify whether scores and signals had historical usefulness before any research-agent layer writes narrative summaries. This keeps explanations tied to tested evidence instead of persuasive language.
