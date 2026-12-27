#!/usr/bin/env bash
# Generate Qavorel directional signals from existing outputs and open the report.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

export QAVOREL_DIRECTIONAL_SIGNALS="${QAVOREL_DIRECTIONAL_SIGNALS:-true}"
export ALPHAHUNTER_DIRECTIONAL_SIGNALS="${ALPHAHUNTER_DIRECTIONAL_SIGNALS:-$QAVOREL_DIRECTIONAL_SIGNALS}"
PYTHON_BIN="${QAVOREL_PYTHON_BIN:-${ALPHAHUNTER_PYTHON_BIN:-python3}}"
echo "Generating Qavorel directional signals..."
"$PYTHON_BIN" -m projects.alphahunter.nightly.run --signals-only --directional-signals
"$REPO_ROOT/scripts/open_report.sh" projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md
echo "Directional signal report ready."
