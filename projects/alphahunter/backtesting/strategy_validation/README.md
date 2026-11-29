# Strategy Validation

This package simulates the intended Qavorel Top Setups trade rules before any broker preview or placement workflow can be considered live-ready.

Migration note: internal imports still use `projects.alphahunter` during the Qavorel transition.

It validates limit-style entry, target/invalidation exits, time horizon handling, no same-day exits, and minimum evidence thresholds. Live trading remains blocked unless the validation report satisfies the configured thresholds.
