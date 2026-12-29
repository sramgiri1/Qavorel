# Qavorel Command Cheat Sheet

Helper scripts use `QAVOREL_PYTHON_BIN` when set and default to `python3`.

Normal daily run:

```bash
python3 -m projects.alphahunter.automation.run_premarket
```

Force run:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force
```

Preview email:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

Send test email:

```bash
python3 -m projects.alphahunter.automation.run_premarket --send-digest-test
```

Health check:

```bash
python3 -m projects.alphahunter.automation.run_premarket --health-check-only
```

Backtest only:

```bash
python3 -m projects.alphahunter.nightly.run --backtest-only
```

Directional signals:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Directional signals in email preview:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Directional signals test email:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --send-digest-test --directional-signals --include-directional-signals-in-email
```

Use the directional `signals-only`, preview, and test-email commands for low-FMP-usage verification. They read existing local outputs and should not spend provider calls.

Finnhub paper trading (no E*TRADE):

```bash
python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-5
python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-refresh
python3 -m projects.alphahunter.automation.run_premarket --finnhub-paper-close-all
python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-performance
```

Final validation:

```bash
scripts/alphahunter_validate.sh --full
```

## Migration Note

Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.
