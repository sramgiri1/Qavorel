# Qavorel Smart Profiles

Smart profiles expand short user-facing commands into explicit `run_premarket`
flags with execution-mode safety checks.

Enabled profiles:

- `research-5`
- `sandbox-preview-5`
- `sandbox-5`
- `paper-5`
- `paper-refresh`
- `paper-performance`
- `earnings-tomorrow`
- `portfolio`
- `sell-all-sandbox`
- `prod-preview-1`

Locked profiles:

- `live-canary-1`
- `live-5`

Live profiles are intentionally locked in this build. Smart profiles may write
resolution and quality reports, but they must not enable production/live order
placement.
