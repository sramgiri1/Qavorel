# Qavorel Dashboard — Stack Decision (M29A.0)

**Phase:** M29A.0 — Dashboard Mockup Using Existing UI Repos
**Status:** Mockup only. Static sample data. No backend, no broker calls.

## Decision

Build the V1 dashboard on **existing UI frameworks**, not a bespoke end-to-end frontend, and **not** a third-party trading dashboard that ships its own broker logic.

| Concern | Choice | Why | Phase |
|---|---|---|---|
| Layout / shell / styling | **Tabler** (visual language) | Mature Bootstrap-based admin template; dark sidebar + light workspace + compact cards/tables match the financial-ops feel without custom design work. | Mockup adopts Tabler-style structure now; full Tabler CSS can drop in later. |
| Mockup runtime | **Static HTML / CSS / vanilla JS** | Zero build chain. Opens with `open file.html`. No React/Node required for V1. | Now |
| Local action server | **FastAPI** | Python-native, sits next to existing Qavorel CLI; serves POST-only actions and run status. | Later |
| Server-driven UI actions | **HTMX** | POST-only partial swaps keep dashboard state out of the source-of-truth path; no SPA state to drift. | Later |
| Financial charts | **TradingView Lightweight Charts** | Purpose-built price/volume rendering; tear-sheet + analyze charts. | Later |
| Data tables | **AG Grid Community** | Research candidates, positions, rejections — filter/sort at scale. | Later |
| Sentiment / portfolio / sector charts | **Apache ECharts** | Heatmaps, breadth, sector scores, exposure. | Later |

## Why not a custom end-to-end UI

- Slower to build, harder to maintain, and re-implements solved problems (layout, tables, charts).
- A custom UI tempts duplicating every CLI flag. The dashboard should surface **smart profiles** (sandbox-5, live-5, research) — not mirror the flag surface.

## Why not an external trading dashboard repo

- External trading dashboards ship their **own broker logic and order routing**. That conflicts with Qavorel's execution-safety architecture, where execution fill must validate quote, OHLCV, plan, news, entry readiness, reward/risk, holdings and broker safety **before** ticket creation, and where live profiles are locked.
- The dashboard must **never** become the source of truth. It renders state and requests actions; the Qavorel execution contract (`sandbox_place`, `sandbox_preview`, `production_preview`, `live_canary_locked`, `live_place_locked`) stays authoritative.

## Hard constraints honored in this mockup

- No broker actions. No E*TRADE calls. No sandbox/production orders placed.
- No production place endpoint. Live trading not unlocked.
- No secrets exposed (Provider Health shows status only, credentials hidden).
- No React/Node build chain in V1.
- Production preview remains preview-only. Live profiles remain locked.

## Future integration points (prepared, not wired)

- `data-mock` action buttons map 1:1 to future HTMX `hx-post` targets on a FastAPI action server.
- `*_data.json` is the single static data source now; later replaced by FastAPI read endpoints.
- Chart placeholders mark exact mount points for Lightweight Charts / ECharts.
- Tables are plain `<table>` now; column structure matches a later AG Grid swap.
- Confirmation-phrase gating mirrors the execution contract's preview→confirm→place sequencing.

## Files in this phase

```
qavorel_dashboard_mockup.html          # shell: sidebar, topbar, modals
qavorel_dashboard_mockup.css           # Tabler-style design tokens + components
qavorel_dashboard_mockup.js            # routing, 12 screen renderers, safety gating
qavorel_dashboard_mockup_data.json     # static sample data
qavorel_dashboard_stack_decision.md    # this file
qavorel_dashboard_review_checklist.md  # human review checklist
qavorel_dashboard_mockup_quality.html  # quality checker report (visual)
qavorel_dashboard_mockup_quality.json  # quality checker result (machine)
screens/contact_sheet.png              # screen contact sheet
```
