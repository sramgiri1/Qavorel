# Selection-path replay results

Replay of the nightly bootstrap pipeline with the clock pinned to each as-of date. Selection is replayed every 21 sessions after a 756-session warmup, from 2020-01-02 through 2026-12-28. Equity is marked every session. Runtime was about 51 minutes.

## Metrics

| Sleeve | Total return | CAGR | Max DD | Sharpe | Win rate | Avg win | Avg loss | Trades | Exposure | Sampled turnover |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Core Top 5 | -26.84% | -4.37% | -40.29% | -0.06 | 36.08% | 6.61% | -4.34% | 352 | 35.28% | 90.70% |
| Emerging Leaders | -55.18% | -10.85% | -74.14% | -0.35 | 36.31% | 10.51% | -7.61% | 325 | 21.28% | 93.66% |
| SPY | 162.54% | 14.81% | -38.28% | 0.74 | n/a | n/a | n/a | 0 | 100% | 0% |
| Equal-weight universe | 245.87% | 19.43% | -43.40% | 0.82 | n/a | n/a | n/a | 0 | 100% | 0% |

Sharpe, drawdown, and exposure use daily marks. Exposure is the average share of capital invested. SPY Sharpe is 0.74 on daily returns, not the earlier 2.25 from 10-session samples annualized by 252.

Consecutive-session turnover on 2026-12-11 through 2026-12-24: Core 60.23%, Emerging 61.77%.

## Method

- Prices are continuous as of each date. The latest close is the traded price. Earlier bars are adjusted only for splits and dividends through that date.
- The replay calls the nightly bootstrap builders: core watchlist, analysis universe, directional signals, technical signals, freshness, and research plans. Output paths are remapped so loaders cannot read today's news, catalysts, or sector files.
- On identical frozen inputs for 2026-12-28, the replay pipeline and the live pipeline both selected Top 5 `PWR, KMI, MO, MCK, RSG` and Emerging `VRNS, TENB, RBLX, CPNG, TTD`.
- Two independent runs from empty directories on that frozen cache produced the same picks.
- Market cap is a point-in-time approximation: today's market cap scaled by the as-of traded price divided by today's price.
- S&P membership is reconstructed from `chinobing/historical_sp500_constituents` change history.
- Trades require stop < entry < target. The entry bar can stop out. A gap through the stop fills at the open. Positions are capped at 5 names and 100% of capital. The final holding window ends on SPY's last session, 2026-12-28.
- Rank retention uses a pre-declared 0.50 score band. A previous pick is kept unless a challenger beats it by at least 0.50.

## Why the live Top 5 changed

The earlier Dec 28 list was `NTAP, KMI, TXN, PWR, LNG`. The frozen Dec 28 cache now ranks `PWR, KMI, MO, MCK, RSG`. NTAP is still close (59.06 versus RSG 60.03). LNG scores 53.41 and TXN scores 49.12, so they are no longer in the top five. The change is a rescoring from the later provider cache and the full signal/plan path, not an unstable sort. Two empty-directory runs on the frozen cache matched exactly.

## Remaining biases

- Emerging seeds are today's lists, so that sleeve is survivorship-biased. The equal-weight universe is the control.
- Fundamentals used in quality scores are today's provider snapshot.
- Historical news, earnings calendars, and filings are missing.
- Some historical emerging seeds have no cached prices.
- Selection is sampled every 21 sessions. Daily marks follow the resulting holdings.
- Parameters were not tuned to improve these results.
