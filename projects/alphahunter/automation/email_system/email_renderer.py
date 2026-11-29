"""HTML renderer for Qavorel email contracts."""

from __future__ import annotations

import html

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_text

from .email_branding import logo_tag
from .email_labels import replace_machine_labels
from .email_types import QavorelEmailContract


def render_contract_html(contract: QavorelEmailContract) -> str:
    metrics = "".join(_metric(item) for item in contract.summary_metrics)
    metric_block = f"<div class='q-metrics'>{metrics}</div>" if metrics else ""
    sections = "".join(_section(section.title, section.html) for section in contract.main_sections)
    html_body = f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{html.escape(contract.subject)}</title>
    <style>
      body{{margin:0;padding:0;background:#f5f7fb;color:#111827;font-family:Arial,Helvetica,sans-serif;}}
      main{{max-width:920px;margin:0 auto;padding:24px 16px 34px;}}
      .preheader{{display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;font-size:1px;line-height:1px;}}
      .hero{{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:24px;text-align:center;margin-bottom:16px;}}
      h1{{font-size:26px;line-height:1.25;margin:10px 0 6px;color:#111827;}}
      h2{{font-size:18px;margin:0 0 10px;color:#111827;}}
      h3{{font-size:16px;margin:0 0 10px;color:#111827;}}
      .meta{{font-size:13px;color:#64748b;line-height:1.5;}}
      .panel,.q-card{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:16px;margin:0 0 14px;}}
      .q-risk{{background:#fff7ed;border:1px solid #fed7aa;border-radius:10px;color:#9a3412;padding:12px;margin:0 0 14px;}}
      .q-metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:14px 0 0;}}
      .metric{{background:#0f172a;color:#e5e7eb;border-radius:8px;padding:10px;text-align:left;}}
      .metric strong{{display:block;color:#fff;font-size:20px;}}
      table{{border-collapse:collapse;width:100%;}}
      th,td{{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top;font-size:13px;}}
      th{{width:34%;color:#374151;}}
      .footer{{font-size:12px;line-height:1.55;color:#64748b;text-align:center;padding:10px 4px 0;}}
      @media(max-width:680px){{.q-metrics{{grid-template-columns:repeat(2,1fr);}}}}
    </style>
  </head>
  <body>
    <div class="preheader">{html.escape(contract.preheader)}</div>
    <main>
      <section class="hero">
        {logo_tag(contract.brand_asset_role)}
        <h1>{html.escape(contract.hero_title)}</h1>
        <div class="meta">{html.escape(contract.hero_subtitle)}</div>
        <div class="meta">Generated {html.escape(contract.generated_at)}</div>
        {metric_block}
      </section>
      {sections}
      <div class="footer">{html.escape(contract.footer_disclaimer)}</div>
    </main>
  </body>
</html>
"""
    return brand_text(replace_machine_labels(html_body))


def _section(title: str, body: str) -> str:
    return f"<section class='panel'><h2>{html.escape(title)}</h2>{body}</section>"


def _metric(item: dict[str, object]) -> str:
    label = html.escape(str(item.get("label") or "Metric"))
    value = html.escape(str(item.get("value") if item.get("value") is not None else ""))
    return f"<div class='metric'>{label}<strong>{value}</strong></div>"
