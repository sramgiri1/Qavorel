# Selection-path replay results

Replay of the nightly bootstrap pipeline with the clock pinned to each as-of date. Selection is replayed every 21 sessions after a 756-session warmup, from 2020-01-02 through 2026-12-28. Equity is marked every session on the same split-continuous price series used for entries, stops, targets, and horizon exits. Dividends are not folded into those prices, so a flat price does not book later dividends as a loss.

The previous checkpoint was not reused. Recovering price history for 74 formerly missing S&P members changed historical picks, including the 2020-01-02 Top 5.

## Metrics

| Sleeve | Total return | CAGR | Max DD | Sharpe | Win rate | Avg win | Avg loss | Trades | Exposure | Sampled turnover |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core Top 5 | 46.45% | 5.61% | -29.02% | 0.49 | 43.57% | 6.54% | -4.10% | 420 | 42.59% | 84.60% |
| Emerging Leaders | 121.67% | 12.07% | -35.28% | 0.76 | 44.25% | 9.34% | -5.04% | 348 | 22.41% | 90.65% |
| SPY | 127.35% | 12.47% | -34.10% | 0.69 | n/a | n/a | n/a | 0 | 100% | 0% |
| Equal-weight universe | 144.39% | 13.64% | -39.57% | 0.68 | n/a | n/a | n/a | 0 | 100% | 0% |

Sharpe, drawdown, and exposure use daily marks. SPY and the equal-weight universe are price returns on the same split-continuous closes.

## Sanity checks

Forward close-to-close returns with no stops or targets:

| Sleeve | 5 sessions | 21 sessions |
| --- | ---: | ---: |
| Core Top 5 | 0.75% | 0.38% |
| Emerging Leaders | 1.17% | 2.99% |
| SPY | 0.63% | 1.12% |
| Universe | 0.71% | 1.25% |

Exit reasons:

- Core: stop 182, target 137, horizon 62, gap stop 37, end of window 2
- Emerging: horizon 196, stop 108, target 26, gap stop 18

Rejected plans with invalid stop/entry/target geometry: Core 0, Emerging 504.

On 2020-01-02, the pinned replay produced 150 research plans, all marked fresh, with targets present.

## Coverage and method

- Removed S&P members in the sample window: 147. Price history is available for 80; 67 remain unavailable or delisted, including ABMD, ATVI, CERN, CTXS, and XLNX.
- Market cap is today's market cap scaled by the as-of price on the same split basis as today's price.
- Fundamentals come from a snapshot stored in the replay cache.
- Plan levels built on as-of traded prices are rescaled onto the end-of-window split series before simulation.
- Consecutive-session turnover from the prior run, 2026-12-11 through 2026-12-24: Core 60.23%, Emerging 61.77%.

## Remaining biases

- Emerging seeds are today's lists.
- 67 removed S&P members still have no price history.
- Fundamentals are today's snapshot, not historical filings.
- Historical news and earnings calendars are missing.
- Selection is sampled every 21 sessions.
- Parameters were not tuned to improve these results.
