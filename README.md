# Qavorel

Market research, ticker analysis, earnings analysis, and a local dashboard.
The Python package remains `projects.alphahunter` for compatibility.

## Local setup

Run commands from this repository root. Configure provider credentials in a
local `.env` using `.env.example`. Generated reports and broker state are
created under `projects/alphahunter/output/` and are excluded from Git.

```sh
python3 -m projects.alphahunter.dashboard.qavorel_dashboard --generate --real-artifacts --serve --port 8766 --dashboard-actions-enabled
python3 -m projects.alphahunter.automation.run_premarket --smart-profile ticker-analysis --ticker NBIS --provider-mode live --ticker-analysis-output-only
python3 -m projects.alphahunter.automation.run_premarket --smart-profile paper-5
```

Install the pinned runtime and test dependencies from the repository root:

```sh
python3 -m pip install -e ".[dev]"
python3 scripts/run_full_pytest.py
```

Command Center browser tests need the optional UI extras:

```sh
python3 -m pip install -e ".[dev,ui]"
python3 -m playwright install chromium
python3 -m pytest projects/alphahunter/dashboard/tests/ui -q
```

Existing workflow documentation is under `projects/alphahunter/docs/` and the
individual package README files.

## Secret checks

Install Gitleaks and run `gitleaks dir . --redact` before committing.
Enable the included staged-content check with:

```sh
git config core.hooksPath .githooks
```

The hook requires Gitleaks and scans the staged snapshot. Keep passwords,
provider keys, OAuth state, account records, reports, and local caches out of
commits. `.env.example` contains placeholders only.
