#!/usr/bin/env bash
# Final local production validation for Qavorel.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ "${1:-}" == "--help" ]]; then
  cat <<'EOF'
Usage: scripts/qavorel_validate.sh [--quick|--full] [--skip-tests] [--skip-scanner] [--send-test-email] [--with-directional-signals]

Runs local setup/config/provider/email/report validation and writes:
  projects/alphahunter/output/local_ops/latest_validation_report.md

This script does not send real email unless --send-test-email is passed.
EOF
  exit 0
fi

if [[ -f ".env" ]]; then
  set -a
  source ".env"
  set +a
fi

mkdir -p projects/alphahunter/output/local_ops
PYTHON_BIN="${QAVOREL_PYTHON_BIN:-${ALPHAHUNTER_PYTHON_BIN:-python3}}"

echo "Qavorel local validation"
echo "Repo: $REPO_ROOT"

"$PYTHON_BIN" -m projects.alphahunter.local_ops.validation_runner "$@"
