#!/usr/bin/env python3
"""Run every pytest directory in the repository as an isolated suite.

The repo contains duplicate test module names and local `support` helpers, so a
single `pytest projects` collection collides. This runner executes each tests
directory separately and fails if any suite fails.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def discover_test_dirs() -> list[Path]:
    dirs = sorted({path.parent for path in REPO_ROOT.joinpath("projects").rglob("test_*.py")})
    return dirs


def main() -> int:
    failures: list[str] = []
    test_dirs = discover_test_dirs()
    if not test_dirs:
        print("No test directories found.", file=sys.stderr)
        return 2
    for test_dir in test_dirs:
        rel = test_dir.relative_to(REPO_ROOT)
        print(f"\n=== pytest {rel} ===", flush=True)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(rel), "-q", "--tb=line"],
            cwd=REPO_ROOT,
        )
        if result.returncode != 0:
            failures.append(str(rel))
    if failures:
        print("\nFailed suites:")
        for item in failures:
            print(f"- {item}")
        return 1
    print(f"\nAll {len(test_dirs)} test suites passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
