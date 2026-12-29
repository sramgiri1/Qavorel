# Selection-path replay results

Generated 2026-12-29 from cached 10-year history. Warmup is 756 sessions. Selection is replayed every 10 sessions from 2020-01-02 through 2026-12-18. CLI:

```sh
python3 -m projects.alphahunter.backtesting.selection_replay --skip-fetch --sample-step 10 --warmup-days 756
```

## Metrics

| Sleeve | Total return | CAGR | Max DD | Sharpe | Win rate | Avg win | Avg loss | Trades | Exposure | Turnover |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core Top 5 | 19.49% | 2.59% | -26.59% | 0.75 | 47.76% | 4.52% | -3.80% | 781 | 88.75% | 87.30% |
| Emerging Leaders | 394.79% | 25.79% | -41.70% | 2.80 | 46.04% | 8.34% | -5.20% | 795 | 90.68% | 87.19% |
| SPY buy-and-hold | 125.16% | 12.35% | -28.95% | 2.25 | n/a | n/a | n/a | 0 | 100% | 0% |

Sharpe and drawdown are computed on the sampled equity curve, not daily marks.

## Last replayed session (2026-12-18)

- Core Top 5: GWW, KO, CAH, ABBV, WAB
- Emerging Leaders: GH, DUOL, CPNG, QLYS, RBLX
- Emerging S&P 500 leakage across the replay: 0 of 877 picks

## Remaining biases

- Survivorship: today's S&P 500 constituents and today's emerging seed lists.
- Missing historical news, earnings calendars, and point-in-time fundamentals.
- Today's market cap is missing from the cache, so historical market-cap gates are not applied.
- Directional-signal and technical-indicator files are omitted; Top 5 uses the live OHLCV plan-repair path.
- Dates are sampled every 10 sessions for runtime.
- Yahoo Close is split-adjusted; the cache reverses later splits so historical price gates see the traded price.

Selection parameters were not tuned to improve these results. Emerging Leaders were changed to prefer non-S&P names; that is a universe fix, not a backtest fit.
