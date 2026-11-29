# Human Approval Policy

## Purpose

This policy defines when Nexus AlphaHunter requires human approval and what reviewers must verify before approving high-impact research actions.

Human approval gates exist to prevent unsupported claims, unsafe state transitions, compliance failures, and overconfident model outputs.

## Human Approval Gate

A human approval gate is a required checkpoint where an authorized reviewer must approve, reject, or request changes before the system can proceed.

Approval decisions must be logged under the Nexus `audit-trail-standard`.

## Required Approval Gates

Human approval is required before:

- Promoting a watchlist stock to high-conviction research candidate.
- Publishing external-facing research.
- Publishing a ranking, tiered list, or comparative report.
- Overriding a blocking or major red flag.
- Using a new systematic signal in high-conviction scoring.
- Accepting a backtest as supporting evidence for high-conviction status.
- Changing confidence score methodology.
- Adding a new data source with unclear licensing or usage rights.
- Resolving suspected material non-public information.

## Reviewer Responsibilities

Reviewers must verify:

- The evidence package is complete.
- Material claims are cited.
- Red flags are visible and properly classified.
- The confidence score rationale is understandable.
- Backtest requirements are satisfied where applicable.
- The output does not promise returns.
- The output does not include trade instructions.
- The output does not present unsupported rankings.
- Compliance disclosures are included for external outputs.

## Approval Outcomes

Allowed decisions:

- `approved`: the action may proceed.
- `rejected`: the action must not proceed.
- `changes_requested`: the evidence package or output must be revised.
- `escalated`: the decision requires compliance, legal, or senior research review.

Every decision must include reviewer identity, timestamp, reason, affected object, and evidence package version.

## High-Conviction Approval

A company may become a high-conviction research candidate only when:

- The evidence package is complete.
- The core thesis is supported by multiple evidence items.
- Blocking red flags are absent, resolved, or explicitly overridden.
- Major red flags have reviewer notes.
- Confidence score rationale is documented.
- Required backtests are complete for systematic signals.
- The reviewer approves the transition.

High-conviction status is not a buy recommendation, sell recommendation, hold recommendation, return forecast, or trading instruction.

## Override Policy

Overrides are allowed only when documented and approved.

Override records must include:

- Original system decision.
- Requested override.
- Reviewer identity.
- Reason for override.
- Evidence supporting the override.
- Residual risk.
- Expiration or review date when applicable.

Overrides must not remove the underlying red flag from the evidence package.

## Expiration and Refresh

Approvals must expire when:

- A material new red flag appears.
- A core evidence item is invalidated.
- A source correction changes the thesis.
- The evidence package becomes stale under the defined refresh policy.
- The confidence methodology changes materially.

Expired approvals require renewed review before the affected label or external output can remain active.

