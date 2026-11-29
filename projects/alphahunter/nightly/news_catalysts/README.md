# Qavorel News Catalysts

This module checks ticker-level news before final research output is used for sandbox-paper eligibility.

Provider order defaults to FMP stable stock news, Finnhub company news, then local cache. Reports may still render when news is unavailable, but sandbox-paper tickets fail closed unless an explicit override is used.

Outputs are written under:

`projects/alphahunter/output/nightly/news_catalysts/`

Cache files are written under:

`projects/alphahunter/output/cache/news_catalysts/`
