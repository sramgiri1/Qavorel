# AlphaHunter M11 Lightweight Backtest

M11 tests local AlphaHunter scanner rules against tracked forward outcomes. It applies realistic round-trip commission and slippage to completed windows and warns about survivorship only when point-in-time investable-universe data is actually absent. It is still not a full portfolio simulator.

Inputs come from M6 outcome tracking, M4 scanner history, and M7 review queue context when available. Strategy selection uses only fields known at selection time, then evaluates completed forward windows after selection.

Default command:

```bash
python3 -m projects.alphahunter.nightly.run
```

Backtest only:

```bash
python3 -m projects.alphahunter.nightly.run --backtest-only
```

Disable lightweight backtest:

```bash
python3 -m projects.alphahunter.nightly.run --disable-lightweight-backtest
```

Custom config:

```bash
python3 -m projects.alphahunter.nightly.run --lightweight-backtest-config projects/alphahunter/nightly/config/lightweight_backtest_config.example.json
```

Open report:

```bash
open projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md
```

Outputs are written under `projects/alphahunter/output/nightly/backtests/`.

This layer is for research workflow validation only and is not investment advice.
