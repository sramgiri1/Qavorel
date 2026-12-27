#!/usr/bin/env bash
# Send a test Qavorel digest email using existing outputs.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

echo "Sending Qavorel test digest email..."
PYTHON_BIN="${QAVOREL_PYTHON_BIN:-${ALPHAHUNTER_PYTHON_BIN:-python3}}"
"$PYTHON_BIN" -m projects.alphahunter.automation.run_premarket --send-digest-test
echo "Test email command complete."
