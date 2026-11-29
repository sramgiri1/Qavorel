#!/usr/bin/env bash
# Run AlphaHunter health check only and open the health report.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

echo "Running AlphaHunter health check..."
PYTHON_BIN="${ALPHAHUNTER_PYTHON_BIN:-python3}"
"$PYTHON_BIN" -m projects.alphahunter.automation.run_premarket --health-check-only
open projects/alphahunter/output/ops/latest_health.md
echo "Health report opened."
