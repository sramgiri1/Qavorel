#!/usr/bin/env bash
# Generate AlphaHunter directional signals from existing outputs and open the report.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

export ALPHAHUNTER_DIRECTIONAL_SIGNALS=true
PYTHON_BIN="${ALPHAHUNTER_PYTHON_BIN:-python3}"
echo "Generating AlphaHunter directional signals..."
"$PYTHON_BIN" -m projects.alphahunter.nightly.run --signals-only --directional-signals
open projects/alphahunter/output/nightly/directional_signals/latest_directional_signals.md
echo "Directional signal report opened."
