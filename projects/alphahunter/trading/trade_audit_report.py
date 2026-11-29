"""Trade audit report CLI helper."""

from __future__ import annotations

from projects.alphahunter.broker.broker_audit import render_latest_audit_report


def main() -> int:
    path = render_latest_audit_report()
    print(f"Trade audit report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

