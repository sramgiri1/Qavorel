# Qavorel Research Plans

M19F.1 creates local-only research plan cards from existing Qavorel outputs.

Migration note: internal paths may still use `projects/alphahunter` during the Qavorel transition.

The module reads directional signals, technical confirmation, sector context,
freshness, catalyst data, and cached OHLCV. It does not call FMP, yfinance,
Finnhub, or any external provider. If price levels cannot be calculated from
local data, the plan is marked unavailable.

Research plans are workflow support only. They do not execute trades, place
orders, connect to brokers, create order tickets, or recommend position sizing.
