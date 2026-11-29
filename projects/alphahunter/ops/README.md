# Qavorel Local Ops Monitoring

Local ops monitoring checks whether the Mac-based Qavorel setup ran, whether reports and digest files exist, whether email delivery appears successful, whether provider health is acceptable, and whether a lock file is preventing overlapping runs.

Migration note: Qavorel keeps existing `projects/alphahunter` paths and `projects.alphahunter` commands for compatibility during the transition.

This is local reliability tooling only. It does not change scanner scoring or create investment actions.

## Health Reports

Outputs are written to:

```text
projects/alphahunter/output/ops/latest_health.json
projects/alphahunter/output/ops/latest_health.md
projects/alphahunter/output/ops/latest_ops_summary.json
projects/alphahunter/output/ops/history/{YYYY-MM-DD}_health.json
```

Open the latest report:

```bash
open projects/alphahunter/output/ops/latest_health.md
```

## Commands

Normal pre-market run:

```bash
python3 -m projects.alphahunter.automation.run_premarket
```

Force run:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force
```

Health check only:

```bash
python3 -m projects.alphahunter.automation.run_premarket --health-check-only
```

Clear stale lock:

```bash
python3 -m projects.alphahunter.automation.run_premarket --clear-stale-lock
```

Rotate logs:

```bash
python3 -m projects.alphahunter.automation.run_premarket --rotate-logs
```

Disable ops monitoring:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force --disable-ops-monitoring
```

Preview digest:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

## Lock Files

The automation runner acquires:

```text
projects/alphahunter/output/ops/locks/alphahunter.lock
```

The lock records the PID, timestamp, command, and hostname. Active locks prevent overlapping scanner runs. Stale locks are backed up before a new lock is acquired.

## Stale Reports

The stale report detector checks required nightly, digest, and automation outputs. Required files older than the configured age threshold are marked failed.

## Provider, Email, and Digest Health

Provider health reads the provider summary and validation outputs. Email health reads the latest automation log. Digest health checks HTML, text, JSON, safety status, and obvious raw JSON leakage in the text digest.

## Retry and Failure Notification

The retry helper is bounded and defaults to the configured maximum attempts. Failure notification uses the existing M2 emailer and never includes API keys or SMTP passwords.

## Cron Setup

Use the example:

```text
projects/alphahunter/ops/config/cron.example.txt
```

Create a local wrapper from:

```text
projects/alphahunter/ops/run_local_premarket.sh.example
```

Copy it to `run_alphahunter_premarket.sh`, edit `/path/to/repo`, and make it executable.

## launchd Alternative

Template:

```text
projects/alphahunter/ops/config/launchd.example.plist
```

Copy it manually:

```bash
cp projects/alphahunter/ops/config/launchd.example.plist ~/Library/LaunchAgents/com.alphahunter.premarket.plist
```

Then edit paths manually. Do not load it until paths are correct.

## Disclaimer

This operations report is for local system monitoring only. It is not investment advice and does not recommend buying, selling, or holding any security.
