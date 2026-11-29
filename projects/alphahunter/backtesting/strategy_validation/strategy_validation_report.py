"""Render strategy validation reports."""

from __future__ import annotations

import html
import json
from pathlib import Path

from projects.alphahunter.branding.brand import EVIDENCE_LAB_NAME
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri

OUT = Path("projects/alphahunter/output/backtesting/strategy_validation")


def write_strategy_validation_report(payload: dict) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "latest_strategy_validation.json"
    html_path = OUT / "latest_strategy_validation.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    rows = "".join(f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>" for k, v in payload.items() if k != "trades")
    html_path.write_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(EVIDENCE_LAB_NAME)} Strategy Validation</title>"
        f"<link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;color:#111827;margin:28px}.brand{display:flex;gap:10px;align-items:center}.brand img{width:48px;height:auto}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left}</style>"
        "</head><body>"
        f"<div class='brand'>{data_uri_img_tag('icon_mark', width=48)}<h1>{html.escape(EVIDENCE_LAB_NAME)} Strategy Validation</h1></div><table>{rows}</table></body></html>",
        encoding="utf-8",
    )
    return {"strategy_validation_json": str(json_path), "strategy_validation_html": str(html_path)}
