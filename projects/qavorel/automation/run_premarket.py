"""Qavorel CLI alias for the legacy projects.alphahunter automation runner."""

from __future__ import annotations

from projects.alphahunter.automation._runner_impl import main


if __name__ == "__main__":
    raise SystemExit(main())

