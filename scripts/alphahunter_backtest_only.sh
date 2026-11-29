#!/usr/bin/env bash
# Run AlphaHunter lightweight backtest only and open its report.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

echo "Running AlphaHunter lightweight backtest only..."
PYTHON_BIN="${ALPHAHUNTER_PYTHON_BIN:-python3}"
"$PYTHON_BIN" -m projects.alphahunter.nightly.run --backtest-only
open projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md
echo "Backtest report opened."
