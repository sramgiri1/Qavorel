#!/usr/bin/env bash
# Build and open the AlphaHunter HTML digest preview.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

echo "Building AlphaHunter digest preview..."
PYTHON_BIN="${ALPHAHUNTER_PYTHON_BIN:-python3}"
"$PYTHON_BIN" -m projects.alphahunter.automation.run_premarket --preview-digest
open projects/alphahunter/output/automation/digests/previews/latest_preview.html
echo "Preview opened."
