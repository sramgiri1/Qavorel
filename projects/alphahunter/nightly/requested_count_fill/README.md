# Qavorel Requested-Count Fill

The requested-count fill engine runs before nightly email rendering. It resolves
requested section counts, evaluates expanded local candidate pools, applies the
Qavorel actionability gate, writes fill status/diagnostics, and blocks normal
email rendering when required counts are not filled.

It does not place trades, call brokers, or invent plan levels. Provider budgets
remain controlled by the upstream nightly run.
