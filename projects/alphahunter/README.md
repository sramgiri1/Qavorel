# Qavorel

Qavorel is an enterprise-grade market intelligence and research execution platform.

Migration note: Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.

## Mission

Build an AI-powered stock discovery and research system that identifies evidence-backed public-company research setups.

Qavorel is a research and discovery system. Research workflows never promise returns and never present rankings without supporting evidence. Broker execution is a separate gated E*TRADE layer that stays locked by default.

## Phase 0 Scope

Phase 0 creates the project foundation only. It defines what the system may do, what it must not do, how evidence is handled, and where human approval is required before any high-conviction claim or external output is published.

In scope:

- Public-company discovery and research workflow definitions.
- Evidence-backed candidate evaluation.
- Risk, red flag, and compliance policies.
- Human approval gates.
- Shared terminology for future agents, services, and reports.
- Nexus standard alignment.

Out of scope for default research:

- Unsupervised trade execution.
- Personalized investment advice.
- Claims of guaranteed, expected, or implied returns.
- Unsourced rankings, scoreboards, or leaderboards.

Gated E*TRADE sandbox, production preview, and live paths exist in code and remain disabled until explicitly configured. See `risk_policy.md`.

## Governing Nexus Standards

All future implementation must comply with these Nexus standards:

- `agent-operating-standard`: agents must have explicit roles, bounded actions, declared inputs, declared outputs, and failure behavior.
- `evidence-standard`: every claim, signal, score, ranking, or recommendation-like statement must be traceable to cited evidence.
- `contract-usage-standard`: internal services, data providers, tools, and agent handoffs must use versioned input and output contracts.
- `state-machine-standard`: candidate lifecycle transitions must be explicit, auditable, and guarded by required conditions.
- `model-routing-standard`: model selection must be based on task risk, complexity, cost, latency, and required review level.
- `audit-trail-standard`: material actions, data inputs, model outputs, approvals, overrides, and report versions must be logged.

## Phase 0 Files

- [mission.md](mission.md): mission, non-goals, principles, and success criteria.
- [product_spec.md](product_spec.md): product requirements, core workflows, system boundaries, and architecture.
- [risk_policy.md](risk_policy.md): risk categories, red flag handling, scoring constraints, and backtest requirements.
- [compliance_policy.md](compliance_policy.md): regulatory posture, disclosure rules, source restrictions, and audit obligations.
- [human_approval_policy.md](human_approval_policy.md): required approval gates and reviewer responsibilities.
- [definitions.md](definitions.md): shared terms used across Qavorel.

## Phase 0 Architecture Summary

Qavorel follows a controlled research pipeline:

1. Ingest public-market data from approved sources.
2. Extract evidence-backed signals from filings, fundamentals, market data, news, transcripts, and other licensed public sources.
3. Create candidate stocks only when the evidence package meets minimum source and freshness requirements.
4. Move candidates through an explicit state machine from candidate to watchlist to high-conviction research candidate.
5. Apply red flag detection and confidence scoring at every material state transition.
6. Require human approval before high-conviction labeling, external publication, or any override of a red flag.
7. Maintain an immutable audit trail for source inputs, agent actions, model outputs, approvals, and report versions.

The system may help users discover and research public companies. It must not trade, direct trading, promise returns, or present unsupported rankings.

## Daily Use

Qavorel is now configured for local Mac-based market brief operation. The practical daily workflow is:

1. Create `.env` from `.env.example` and add provider/email values locally.
2. Validate setup:

```bash
scripts/alphahunter_validate.sh --quick
```

3. Preview the email digest:

```bash
scripts/alphahunter_preview_email.sh
```

4. Send a test digest email:

```bash
scripts/alphahunter_test_email.sh
```

5. Run manually:

```bash
scripts/alphahunter_run_now.sh
```

For FMP free-tier safety, the recommended guarded full run is:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true \
python3 -m projects.alphahunter.automation.run_premarket \
  --force \
  --provider-mode cache-first \
  --max-runtime-minutes 10 \
  --max-fmp-calls 25 \
  --progress \
  --use-latest-on-scanner-failure \
  --send-stale-report-on-failure \
  --directional-signals \
  --include-directional-signals-in-email
```

Preview and test-email paths use saved outputs and do not run the live scanner:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
python3 -m projects.alphahunter.automation.run_premarket --send-digest-test
python3 -m projects.alphahunter.automation.run_premarket --skip-scanner-use-latest
```

6. Configure cron or launchd using:

- `projects/alphahunter/docs/CRON_SETUP.md`
- `projects/alphahunter/docs/LAUNCHD_SETUP.md`

7. Check health:

```bash
scripts/alphahunter_health.sh
```

Start with `projects/alphahunter/docs/LOCAL_RUNBOOK.md` and `projects/alphahunter/docs/COMMAND_CHEAT_SHEET.md` for daily commands and recovery steps.
