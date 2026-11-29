# Qavorel Launchd Setup

Launchd is the Mac-native alternative to cron.

```bash
cp projects/alphahunter/ops/config/launchd.example.plist ~/Library/LaunchAgents/com.alphahunter.premarket.plist
```

Edit placeholder paths in the copied plist before loading it manually. Qavorel scripts load `.env`; launchd itself does not.

Do not run `launchctl` until paths are correct.

## Migration Note

Qavorel was previously developed under the AlphaHunter project name. Internal package paths and legacy environment variables may still use `projects.alphahunter` and `ALPHAHUNTER_*` for compatibility during the transition.
