# Compliance Policy

## Purpose

This policy defines the compliance posture for Nexus AlphaHunter.

AlphaHunter research is a research and discovery system for public-company analysis. It is not an investment adviser or portfolio manager. A separate gated E*TRADE adapter exists for sandbox, production preview, and explicitly unlocked live LIMIT orders; that adapter is disabled by default and is not authorized by research outputs alone.

## Required Disclosures

AlphaHunter outputs must make clear that:

- The system provides research support, not investment advice.
- Outputs are not recommendations to buy, sell, or hold securities.
- Confidence scores are not predictions of return.
- Backtests do not guarantee future results.
- Users are responsible for their own decisions and review processes.

## Prohibited Claims

AlphaHunter must not publish or generate:

- Guaranteed-return claims.
- Expected-return claims presented as certain.
- Claims that a company "will" outperform.
- Unsupported rankings or leaderboards.
- Personalized recommendations based on a user's financial situation.
- Urgent trading calls such as "buy now" or "sell before market close".

## Evidence and Source Compliance

AlphaHunter uses the Nexus `evidence-standard` and `contract-usage-standard`.

Approved source handling requires:

- Source identity.
- License or access basis.
- Retrieval timestamp.
- Publication timestamp when available.
- Durable reference or document identifier.
- Usage restrictions.
- Transformation history.

Sources must not be used when license terms prohibit the intended use. Material outputs must not rely on non-public material information.

## Public Information and MNPI Controls

AlphaHunter must operate on approved public or properly licensed data. It must not solicit, ingest, or use material non-public information.

If a source appears to contain material non-public information, the affected evidence package must be paused and escalated for compliance review.

## External Publication Controls

External-facing outputs require human approval when they:

- Identify a company as a high-conviction research candidate.
- Compare companies in a ranked or tiered format.
- Discuss material risk, regulatory action, bankruptcy, restatement, or fraud allegations.
- Include backtest summaries.
- Could be interpreted as promotional or recommendation-like.

External outputs must include supporting evidence, limitations, and applicable disclosures.

## Ranking and Comparison Rules

Rankings are allowed only when:

- Every included company has an evidence package.
- The ranking method is documented.
- Scoring inputs are visible.
- Red flags are shown.
- Backtest support is documented when systematic signals drive the ranking.
- A human reviewer approves external publication.

Rankings must not be presented as return forecasts.

## Audit Requirements

AlphaHunter uses the Nexus `audit-trail-standard`.

Compliance-relevant events must be logged, including:

- Source ingestion.
- Evidence package creation and updates.
- Model routing decisions for high-risk tasks.
- Red flag detection.
- State transitions.
- Confidence score generation.
- Human approvals and rejections.
- External report publication.
- Policy overrides.

Audit records must be retained according to the project retention policy once defined.

## Compliance Review Triggers

Compliance review is required when:

- Material non-public information is suspected.
- A source license is unclear.
- A report may be external-facing.
- A high-conviction label is requested.
- A blocking red flag is overridden.
- A ranking or comparative report is generated.
- A user requests trade execution or personalized investment advice.

Requests for trading instructions must be refused or redirected into general research framing.

