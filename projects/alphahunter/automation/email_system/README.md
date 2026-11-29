# Qavorel Email System

All polished, user-facing Qavorel emails should be rendered through `QavorelEmailContract`.

The contract enforces:

- Qavorel logo in the hero.
- Generated timestamp.
- Human-readable subject and labels.
- Source Confidence.
- Safety Status.
- Report Status.
- Plain-text and HTML bodies.
- Inline CID image records for email sends.
- Quality checks before output is used.

Generate representative fixtures:

```bash
python3 -m projects.alphahunter.automation.email_system.email_fixtures --generate
```

Run latest-output quality checks:

```bash
python3 -m projects.alphahunter.automation.email_system.email_quality --check-all-latest
```
