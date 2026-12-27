# Qavorel Dashboard

This module renders the local Qavorel dashboard from source mock data or the
latest generated Qavorel artifacts.

The dashboard has two localhost modes:

- **Monitor mode (default).** `--serve` binds to `127.0.0.1` and serves generated
  artifacts. POST/PUT/DELETE return 405. Buttons stay disabled unless the action
  server is enabled.
- **Action-server mode.** Restart with `--dashboard-actions-enabled` to expose
  the local action server. Approved workflows can then run from the dashboard,
  including research refresh, sandbox preview, production preview, and E*TRADE
  connection actions.

## Action server, token security, and broker actions

When `--dashboard-actions-enabled` is set:

- The server creates or reuses a localhost session token stored with `0600`
  permissions.
- Browser actions must send that bearer token. Status GETs also require it.
- The token is not written into served dashboard JSON or HTML.
- Broker actions stay behind confirmation phrases, preview manifests, and the
  existing live-lock / sandbox gates.
- Production place does not exist. Live placement remains locked.
- Place-from-preview stays hidden/disabled until the dashboard place bridge is
  explicitly supported. Preview can still run.

OAuth authorization URLs are not returned to the browser. The dashboard uses a
local redirect path bound to a one-time `flow_id`.

## Real Artifact Dashboard

```bash
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate --real-artifacts
```

Outputs:

- `projects/alphahunter/output/dashboard/latest_dashboard.html`
- `projects/alphahunter/output/dashboard/latest_dashboard.json`
- `projects/alphahunter/output/dashboard/latest_dashboard_quality.html`

## Localhost Viewer

Monitor-only:

```bash
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate --real-artifacts --serve --port 8766
```

Action server enabled:

```bash
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate --real-artifacts --serve --port 8766 --dashboard-actions-enabled
```

The viewer binds to `127.0.0.1` and serves `projects/alphahunter/output`.
Responses include a strict Content-Security-Policy. AG Grid is vendored locally
under `dashboard/ui/static/vendor/ag-grid/`.

## Headless UI tests

```bash
python3 -m pip install -e ".[dev,ui]"
python3 -m playwright install chromium
python3 -m pytest projects/alphahunter/dashboard/tests/ui -q
```

The suite boots the local Command Center server in monitor and action-server
modes, then drives Home, Research, Earnings, Sandbox, broker/OAuth, grids, and
confirmation dialogs in headless Chromium. If Playwright or Chromium is not
installed, these tests skip so `python3 scripts/run_full_pytest.py` still passes.

## Static Mockup

```bash
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate-mockup
```

Mockup outputs are written to `projects/alphahunter/output/dashboard/mockups/`.
