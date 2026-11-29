# AlphaHunter M9 Universe Expansion and Cleanup

M9 builds a cleaner scanner universe from local source files, manual includes, manual excludes, persistent exclusions, deterministic rules, and optional provider enrichment.

Universe management only controls scanner eligibility. It does not create research conclusions, execute trades, place orders, or recommend securities.

## Source Files

Default config:

```text
projects/alphahunter/nightly/config/universe_config.example.json
```

Inputs:

- `universe_seed.csv`: current compact scanner seed.
- `expanded_universe_seed.csv`: broader local seed for M9.
- `manual_include.csv`: user-managed include list.
- `manual_exclude.csv`: user-managed exclude list.
- `persistent_exclusions.csv`: long-running exclusions.
- `universe_rules.json`: security type, ticker pattern, exchange, and keyword rules.
- `sector_targets.example.json`: diagnostic targets only.

## Seed vs Final Universe

`universe_seed.csv` is the original M1 starter file.

`final_universe.csv` is the cleaned M9 output:

```text
projects/alphahunter/output/nightly/universe/final_universe.csv
```

The builder also writes a compatibility file:

```text
projects/alphahunter/output/nightly/universe/final_universe_compat.csv
```

Both include a `ticker` column so the scanner can load them.

## Manual Include and Exclude

Manual includes can keep a symbol in the scan candidate set through soft data warnings, but they do not bypass hard exclusions such as invalid symbols, funds, warrants, units, excluded exchanges, SPAC-like names, or provider failures.

Manual excludes are hard exclusions.

Persistent exclusions are hard exclusions until the user edits the CSV.

## Hard Exclusions and Soft Suggestions

Hard exclusions include:

- blank or invalid symbols
- manual excludes
- persistent exclusions
- ETFs, funds, trusts, notes, and similar products
- preferred shares, warrants, rights, and units
- OTC or pink sheet symbols when disabled
- SPAC-like names when disabled
- provider errors
- price below minimum
- market cap below or above configured range
- liquidity below minimum
- insufficient price history

Soft cleanup suggestions include low provider quality, missing market cap, missing fundamentals, missing sector, provider conflicts, and other data quality concerns.

## Provider Enrichment

When enabled, M9 uses the existing M3 provider router to enrich symbols with company name, exchange, sector, industry, price, market cap, liquidity, price history length, and provider quality fields.

No paid provider is required. yfinance fallback remains available.

Universe builds should be run manually or scheduled separately. The pre-market automation does not rebuild the universe every morning by default because enrichment can take time and can hit provider limits.

## Outputs

```text
projects/alphahunter/output/nightly/universe/final_universe.csv
projects/alphahunter/output/nightly/universe/final_universe_compat.csv
projects/alphahunter/output/nightly/universe/final_universe.json
projects/alphahunter/output/nightly/universe/eligible_universe.csv
projects/alphahunter/output/nightly/universe/excluded_universe.json
projects/alphahunter/output/nightly/universe/universe_summary.json
projects/alphahunter/output/nightly/universe/universe_report.md
projects/alphahunter/output/nightly/universe/enriched_candidates.json
projects/alphahunter/output/nightly/universe/history/{YYYY-MM-DD}_universe.json
projects/alphahunter/output/nightly/universe/exclusions/latest_exclusions.json
projects/alphahunter/output/nightly/universe/exclusions/latest_exclusions.md
```

## Commands

Build universe:

```bash
python3 -m projects.alphahunter.nightly.run --build-universe
```

Run scanner using M9 universe:

```bash
python3 -m projects.alphahunter.nightly.run --use-m9-universe
```

Disable M9 universe:

```bash
python3 -m projects.alphahunter.nightly.run --disable-m9-universe
```

Custom universe config:

```bash
python3 -m projects.alphahunter.nightly.run --build-universe --universe-config projects/alphahunter/nightly/config/universe_config.example.json
```

Open report:

```bash
open projects/alphahunter/output/nightly/universe/universe_report.md
```

If the final M9 universe file is missing, the scanner falls back to `universe_seed.csv`.

## Disclaimer

Required universe report disclaimer:

```text
This universe report is for scanner configuration and research workflow management only. It is not investment advice and does not recommend buying, selling, or holding any security.
```

M10 should improve provider reliability and field mapping for market cap, fundamentals, earnings dates, news, and provider conflict handling.
