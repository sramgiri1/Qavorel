# Qavorel Cron Setup

1. Copy `projects/alphahunter/ops/run_local_premarket.sh.example` to `run_alphahunter_premarket.sh`.
2. Edit the repo path.
3. Make it executable:

```bash
chmod +x run_alphahunter_premarket.sh
```

4. Add a cron entry similar to:

```cron
30 8 * * 1-5 /path/to/repo/run_alphahunter_premarket.sh >> /path/to/repo/projects/alphahunter/output/automation/cron.log 2>&1
```

Do not install cron from tests or scripts automatically.

## Migration Note

Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.
