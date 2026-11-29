# AlphaHunter M14 News and Catalyst Lite

M14 adds deterministic news and catalyst classification for the current scanner candidate set. It checks Top 25 Brain v2 candidates, triage review queue tickers, and important alert tickers instead of scanning the full universe, which keeps the local Mac run bounded and lowers provider-rate pressure.

## What It Detects

- Product launches and platform releases
- Partnerships and integrations
- Customer wins, contracts, deployments, and government awards
- Earnings and guidance-related updates
- Analyst rating or target actions
- Financing, legal, regulatory, management, cybersecurity, M&A, healthcare, defense, AI, and datacenter categories

Classification is rule-based. It does not use an LLM, does not infer beyond provider headlines/summaries, and can be incomplete or incorrect.

## Providers

FMP is the primary news source when `ALPHAHUNTER_FMP_API_KEY` is present. Finnhub is reserved as an optional future news fallback. Missing news does not heavily penalize candidates; the run records provider status and continues.

## Outputs

- `projects/alphahunter/output/nightly/news/latest_news.json`
- `projects/alphahunter/output/nightly/news/latest_catalysts.json`
- `projects/alphahunter/output/nightly/news/latest_news_summary.json`
- `projects/alphahunter/output/nightly/news/latest_news_report.md`
- `projects/alphahunter/output/nightly/news/tickers/{TICKER}_news.json`
- `projects/alphahunter/output/nightly/news/history/{YYYY-MM-DD}_news.json`

## Commands

Default scanner with news:

```bash
python3 -m projects.alphahunter.nightly.run
```

Disable news:

```bash
python3 -m projects.alphahunter.nightly.run --disable-news
```

News only:

```bash
python3 -m projects.alphahunter.nightly.run --news-only
```

Refresh news cache:

```bash
python3 -m projects.alphahunter.nightly.run --refresh-news-cache
```

Open news report:

```bash
open projects/alphahunter/output/nightly/news/latest_news_report.md
```

Preview email digest with news:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

## Integration

M14 writes catalyst metadata that Brain v2 can attach, Smart Alerts can use for catalyst alerts, triage can route candidates into Catalyst Watch, and M12 digest can render a compact News & Catalysts section.

This module is for research workflow prioritization only and is not investment advice.
