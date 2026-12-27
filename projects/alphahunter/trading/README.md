# Qavorel TradeGuard

The trading package is the gated E*TRADE execution layer. It is separate from read-only research policy and does not place live orders by default.

Sandbox, production preview, and live paths share one canonical candidate → execution-fill → quote refresh → news/sentiment → risk/account-check pipeline. They differ only by environment, sizing parameters, and confirmation rules.

Migration note: internal imports still use `projects.alphahunter` during the Qavorel transition.

Default status:

- Live placement disabled.
- Kill switch enabled.
- Manual confirmation required.
- Market orders, options, short selling, and same-day exits blocked.
- Trade eligibility limited to complete S&P 500 Top Setups.
