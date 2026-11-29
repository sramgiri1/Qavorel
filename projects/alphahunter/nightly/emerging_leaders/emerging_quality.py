"""Quality checks for Emerging Leader outputs."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_metadata, brand_text
from projects.alphahunter.branding.brand_assets import favicon_data_uri


REQUIRED_CARD_FIELDS = [
    "current_price",
    "breakout_level",
    "entry_zone",
    "target_1",
    "target_2",
    "invalidation_level",
    "reward_risk",
    "time_horizon",
    "activation_trigger",
    "review_signals",
    "atr_check",
    "volume_confirmation",
    "relative_strength",
    "thesis_bullets",
    "caution_bullets",
    "next_check_bullets",
]


def build_emerging_quality(payload: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    leaders = payload.get("emerging_leaders", []) if isinstance(payload.get("emerging_leaders"), list) else []
    if not leaders:
        warnings.append("No complete emerging leaders were selected.")
    for item in leaders:
        ticker = str(item.get("ticker") or "unknown")
        for field in REQUIRED_CARD_FIELDS:
            value = item.get(field)
            if _missing(value):
                errors.append(f"{ticker}: missing required emerging card field {field}")
        if item.get("completion_status") != "complete":
            errors.append(f"{ticker}: incomplete candidate rendered as full Emerging Leader card")
    if len(leaders) < int(payload.get("top_n_requested") or payload.get("summary", {}).get("top_n_requested") or 5):
        warnings.append("Fewer than requested complete emerging leaders were available.")
    sectors = {str(item.get("sector") or "Unknown") for item in leaders}
    if len(sectors) == 1 and len(leaders) > 1:
        warnings.append("All emerging leaders are from one sector.")
    if leaders and all(str(item.get("relative_strength") or "") == "Benchmark unavailable" for item in leaders):
        warnings.append("All relative strength values are benchmark unavailable.")
    if leaders and all(str(item.get("catalyst_context") or "") == "Catalyst data unavailable" for item in leaders):
        warnings.append("No catalyst data is available for selected emerging leaders.")
    result = {
        **brand_metadata(),
        "generated_at": payload.get("generated_at"),
        "mode": "emerging_quality",
        "status": "failed" if errors else "warning" if warnings else "passed",
        "errors": errors,
        "warnings": warnings,
        "checked_count": len(leaders),
        "provider_calls_made": 0,
        "fmp_calls_made": 0,
    }
    return result


def render_emerging_quality_html(payload: dict[str, Any]) -> str:
    errors = payload.get("errors", []) if isinstance(payload.get("errors"), list) else []
    warnings = payload.get("warnings", []) if isinstance(payload.get("warnings"), list) else []
    return brand_text(
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{PRODUCT_BRAND} Emerging Leaders Quality</title><link rel=\"icon\" href=\"{favicon_data_uri()}\">"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:900px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}li{margin:6px 0}</style>"
        f"</head><body><main><h1>{PRODUCT_BRAND} Emerging Leaders Quality</h1><p>Status: <strong>{escape(str(payload.get('status') or 'unknown'))}</strong></p>"
        f"<h2>Errors</h2>{_list(errors or ['None.'])}<h2>Warnings</h2>{_list(warnings or ['None.'])}</main></body></html>"
    )


def run_emerging_quality_check(payload_path: str | Path = "projects/alphahunter/output/nightly/emerging_leaders/latest_emerging_leaders.json") -> dict[str, Any]:
    payload = json.loads(Path(payload_path).read_text(encoding="utf-8"))
    return build_emerging_quality(payload)


def _list(values: list[Any]) -> str:
    return "<ul>" + "".join(f"<li>{escape(str(value))}</li>" for value in values) + "</ul>"


def _missing(value: Any) -> bool:
    if isinstance(value, list):
        return not value
    return value in {None, "", "n/a", "Unknown"}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Check Emerging Leaders output quality.")
    parser.add_argument("--payload", default="projects/alphahunter/output/nightly/emerging_leaders/latest_emerging_leaders.json")
    args = parser.parse_args()
    result = run_emerging_quality_check(args.payload)
    print(json.dumps(result, indent=2, sort_keys=True))
