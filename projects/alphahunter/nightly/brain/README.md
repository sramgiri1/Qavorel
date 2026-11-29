# AlphaHunter Brain v2

Brain v2 is the practical M4 ranking layer for the nightly scanner. It does not replace the M1/M3 score or provider data; it adds a research-candidate ranking layer using the existing score, sector-relative rank, momentum, volume, tailwinds, optional catalysts, optional earnings dates, risk flags, confidence, and prior-run history.

Brain v2 is deterministic and uses only stored scanner/provider inputs. It does not execute trades, create recommendations, use LLM reasoning, parse earnings transcripts, or fetch data directly.

Outputs are written by the scanner to:

- `projects/alphahunter/output/nightly/brain_v2_top_25.json`
- `projects/alphahunter/output/nightly/brain_v2_summary.json`
- `projects/alphahunter/output/nightly/history/{YYYY-MM-DD}_scanner_results.json`
- `projects/alphahunter/output/nightly/state/latest_state.json`
- `projects/alphahunter/output/nightly/state/previous_state.json`
- `projects/alphahunter/output/nightly/state/watchlist_state.json`

