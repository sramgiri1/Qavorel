#!/usr/bin/env bash
# Run Qavorel health check only and open the health report.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

echo "Running Qavorel health check..."
PYTHON_BIN="${QAVOREL_PYTHON_BIN:-${ALPHAHUNTER_PYTHON_BIN:-python3}}"
"$PYTHON_BIN" -m projects.alphahunter.automation.run_premarket --health-check-only
"$REPO_ROOT/scripts/open_report.sh" projects/alphahunter/output/ops/latest_health.md
echo "Health report ready."
