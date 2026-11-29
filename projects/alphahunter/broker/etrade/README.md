# Native E*TRADE Adapter

Qavorel Preview Desk implements its own E*TRADE OAuth 1.0a signing, read-only account sync, sandbox validation, production preview-only, and guarded live order paths.

Migration note: internal imports still use `projects.alphahunter` during the Qavorel transition.

No `pyetrade` dependency is used, vendored, copied, or imported.

Default posture:

- Broker disabled.
- Read-only disabled.
- Sandbox preview/place disabled.
- Production preview disabled.
- Live placement disabled.
- Kill switch enabled.
- Market orders, options, short selling, and same-day exits blocked.

Use the CLI commands only after configuring E*TRADE credentials in the environment and explicitly enabling the relevant mode.
