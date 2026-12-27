#!/usr/bin/env bash
# Run Qavorel lightweight backtest only and open its report.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

echo "Running Qavorel lightweight backtest only..."
PYTHON_BIN="${QAVOREL_PYTHON_BIN:-${ALPHAHUNTER_PYTHON_BIN:-python3}}"
"$PYTHON_BIN" -m projects.alphahunter.nightly.run --backtest-only
"$REPO_ROOT/scripts/open_report.sh" projects/alphahunter/output/nightly/backtests/latest_lightweight_backtest.md
echo "Backtest report ready."
