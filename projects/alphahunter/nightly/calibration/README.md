# AlphaHunter M5 Calibration

M5 calibration reviews the nightly scanner output after Brain v2 has ranked candidates. It is a read-only quality layer: it writes diagnostics and suggestions, but does not edit `universe_seed.csv`, change weights, execute trades, or create recommendations.

Calibration reads the latest nightly outputs, Top 25 candidates, Brain v2 summary, provider summary, watchlist state, run log, universe seed, and Brain v2 config. It writes candidate diagnostics, quality review, universe cleanup suggestions, weight suggestions, sector diagnostics, risk diagnostics, report diagnostics, and a combined calibration report.

Outputs are saved under:

```text
projects/alphahunter/output/nightly/calibration/
```

Run with the normal scanner command:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable calibration:

```bash
python3 -m projects.alphahunter.nightly.run --disable-calibration
```

Use a custom config:

```bash
python3 -m projects.alphahunter.nightly.run --calibration-config projects/alphahunter/nightly/config/calibration_config.example.json
```

Calibration output is for improving the research workflow only. It is not investment advice.

