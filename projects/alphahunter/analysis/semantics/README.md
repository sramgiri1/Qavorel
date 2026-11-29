# Qavorel Decision Semantics

This package separates research view from trade action and execution readiness.

The core contract is `QavorelDecisionSemantics`. It carries:

- trend view
- trade action
- execution readiness
- timeframe views
- tactical, swing, structural, and thesis stop levels
- reward/risk by stop type
- event/news reaction risk
- volatility/beta risk
- precision policy for polished output
- market/sector sentiment, source confidence, and safety status

Broker workflows should attach this contract before ticket creation. Structural-only
invalidation is research context and must not be treated as a tactical swing stop.
