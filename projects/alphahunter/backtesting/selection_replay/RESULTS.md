# Selection-path replay results

Replay of the nightly bootstrap pipeline with the clock pinned to each as-of date. Selection is replayed every 21 sessions after a 756-session warmup, from 2020-01-02 through 2026-12-28. The main selection was reused from `checkpoint.json`. Equity is marked every session on the same split-continuous price series used for entries, stops, targets, and horizon exits.

## Metrics

| Sleeve | Total return | CAGR | Max DD | Sharpe | Win rate | Avg win | Avg loss | Trades | Exposure | Median hold | Sampled turnover |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core Top 5 | 46.45% | 5.61% | -29.02% | 0.49 | 43.57% | 6.54% | -4.10% | 420 | 42.59% | 6 sessions | 84.60% |
| Emerging Leaders | 121.67% | 12.07% | -35.28% | 0.76 | 44.25% | 9.34% | -5.04% | 348 | 22.41% | 5 sessions | 90.65% |
| SPY | 127.35% | 12.47% | -34.10% | 0.69 | n/a | n/a | n/a | 0 | 100% | n/a | 0% |
| Equal-weight universe | 144.39% | 13.64% | -39.57% | 0.68 | n/a | n/a | n/a | 0 | 100% | n/a | 0% |

Exposure is low because positions are opened only on the 21-session sample dates and the median hold is 6 sessions for Core and 5 sessions for Emerging. Most of the calendar is in cash between those holds.

## Sanity checks

Forward close-to-close returns with no stops or targets:

| Sleeve | 5 sessions | 21 sessions |
| --- | ---: | ---: |
| Core Top 5 | 0.75% | 0.38% |
| Emerging Leaders | 1.17% | 2.99% |
| SPY | 0.63% | 1.12% |
| Universe | 0.71% | 1.25% |

SPY's 0.63% five-session mean versus 1.12% over 21 sessions is sampling noise on the 84 replay dates. Across every session in the same window, SPY's average forward return is 0.27% over 5 sessions and 1.10% over 21 sessions. The five-session sample ranges from -12.31% to +10.47%, with a median of 0.83%. The 21-session sample ranges from -19.51% to +13.81%, with a median of 1.71%.

Rejected plans, counted once and then dropped: Core 0, Emerging 24. All 24 Emerging rejects were `fill_outside_plan`: the breakout or next-open fill was not strictly between the stop and the target. None were missing stop or target levels.

Exit reasons:

- Core: stop 182, target 137, horizon 62, gap stop 37, end of window 2
- Emerging: horizon 196, stop 108, target 26, gap stop 18

Consecutive sessions 2026-12-11 through 2026-12-24, recomputed with the current retention logic:

- Core turnover 57.80%, average names kept 2.89 of 5
- Emerging turnover 58.07%, average names kept 2.78 of 5

## Coverage

- Removed S&P members in the sample window: 147. Price history is available for 80; 67 remain unavailable or delisted.
- Fundamentals were refreshed for tickers missing from the snapshot, including recovered S&P members where Yahoo returned data. A 2020-01-02 probe reproduced the checkpoint picks `AVGO, TMO, LLY, UNP, NSC` and `FLEX, TER, ET, SPOT, TRGP`, so the full selection was not rerun.
- Market cap is today's market cap scaled by the as-of price on the same split basis as today's price.

## Remaining biases

- Emerging seeds are today's lists.
- 67 removed S&P members still have no price history.
- Fundamentals are a current snapshot, not historical filings.
- Historical news and earnings calendars are missing.
- Selection is sampled every 21 sessions.
- Parameters were not tuned to improve these results.
