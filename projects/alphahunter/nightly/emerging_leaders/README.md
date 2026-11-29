# Qavorel Emerging Leaders

The Emerging Leader and Pre-Breakout Discovery Engine finds watch-first candidates that are forming bases, consolidating below breakout levels, or showing early accumulation before obvious price movement.

The engine is local-output only. It reads saved Core 50, research plan, technical, sector, catalyst, and provider-cache OHLCV data. It does not call FMP, yfinance, Finnhub, broker APIs, or any live provider during rendering.

Default nightly behavior writes:

- `latest_emerging_leaders.json`
- `latest_emerging_leaders.html`
- `latest_emerging_leaders_summary.json`
- `emerging_leader_diagnostics.json`
- `emerging_leader_diagnostics.html`
- `emerging_quality.json`
- `emerging_quality.html`

Emerging Leaders are not automatic trades. They are discovery candidates that can later graduate into Top Picks when activation and setup-quality requirements are met.
