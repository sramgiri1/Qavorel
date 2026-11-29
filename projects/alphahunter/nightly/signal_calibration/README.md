# AlphaHunter Directional Signal Calibration v2

M17 calibrates directional signals using local AlphaHunter outputs only. It does not call FMP, refresh provider caches, execute trades, place orders, or connect to brokers.

The calibrator reads the existing directional signal records and scores each candidate across:

- positive evidence
- negative evidence
- data reliability
- trend confirmation
- catalyst impact
- outcome history
- lightweight backtest support
- blocker severity
- final signal confidence

The calibrated decision model keeps severe blockers conservative, but avoids sending every moderate issue to `NEEDS_REVIEW`. Valid moderate candidates can resolve to `WATCH`, while selective clean candidates can resolve to `BUY` or `STRONG_BUY` when evidence is strong enough.

## Local-Output Flow

Generate calibrated signals from existing outputs:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Open the calibration report:

```bash
open projects/alphahunter/output/nightly/signal_calibration/latest_signal_calibration_report.md
```

Preview the email with calibrated signals:

```bash
ALPHAHUNTER_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

## Outputs

- `projects/alphahunter/output/nightly/signal_calibration/latest_calibrated_signals.json`
- `projects/alphahunter/output/nightly/signal_calibration/latest_calibrated_signals.md`
- `projects/alphahunter/output/nightly/signal_calibration/latest_signal_calibration_summary.json`
- `projects/alphahunter/output/nightly/signal_calibration/latest_signal_calibration_report.md`
- `projects/alphahunter/output/nightly/signal_calibration/threshold_suggestions.json`
- `projects/alphahunter/output/nightly/signal_calibration/threshold_suggestions.md`

## Safety

Calibration changes signal assignment only. It does not change Brain v2 scoring, provider logic, or stock selection inputs. The reports are for research workflow support and require manual review before any investment decision.
