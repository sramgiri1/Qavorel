#!/usr/bin/env bash
# Backward-compatible alias for scripts/qavorel_backtest_only.sh
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "$REPO_ROOT/scripts/qavorel_backtest_only.sh" "$@"
