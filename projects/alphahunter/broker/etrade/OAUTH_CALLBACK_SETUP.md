# E*TRADE OAuth Callback Setup

Qavorel uses manual verifier flow by default. That means Qavorel opens or prints
an E*TRADE authorization URL, you sign in with E*TRADE, and you paste the
verifier code back into Qavorel.

The optional localhost callback helper can capture the verifier automatically
only when E*TRADE has associated the callback URL with your consumer key.

Example callback URL:

```text
http://127.0.0.1:8765/
```

Run:

```bash
python3 -m projects.alphahunter.broker.etrade.etrade_reauth_assistant \
  --production \
  --use-local-callback \
  --callback-port 8765
```

If the callback is not configured with E*TRADE, use the manual verifier flow:

```bash
python3 -m projects.alphahunter.broker.etrade.etrade_reauth_assistant --production
python3 -m projects.alphahunter.broker.etrade.etrade_reauth_assistant --production --verifier CODE
```

Qavorel does not automate username/password login and does not store verifier
codes in user-facing reports.
