# Qavorel Dashboard — Review Checklist (M29A.0)

Mockup-only review. Static sample data. No backend or broker calls.
Open: `open projects/alphahunter/output/dashboard/mockups/qavorel_dashboard_mockup.html`

## Comprehension

- [ ] **Is Home understandable in 10 seconds?** Latest run, market regime, sandbox P/L, orders today, execution fill, provider health, report quality, and live-locked are all visible above/near the fold.
- [ ] **Can the user see live trading is locked?** Sidebar "Locked" badge, footer lock pill, Home "Live Trading" card, and a dedicated locked banner on the Live screen.
- [ ] **Can the user see sandbox orders placed today?** Home "Orders Placed Today = 0 (Sandbox · 0 live)".
- [ ] **Can the user understand why 0 orders were placed?** Execution Fill banner: 3 eligible built, 0 released, placement `blocked_partial_batch`; rejection table explains the funnel.

## Safety & separation

- [ ] **Can research be started from the Research screen?** Research screen has a Run Research action and renders candidates in AG Grid Community with filters and freshness sorting.
- [ ] **Are sandbox place controls safely gated?** "Place Sandbox Batch" is disabled until a preview is run AND the confirmation phrase `PLACE SANDBOX 10 ORDERS` is typed. Same for sell (`SELL SANDBOX GOOGL,V`).
- [ ] **Are live controls disabled?** "Place Live Canary" and "Place Live Batch" are locked; clicking shows the "Live trading is locked" modal. No production place endpoint or button exists.
- [ ] **Is there a clear sandbox vs live distinction?** Env tag (Sandbox), per-screen safety panels, and the locked Live screen.
- [ ] **Is the safety status visible on trading screens?** Sandbox screen Safety panel: environment, production endpoint used = false, live orders = 0, preview before place = required.

## Workflows

- [ ] **Is ticker analysis easy to run/open?** Analyze screen has ticker/period/interval, toggles, and Run / Open Report / Promote buttons (mock).
- [ ] **Are provider issues visible?** Provider Health screen lists each provider with status; degraded ones flagged; no secrets shown.
- [ ] **Are report links easy to find?** Reports center lists all reports with relative links (no long absolute paths as primary UI).
- [ ] **Is there an action audit?** Action Log shows time/action/status/profile/broker preview/broker place/production endpoint/live orders/output.

## Warnings & clarity

- [ ] **Are warnings clear?** Amber banners on Home, Execution Fill, Provider Health, Earnings; lock banners on Live and Sandbox.
- [ ] **Is the no-hold-through-earnings risk noted?** Earnings screen risk note present.

## Sign-off

- [ ] Reviewer: ____________________   Date: __________
- [ ] Quality checker passed (`qavorel_dashboard_mockup_quality.html`)
- [ ] Approved to proceed to backend-wiring phase (FastAPI + HTMX)
