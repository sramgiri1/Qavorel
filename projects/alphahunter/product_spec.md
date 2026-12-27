# Product Specification

## Product Goal

Nexus AlphaHunter is an AI-powered stock discovery and research system for identifying early high-potential public companies using evidence-backed signals.

The product helps analysts answer:

- Which public companies show emerging evidence of meaningful potential?
- What evidence supports that view?
- What red flags or unresolved questions weaken the thesis?
- What should be reviewed by a human before the company is promoted to a stronger research status?

## Product Boundaries

AlphaHunter may:

- Ingest approved public and licensed market data.
- Detect research signals from filings, fundamentals, transcripts, news, price and volume behavior, product activity, hiring activity, and other approved sources.
- Generate evidence packages for analyst review.
- Maintain candidate and watchlist states.
- Produce research summaries with citations and visible uncertainty.
- Alert analysts when defined research conditions are met.

Research workflows must not:

- Promise or imply future returns.
- Present rankings without evidence packages.
- Hide material risks.
- Publish high-conviction labels without human approval.
- Present research plans as unsupervised order tickets.

Gated broker execution, when explicitly enabled, may generate LIMIT tickets through the canonical trading pipeline. That path is locked by default and is documented in `risk_policy.md` and `trading/README.md`.

## Core Workflow

1. Data ingestion collects approved public and licensed data.
2. Signal extraction identifies potential evidence-backed signals.
3. Candidate creation packages signals, sources, confidence, and risks.
4. State evaluation decides whether the company remains a candidate, moves to watchlist, requires more evidence, or is rejected.
5. Red flag detection checks for material risk indicators and evidence conflicts.
6. Confidence scoring summarizes evidence strength, not expected return.
7. Human approval gates control high-conviction labels, external publication, and risk overrides.
8. Monitoring triggers alerts when approved alert conditions are met.
9. Audit logging records all material inputs, outputs, transitions, approvals, and overrides.

## Candidate Lifecycle

AlphaHunter uses the Nexus `state-machine-standard` for lifecycle management.

Allowed states:

- `discovered`: a public company has been detected by a source or agent.
- `candidate`: the company has a minimum evidence package and may be researched.
- `watchlist`: the company has enough recurring evidence to justify ongoing monitoring.
- `high_conviction_research_candidate`: the company has a complete evidence package, no unresolved blocking red flags, and human approval.
- `rejected`: the company lacks sufficient evidence or fails risk/compliance criteria.
- `archived`: the company is no longer actively monitored, but historical evidence remains available.

Required transition controls:

- `discovered` to `candidate`: requires at least one supported signal from an approved source.
- `candidate` to `watchlist`: requires a complete initial evidence package and no unresolved blocking data-quality issue.
- `watchlist` to `high_conviction_research_candidate`: requires backtest coverage where applicable, red flag review, confidence score rationale, and human approval.
- Any active state to `rejected`: allowed when evidence fails minimum quality, source reliability, risk, or compliance requirements.
- Any active state to `archived`: allowed when monitoring is discontinued, thesis is stale, or the company no longer fits the discovery mandate.

## Evidence Requirements

AlphaHunter uses the Nexus `evidence-standard`.

Every material output must include:

- Source name.
- Source type.
- Retrieval date.
- Publication or filing date when available.
- Relevant excerpt or structured data field.
- Link or durable reference.
- Agent or service that processed the source.
- Confidence impact.
- Known limitations.

Unsupported claims must be omitted or labeled as unresolved hypotheses. Rankings, lists, and comparative outputs must include the supporting evidence package for each company included.

## Agent Architecture

AlphaHunter follows the Nexus `agent-operating-standard`.

Phase 0 defines the following future agent roles:

- Ingestion agent: retrieves approved data and validates source metadata.
- Signal extraction agent: detects candidate signals and maps them to evidence.
- Evidence assembly agent: builds evidence packages and flags missing citations.
- Risk review agent: identifies red flags, conflicts, and data-quality concerns.
- Scoring agent: calculates confidence scores from documented scoring inputs.
- Research drafting agent: creates cited research summaries for analyst review.
- Monitoring agent: checks alert conditions and state refresh requirements.
- Audit agent: records events required by the audit trail.

Agents must not execute trades, issue trading instructions, or bypass approval gates.

## Model Routing

AlphaHunter uses the Nexus `model-routing-standard`.

Model routing must consider:

- Task risk.
- Need for financial reasoning.
- Need for source-grounded extraction.
- Required citation precision.
- Cost and latency.
- Whether the output can affect a state transition or external publication.

Higher-risk tasks require stronger models and stricter review. Examples include red flag interpretation, high-conviction promotion rationale, conflict resolution, and external-facing research summaries.

## Contract Usage

AlphaHunter uses the Nexus `contract-usage-standard`.

All agent and service handoffs must use versioned contracts for:

- Company identity.
- Source document metadata.
- Extracted signal.
- Evidence item.
- Evidence package.
- Red flag.
- Confidence score.
- Candidate state transition.
- Human approval decision.
- Alert condition.
- Audit event.

Contracts must include schema version, producer, timestamp, input references, output references, and validation status.

## Audit Trail

AlphaHunter uses the Nexus `audit-trail-standard`.

The audit trail must record:

- Data source access.
- Evidence extraction events.
- Model name and route used.
- Agent prompts or prompt versions where applicable.
- Confidence score inputs and outputs.
- Red flag detections and resolutions.
- State transitions.
- Human approvals, rejections, and overrides.
- Generated report versions.
- Alert triggers and notifications.

## MVP Requirements

The first implementation phase after Phase 0 should support:

- Company discovery from approved public-company sources.
- Evidence package generation.
- Candidate and watchlist state management.
- Red flag tagging.
- Confidence score calculation with rationale.
- Human approval for high-conviction research candidates.
- Audit trail generation.
- No trade execution capability.

