#!/usr/bin/env bash
# Open a local report on macOS or Linux without assuming the macOS `open` binary.
set -euo pipefail

TARGET="${1:-}"
if [[ -z "$TARGET" ]]; then
  echo "Usage: scripts/open_report.sh <path>" >&2
  exit 2
fi

if [[ ! -e "$TARGET" ]]; then
  echo "Report path does not exist: $TARGET" >&2
  exit 1
fi

if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$TARGET" >/dev/null 2>&1 || echo "Report ready: $TARGET"
elif command -v open >/dev/null 2>&1; then
  open "$TARGET" >/dev/null 2>&1 || echo "Report ready: $TARGET"
elif command -v python3 >/dev/null 2>&1; then
  python3 - "$TARGET" <<'PY' || echo "Report ready: $TARGET"
import sys, webbrowser
webbrowser.open(sys.argv[1])
PY
else
  echo "Report ready: $TARGET"
fi
