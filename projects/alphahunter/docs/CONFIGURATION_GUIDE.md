# Qavorel Configuration Guide

Use `.env` for local secrets and never commit it.

Required or useful variables:

```bash
QAVOREL_FMP_API_KEY=your_key_here
QAVOREL_FINNHUB_API_KEY=
QAVOREL_EMAIL_TO=
QAVOREL_EMAIL_FROM=
QAVOREL_SMTP_HOST=
QAVOREL_SMTP_PORT=
QAVOREL_SMTP_USERNAME=
QAVOREL_SMTP_PASSWORD=
QAVOREL_DIRECTIONAL_SIGNALS=false
```

Config files live under:

- `projects/alphahunter/nightly/config/`
- `projects/alphahunter/automation/config/`
- `projects/alphahunter/ops/config/`

Directional signals are disabled by default in nightly config. Enable them only with the env flag or CLI flag.

## Migration Note

Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.
