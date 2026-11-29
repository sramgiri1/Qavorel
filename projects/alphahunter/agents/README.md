# AlphaHunter Research Agent Team

Phase 7 adds a deterministic research layer on top of the completed AlphaHunter pipeline. The agents convert structured outputs from signals, scoring, evidence packages, and backtests into balanced research artifacts for human review.

The agent team does not discover facts from imagination. It reads only stored AlphaHunter outputs, cites material claims, checks report safety, and routes final reports into a human review queue.

## Why Agents Come After Evidence and Backtesting

Agents are intentionally downstream of:

- Phase 4 signals, which provide reproducible calculations.
- Phase 5 Alpha Score v1, which turns signals into formula-based prioritization.
- Phase 6 evidence packages, which link claims to source references.
- Phase 10 backtests, which provide historical research context and bias warnings.

This order prevents narrative generation around untested or uncited signals. A report can only discuss a claim when the claim links to an evidence ID, score ID, signal ID, backtest result, audit record, source path, or explicit missing-data note.

## Agent Roles

- `SCOUT`: selects research candidates from scored and evidence-backed names using deterministic thresholds.
- `ANALYST`: creates a positive-case memo from cited evidence while acknowledging risks.
- `INVESTIGATOR`: challenges the setup with risk evidence, missing data, stale data, confidence concerns, and backtest limitations.
- `AUDITOR`: checks claims, citations, numbers, safety language, missing sections, and human review status.
- `ORACLE`: creates the balanced final research report only after analyst, investigator, and audit outputs exist.
- `RELAY`: creates founder-facing daily and weekly digests plus review queue summaries.

## Inputs

Default inputs are configured in `config/agent_config.example.json`:

- `projects/alphahunter/output/signals/latest_signals.json`
- `projects/alphahunter/output/scores/latest_scores.json`
- `projects/alphahunter/output/scores/top_50.json`
- `projects/alphahunter/output/evidence/latest_evidence_index.json`
- `projects/alphahunter/output/evidence/packages/{ticker}_evidence.json`
- `projects/alphahunter/output/backtests/latest_backtest_summary.json`
- `projects/alphahunter/output/backtests/latest_backtest_result.json`
- AlphaHunter risk, compliance, and human approval policy files

No provider payloads, live market data, model APIs, or API keys are required in Phase 7.

## Outputs

The runner writes to `projects/alphahunter/output/research/`:

- `latest_agent_run_summary.json`
- `latest_agent_run_errors.json`
- `latest_agent_run_summary.md`
- `audit_{timestamp}.json`
- `candidates/latest_candidate_slate.json`
- `candidates/latest_candidate_slate.md`
- `memos/{ticker}_analyst_memo.json`
- `memos/{ticker}_analyst_memo.md`
- `memos/{ticker}_investigator_memo.json`
- `memos/{ticker}_investigator_memo.md`
- `audits/{ticker}_audit_report.json`
- `audits/{ticker}_audit_report.md`
- `reports/{ticker}_research_report.json`
- `reports/{ticker}_research_report.md`
- `digests/latest_daily_digest.json`
- `digests/latest_daily_digest.md`
- `digests/latest_weekly_digest.json`
- `digests/latest_weekly_digest.md`
- `review_queue/latest_review_queue.json`
- `review_queue/{ticker}_review_item.json`

## Agent Contracts

Contracts live in `contracts/`. Every input contract includes task metadata, input paths, allowed sources, forbidden actions, guardrails, and human review policy. Every output contract includes claims, citations, evidence IDs, source paths, confidence, data quality, warnings, errors, banned-language checks, and human review status.

The contract helpers in `agent_contracts.py` build and validate required fields. The contracts are intentionally simple JSON Schema files so future `llm_ready` mode can enforce the same interface.

## Claim Checking

`claim_checker.py` validates that every material claim has evidence IDs or source paths. It verifies cited evidence IDs exist in the evidence package and flags numeric mismatches when numeric source values are provided.

Unsupported material claims cause the audit report to fail or require revision.

## Citation Checking

`citation_checker.py` validates that citations point to known evidence IDs, score IDs, signal IDs, or backtest records. It also deduplicates citations and returns a citation coverage score.

## Safety Checks

`report_safety.py` blocks recommendation language, guaranteed-return language, unsupported famous-winner comparisons, missing disclaimers, missing risk sections, missing missing-data sections, and missing backtest caveats.

The required Oracle disclaimer is explicitly allowed even though it contains words that would otherwise be banned:

`This report is for research purposes only and is not investment advice. It does not recommend buying, selling, or holding any security. Backtest results are hypothetical and do not guarantee future performance.`

Outside that required disclosure, the banned language list in `config/banned_language.json` is enforced.

## Human Review

`human_review.py` creates review records and queue entries. Oracle reports default to `required` review status. Reports are never marked approved automatically.

Human review is required when:

- An Oracle report is generated.
- Alpha Score exceeds the configured threshold.
- Confidence is below the configured threshold.
- Evidence audit status is not passed.
- Backtest bias warnings are high or critical.
- Unsupported claims are found.
- Critical data is missing.
- Recommendation-like language is detected.
- Risk penalty exceeds the configured severity threshold.
- Stale data is present.

## Deterministic Mode

Phase 7 runs in deterministic mode by default. Agent outputs are produced from stored JSON inputs, fixed templates, and rule-based checks. No LLM API call is needed.

## LLM-Ready Mode

Prompt files under `prompts/` define future model instructions. They require the model to use only provided context, cite material claims, include risks and missing data, avoid recommendation language, and follow output contracts exactly.

The interfaces are present, but tests and smoke tests do not require model credentials.

## Hallucination Controls

Agents avoid hallucination by:

- Reading only structured AlphaHunter outputs.
- Requiring evidence packages for SCOUT candidates.
- Requiring citations for material claims.
- Running claim and citation checks before final reporting.
- Blocking unsupported claims in AUDITOR.
- Separating positive case, negative case, risks, missing data, and backtest caveats.
- Sending final reports to human review.

## Run the Agent Chain

```bash
python3 projects/alphahunter/agents/scripts/run_research_agents.py
```

To pass a custom config:

```bash
python3 projects/alphahunter/agents/scripts/run_research_agents.py path/to/agent_config.json
```

## Run the Smoke Test

```bash
python3 projects/alphahunter/agents/scripts/agent_smoke_test.py
```

The smoke test patches socket creation to confirm no live network call is attempted.

## Run Tests

```bash
python3 -m unittest discover projects/alphahunter/agents/tests
```

## Not Investment Advice

Agent reports are research workflow artifacts only. They do not recommend buying, selling, or holding any security. They do not claim future returns. Final reports require human review before external use.

## Next Phase

Phase 8 Earnings Intelligence can enrich the evidence layer with structured earnings-call language, guidance changes, demand signals, backlog commentary, and management tone. The agent team can then consume those audited evidence items without changing its safety model.
