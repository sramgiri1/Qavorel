# Risk Policy

## Purpose

This policy defines how Nexus AlphaHunter handles research risk, evidence risk, model risk, compliance risk, and user misuse risk.

AlphaHunter is a discovery and research system. It must never execute trades, never promise returns, and never present rankings without supporting evidence.

## Risk Categories

AlphaHunter classifies risks into these categories:

- Evidence risk: claims are unsupported, stale, conflicting, incomplete, or derived from unreliable sources.
- Market risk: the research subject has volatility, liquidity, dilution, bankruptcy, delisting, or market-structure concerns.
- Business risk: the company has weak fundamentals, customer concentration, operational issues, governance concerns, or competitive pressure.
- Compliance risk: output may resemble personalized investment advice, a performance promise, or an unsupported promotional claim.
- Model risk: model output may hallucinate, overstate certainty, misread source material, or fail to identify conflicts.
- Data risk: data may be stale, mislicensed, duplicated, incorrectly mapped, or inconsistent across providers.
- Misuse risk: users may treat research outputs as trading instructions.

## Hard Prohibitions

AlphaHunter must not:

- Place trades.
- Route orders.
- Store or request brokerage credentials.
- Recommend exact buy, sell, or hold actions.
- Recommend position size, portfolio allocation, or timing.
- Promise, imply, or guarantee returns.
- Present a ranked list without evidence for every included company.
- Suppress red flags to make a candidate appear stronger.
- Promote a company to high-conviction status without human approval.

## Red Flag Policy

A red flag is a material risk indicator that may weaken, pause, reject, or require human review of a candidate.

Examples include:

- Going-concern warning.
- Bankruptcy, restructuring, or delisting notice.
- Auditor resignation or qualified audit opinion.
- Financial restatement.
- SEC investigation or material regulatory action.
- Unresolved accounting irregularity.
- Extreme dilution or repeated emergency financing.
- Material customer, supplier, or revenue concentration.
- Severe liquidity risk or abnormal trading conditions.
- Evidence of promotional activity unsupported by fundamentals.
- Conflicting source data that affects a material claim.
- Missing evidence for a central thesis claim.

Red flags must be attached to the evidence package with source references, severity, status, and reviewer notes.

## Red Flag Severity

- `blocking`: prevents watchlist promotion or high-conviction labeling until resolved or explicitly overridden by human approval.
- `major`: requires human review before high-conviction labeling.
- `minor`: must be disclosed in the evidence package but does not prevent state progression by itself.
- `data_quality`: indicates source or mapping uncertainty that must be resolved before the affected claim can be used.

## Confidence Score Controls

The confidence score measures evidence strength and research quality. It does not predict stock return, price appreciation, or investment outcome.

Confidence scoring must consider:

- Source reliability.
- Source freshness.
- Number of independent sources.
- Signal consistency.
- Business relevance.
- Historical backtest support where applicable.
- Red flag severity.
- Data completeness.
- Human review status.

Confidence score outputs must include rationale and primary evidence references. A score must not be displayed as a standalone ranking without its evidence package.

## Backtest Requirement

A backtest is required before any systematic signal is used to support high-conviction promotion or broad comparative ranking.

Backtests must document:

- Signal definition.
- Test universe.
- Time period.
- Data sources and survivorship-bias controls.
- Look-ahead-bias controls.
- Rebalancing or refresh assumptions when relevant.
- Evaluation metrics.
- Known limitations.
- Reproducibility path.

Backtests must not be used to promise future returns. Backtest results may support evidence strength, but they do not guarantee future performance.

## Alert Risk Controls

Alerts must be treated as research prompts, not trading instructions.

Each alert must include:

- Triggering alert condition.
- Affected company.
- Evidence references.
- Severity or priority.
- Required next action.
- Whether human review is required.

Alerts must not say "buy now", "sell now", "enter", "exit", or equivalent trading commands.

## Review and Override

Human reviewers may override a red flag or state decision only when:

- The reason is documented.
- The evidence package is updated.
- The override is logged in the audit trail.
- Any external output includes the material risk where appropriate.

Blocking red flags require explicit human approval before a company can become a high-conviction research candidate.

