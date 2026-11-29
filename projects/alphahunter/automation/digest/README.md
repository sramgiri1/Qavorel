# AlphaHunter M12 Email Digest

M12 turns the existing nightly scanner outputs into a compact HTML-first pre-market digest with a plain-text fallback. It reads existing JSON and Markdown reports, builds focused sections, writes local preview files, and passes the rendered content to the M2 emailer.

The digest is presentation only. It does not change scanner scores, candidate logic, provider data, or any report archive.

## Outputs

```text
projects/alphahunter/output/automation/digests/latest_email_digest.html
projects/alphahunter/output/automation/digests/latest_email_digest.txt
projects/alphahunter/output/automation/digests/latest_email_digest.json
projects/alphahunter/output/automation/digests/previews/latest_preview.html
```

## Sections

- Scanner status and run health
- Smart alerts
- News & Catalysts
- Review queue
- New entrants
- Rising candidates
- Confirmed watchlist
- High-risk and low-confidence warnings
- Weak outcome warnings
- Upcoming earnings watch
- Lightweight backtest snapshot
- Provider quality summary
- Full report paths

The News & Catalysts section comes from M14 and remains short: top catalyst records, risk catalyst records, manual-review flags, source/publisher, age, and source URL when available.

## Commands

Preview digest without sending:

```bash
python3 -m projects.alphahunter.automation.run_premarket --preview-digest
```

Send a test digest email:

```bash
python3 -m projects.alphahunter.automation.run_premarket --send-digest-test
```

Run normal pre-market flow:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force
```

Send plain text only:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force --plain-text-email
```

Disable HTML digest:

```bash
python3 -m projects.alphahunter.automation.run_premarket --force --disable-html-digest
```

Open preview:

```bash
open projects/alphahunter/output/automation/digests/previews/latest_preview.html
```

## Safety

Digest safety checks require the digest disclaimer, block recommendation-style language outside the allowed disclaimer, and check that configured provider or SMTP secret values are not present in rendered output.

The digest is for research workflow prioritization only and is not investment advice.
