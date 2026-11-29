# Qavorel Directional Signals Guide

Directional signals are disabled by default.

FMP free tier is restrictive. Prefer local-output workflows for formatting/debugging:

Signals only:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --signals-only --directional-signals
```

Email preview from existing outputs:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --preview-digest --directional-signals --include-directional-signals-in-email
```

Test email from existing outputs:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.automation.run_premarket --send-digest-test --directional-signals --include-directional-signals-in-email
```

Only run the full scanner when fresh provider data is required:

```bash
QAVOREL_DIRECTIONAL_SIGNALS=true python3 -m projects.alphahunter.nightly.run --directional-signals
```

Signals are research workflow outputs only. Qavorel does not execute trades, place orders, connect to brokers, or manage allocation.

## Migration Note

Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.
