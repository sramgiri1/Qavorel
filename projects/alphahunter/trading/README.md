# Qavorel TradeGuard

The trading package is a safety layer for future broker workflows. It does not place live orders by default.

Migration note: internal imports still use `projects.alphahunter` during the Qavorel transition.

Default status:

- Live placement disabled.
- Kill switch enabled.
- Manual confirmation required.
- Market orders, options, short selling, and same-day exits blocked.
- Trade eligibility limited to complete S&P 500 Top Setups.
