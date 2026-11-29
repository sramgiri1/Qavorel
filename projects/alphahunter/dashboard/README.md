# Qavorel Dashboard

This module renders the local Qavorel dashboard from source mock data or the
latest generated Qavorel artifacts.

M29A.2 is read-only:

- No backend action server is enabled.
- Frontend buttons are placeholders or report links only.
- No scanner, provider, broker preview, sandbox place, production preview,
  production place, or live order is launched from the dashboard.
- Production place does not exist.
- Live placement remains locked.
- Dashboard state is display state only, not a source of truth.

## Real Artifact Dashboard

```bash
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate --real-artifacts
```

Outputs:

- `projects/alphahunter/output/dashboard/latest_dashboard.html`
- `projects/alphahunter/output/dashboard/latest_dashboard.json`
- `projects/alphahunter/output/dashboard/latest_dashboard_quality.html`

## Localhost Viewer

```bash
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate --real-artifacts --serve --port 8766 --open
```

The viewer binds to `127.0.0.1` and serves only
`projects/alphahunter/output`. POST, PUT, and DELETE return 405.

## Static Mockup

```bash
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate-mockup
```

Mockup outputs are written to `projects/alphahunter/output/dashboard/mockups/`.
