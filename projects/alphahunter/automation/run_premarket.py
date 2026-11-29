"""CLI runner for Qavorel market brief automation."""

from __future__ import annotations

import os
import sys

if __package__ in (None, ""):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if sys.path and os.path.abspath(sys.path[0]) == script_dir:
        sys.path.pop(0)
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(script_dir)))
    sys.path.insert(0, repo_root)
    from projects.alphahunter.automation._runner_impl import main
else:
    from ._runner_impl import main


if __name__ == "__main__":
    raise SystemExit(main())
