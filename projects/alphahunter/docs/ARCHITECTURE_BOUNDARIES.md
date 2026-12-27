# Qavorel architecture boundaries

Qavorel has two parallel stacks. They share research vocabulary, but they are
not interchangeable runtimes.

## Operational daily/nightly path

This is the path used by `run_premarket`, the nightly scanner, digest, and the
dashboard artifact loader.

| Concern | Operational package | Role |
| --- | --- | --- |
| Scanner scoring | `nightly/scoring.py` | Fast 0-100 MVP score for nightly candidates |
| Market data | `nightly/providers/` | Scanner provider router, cache, and field maps |
| Directional signals | `nightly/directional_signals/` | Runtime BUY/WATCH/AVOID research signals |
| Universe | `nightly/universe/` | M9 investable-universe integration for the nightly run |
| Lightweight backtest | `nightly/lightweight_backtest/` | Scanner-rule forward-window checks |
| Earnings pipeline | `nightly/earnings_setup/` | Earnings setup orchestration and reports |
| Earnings row refresh | `nightly/earnings_setup_refresh/` | OHLCV/technical refresh for earnings rows |

The operational path writes `projects/alphahunter/output/nightly/` and related
automation artifacts. Trading and the dashboard consume those artifacts.

## Phase / standalone packages

These packages are the original Phase 1-10 builders. They have their own
configs, schemas, CLIs, and output folders.

| Concern | Phase package | Role |
| --- | --- | --- |
| Universe builder | `universe/` | Seed-based company universe construction |
| Signals | `signals/` | Formula registry and standalone signal pipeline |
| Scoring | `scoring/` | Component registry and Alpha Score engine |
| Evidence | `evidence/` | Evidence packages built from phase outputs |
| Portfolio backtesting | `backtesting/` | Phase 10 portfolio simulator and strategy validation |

Phase packages write `output/universe`, `output/signals`, `output/scores`,
`output/evidence`, and `output/backtests`. Agents read those folders. The
nightly scanner does not import the phase engines.

## Shared contracts

`projects.alphahunter.contracts.research_contracts` is the shared boundary:

- ticker identity
- 0-100 score records
- directional research signals
- universe membership rows
- backtest summary metadata

Operational and phase producers should emit records that validate against these
contracts so the two stacks cannot silently drift. Compatibility shims remain
for the old `nightly.backtest` and `nightly.earnings_setups` import paths.

## Naming collisions that are now explicit

- `nightly/earnings_setup/` orchestrates the earnings pipeline.
- `nightly/earnings_setup_refresh/` refreshes earnings candidate rows.
- `nightly/lightweight_backtest/` is the nightly scanner backtest.
- `backtesting/` is the Phase 10 portfolio engine.
