# Mission

Qavorel / Nexus AlphaHunter exists to help research teams discover early high-potential public companies using transparent, evidence-backed signals.

The system turns noisy public-market information into organized research candidates. It should surface why a company deserves attention, what evidence supports that view, what risks may invalidate the thesis, and what a human reviewer must approve before stronger claims are made.

A separate, default-locked E*TRADE broker layer can preview or place gated LIMIT orders only when explicitly enabled. That execution layer is not the research mission.

## Core Mission

Build an AI-powered stock discovery and research system that identifies early high-potential public companies using evidence-backed signals.

## Research boundaries

Research workflows must never:

- Promise, imply, or guarantee returns.
- Present rankings without supporting evidence.
- Hide red flags or unresolved evidence conflicts.
- Label a company as high-conviction without a human approval gate.
- Treat a confidence score as a prediction of investment return.
- Treat research output as unsupervised retail trading advice.

## Broker execution boundaries

Broker workflows are out of the default research path. When explicitly enabled they must:

- Remain environment-bound (sandbox vs production).
- Keep live placement locked unless `allow_live_place` is explicitly configured.
- Share the canonical pre-trade pipeline used by sandbox, production preview, and live.
- Refuse stale fallback reports, stale quotes, and failed account/risk checks.
- Require manual confirmation for live placement.

Research documentation that says the product "must never execute trades" describes the default research posture. Runnable broker code is a gated exception, not a silent override of research policy.

## Operating Principles

- Evidence first: every material claim must be supported by source evidence.
- Research, not unsupervised trading: research outputs are for discovery, diligence, and review.
- Transparent uncertainty: uncertainty, missing data, conflicting data, and red flags must be visible.
- Human control: high-impact labels, external-facing research, and live orders require human approval.
- Auditability: source data, agent actions, model outputs, state transitions, approvals, and broker events must be logged.
- Reproducibility: research outputs should be reconstructable from stored evidence packages and versioned contracts.

## Intended Users

- Internal research analysts.
- Investment research teams.
- Product and data science teams building research workflows.
- Compliance reviewers responsible for approving external-facing outputs.
- Operators who explicitly enable sandbox or gated broker workflows.

Qavorel is not intended for unsupervised retail trading, automated portfolio management, or personalized investment advice.

## Success Criteria

Phase 0 is successful when the project has:

- Clear product boundaries.
- Shared definitions for candidate status, evidence, confidence, risk, and approval.
- A documented candidate lifecycle.
- A risk policy that separates read-only research from gated broker execution.
- A compliance policy suitable for future implementation.
- Human approval requirements for high-impact outputs.
- Alignment with Nexus operating, evidence, contract, state-machine, model-routing, and audit standards.
