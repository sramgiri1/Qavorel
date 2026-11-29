# Qavorel Future Live Canary Safety Spec

This document defines requirements for a future M27B live-canary implementation.
It is documentation only in M27A. Live trading remains locked.

Future live canary requirements:

- One share only.
- One ticker only.
- Production preview is required first.
- Production place is allowed only after preview success.
- Manual confirmation phrase is required.
- Max notional cap is required.
- Live kill switch must be explicitly configured for pass mode.
- Market orders are not allowed.
- Options are not allowed.
- Short selling is not allowed.
- Regular session only.
- Good-for-day only.
- Fresh quote is required.
- News gate is required.
- Research plan must be valid.
- Account read-only check must pass.
- Post-place order-status reconciliation is required.
- Position reconciliation is required.
- Same-day exit is emergency-only.
- Audit log is required.
- Live-order email is required.

M27A does not implement production place and does not unlock `live-canary-1`
or `live-5`.
