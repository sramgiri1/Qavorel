# AlphaHunter Stock Universe Builder

Phase 3 defines the eligible scan universe for Nexus AlphaHunter. The universe builder decides which seed symbols may be scanned by future signal and scoring systems, and records why each symbol was included or excluded.

Universe membership is not investment advice, not a recommendation to buy, sell, or hold securities, and not a promise of returns.

## Purpose

The universe builder creates a clean, reproducible, auditable stock universe from objective filters. It answers:

- Which stocks are eligible for AlphaHunter scanning?
- Which stocks are excluded?
- Why was each stock included or excluded?
- Which market cap bucket does each included stock belong to?
- Is the universe reproducible from stored inputs?
- Is every decision auditable?

## Candidate Symbols vs Eligible Universe

A seed symbol is only an input candidate. It can come from a local seed file or, in future phases, a provider-backed security master.

An eligible universe record is a normalized security that passed all configured filters. Future signal and scoring systems should use eligible universe records, not raw seed symbols.

## Input Modes

Phase 3 supports:

- `seed_file`: loads symbols from `config/universe_seed.example.json`, then uses a provider to fetch normalized company, security, and price data.
- `provider`: reserved for future provider-backed universe ingestion. Phase 3 still uses seed symbols because Phase 2 providers do not expose full security-master enumeration yet.

The default provider is `mock`, using Phase 2 provider contracts and Phase 3 mock universe fixtures. No live data is fetched.

## Default Inclusion Filters

The default universe includes:

- US-listed common stocks and ADRs
- active securities only
- primary listings only
- market cap from `$300M` to `$50B`
- share price above `$3`
- average daily dollar volume above `$5M`
- at least `60` trading days of price history
- valid company profile
- valid security record
- acceptable data quality

## Default Exclusion Filters

The default universe excludes:

- ETFs
- ETNs
- warrants
- preferred shares
- units
- closed-end funds
- inactive securities
- OTC and pink sheet securities unless explicitly enabled
- duplicate share classes unless explicitly allowed
- missing tickers
- missing company identity
- missing security records
- insufficient price history
- low dollar-volume securities

Each exclusion is written with a reason code such as `security_type_excluded`, `market_cap_below_min`, or `insufficient_price_history`.

## Market Cap Buckets

Market cap buckets live in `config/market_cap_buckets.json`:

- `micro_cap`: `$300M` to `$1B`
- `small_cap`: `$1B` to `$5B`
- `mid_cap`: `$5B` to `$20B`
- `large_emerging`: `$20B` to `$50B`
- `out_of_range_below`: below `$300M`
- `out_of_range_above`: above `$50B`
- `unknown`: missing market cap

## Price and Volume Calculations

The builder uses adjusted close when available, falling back to close.

- `latest_share_price`: latest adjusted close or close.
- `average_daily_volume`: average volume over the configured lookback window.
- `average_daily_dollar_volume`: average of adjusted close times volume over the lookback window.

If price history has fewer than the configured minimum trading days, the security is excluded unless a future config explicitly allows missing price history.

## Audit Trail

Each build writes an audit file to:

```text
projects/alphahunter/output/universe/audit_{timestamp}.json
```

The audit includes:

- config hash
- seed file hash
- provider status summary
- included and excluded counts
- filter results by ticker
- source references by ticker
- inclusion and exclusion summaries
- warnings and errors

The audit file can answer why a ticker was included or excluded.

## Output Files

Build outputs are written to `projects/alphahunter/output/universe/`:

- `latest_universe.json`: included records only.
- `latest_exclusions.json`: excluded records and reasons.
- `latest_summary.json`: build summary and counts.
- `latest_universe.md`: human-readable build report.
- `audit_{timestamp}.json`: full audit trail.

## Run Builder

```bash
PYTHONDONTWRITEBYTECODE=1 python3 projects/alphahunter/universe/scripts/build_universe.py
```

You can pass a config path:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 projects/alphahunter/universe/scripts/build_universe.py projects/alphahunter/universe/config/universe_config.example.json
```

## Run Smoke Test

```bash
PYTHONDONTWRITEBYTECODE=1 python3 projects/alphahunter/universe/scripts/universe_smoke_test.py
```

The smoke test uses the mock provider, confirms `TEST` and `MOCKA` are included, confirms expected mock exclusions, and makes no network calls.

## Run Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s projects/alphahunter/universe/tests
```

## Future Phase Usage

Phase 4 signal generation should consume `latest_universe.json` as the scan boundary. Future systems should not scan excluded symbols unless a new audited universe build includes them.

The universe builder does not score stocks, rank stocks, generate signals, run agents, trade, or recommend securities.

