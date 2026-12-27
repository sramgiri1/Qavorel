#!/usr/bin/env bash
# Run the full Qavorel pre-market flow manually.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

mkdir -p projects/alphahunter/output/automation
PYTHON_BIN="${QAVOREL_PYTHON_BIN:-${ALPHAHUNTER_PYTHON_BIN:-python3}}"
echo "Running Qavorel pre-market flow..."
"$PYTHON_BIN" -m projects.alphahunter.automation.run_premarket --force 2>&1 | tee projects/alphahunter/output/automation/manual_run.log
echo "Qavorel manual run complete."
