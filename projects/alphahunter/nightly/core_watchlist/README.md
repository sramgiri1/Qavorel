# Qavorel Core 50 Watchlist

Migration note: internal paths may still use `projects/alphahunter` during the Qavorel transition.

The Core 50 S&P 500 Liquidity Watchlist is a curated research universe. It
selects roughly 50 S&P 500 names using local constituent data, local provider
cache data, liquidity, track record, quality, technical volume action, sector
balance, and turnover control.

The builder is local/cache-first by default. It does not call FMP, yfinance, or
Finnhub unless the explicit S&P 500 constituent refresh command is used.

```bash
python3 -m projects.alphahunter.nightly.run --core-watchlist-only
python3 -m projects.alphahunter.nightly.run --refresh-sp500-constituents --max-fmp-calls 1
python3 -m projects.alphahunter.nightly.run --core-watchlist --directional-signals --technical-indicators --research-plans
```

Core 50 is a watchlist, not a buy list. It does not execute trades or place
orders.
