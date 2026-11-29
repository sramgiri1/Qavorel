# Qavorel Execution Fill

The execution fill package separates research selection from execution ticket creation.

Research answers which tickers are interesting enough to show. Execution fill answers
which tickers are tradeable now after final quote, news, plan, entry, holding, and
execution-mode safety gates.

The shared engine is used by sandbox paper, production preview, and locked live
dry-run/manifest flows. It does not place production or live orders.
