"""Local tabbed HTML report renderer for Qavorel digest details."""

from __future__ import annotations

from html import escape
from typing import Any

from projects.alphahunter.reporting.cell_renderers import (
    confidence_html,
    html_bullets,
    html_details,
    review_cell_html,
    risk_cell_html,
    sector_context_html,
    signal_reason_html,
    technical_cell_html,
)
from projects.alphahunter.reporting.copy_labels import (
    analysis_status_to_human,
    data_mode_to_human,
    format_generated_timestamp,
    humanize_flag,
    humanize_signal,
    provider_status_to_human,
    freshness_status_to_human,
)
from projects.alphahunter.reporting.copy_simplifier import (
    caveats_to_bullets,
    confidence_to_short_text,
    manual_checks_to_bullets,
    technical_reason_to_bullets,
)
from projects.alphahunter.branding.brand import (
    MARKET_BRIEF_NAME,
    PRODUCT_BRAND,
    RESEARCH_CONSOLE_NAME,
    SP500_BRIEF_NAME,
    TAGLINE_SHORT,
)
from projects.alphahunter.branding.brand_assets import data_uri_img_tag, favicon_data_uri, report_logo_role

from .digest_types import DigestDataBundle, DigestSection
from .html_renderer import DIGEST_DISCLAIMER
from .research_card_renderer import (
    render_research_card_static_html,
    research_card_from_emerging_leader,
    research_card_from_sp500_setup,
)


TABS = [
    ("overview", "Overview"),
    ("signals", "Signals"),
    ("core", "Core 50"),
    ("research", "Research Setups"),
    ("sectors", "Themes"),
    ("technical", "Technicals"),
    ("risk", "Risk"),
    ("news", "Catalysts"),
    ("events", "Events"),
    ("performance", "Performance"),
    ("provider", "Provider"),
    ("reports", "Reports"),
]


def render_interactive_report(bundle: DigestDataBundle, sections: list[DigestSection], config: dict[str, Any]) -> str:
    if config.get("_sp500_nightly_enabled"):
        return _render_sp500_nightly_interactive_report(bundle, sections, config)
    if config.get("_sp500_top5_enabled"):
        return _render_sp500_interactive_report(bundle, sections, config)
    branding = config.get("branding", {})
    brand = escape(str(branding.get("brand", PRODUCT_BRAND)))
    report_title = escape(str(branding.get("report_title", MARKET_BRIEF_NAME)))
    generated = escape(_human_timestamp(bundle.generated_at, config))
    analysis_badge = analysis_status_to_human(bundle.status.scanner_status, bundle.status.errors)
    provider_badge = f"Provider {provider_status_to_human(bundle.status.provider_status)}"
    logo = data_uri_img_tag(
        report_logo_role("standard"),
        width=420,
        style="display:block;width:100%;max-width:420px;height:auto;margin:0 auto 14px;border:0;border-radius:8px;background:#fff;",
    )
    favicon = favicon_data_uri()
    tabs = "".join(
        f'<button class="tab-button{" active" if index == 0 else ""}" type="button" data-tab="{tab_id}">{escape(label)}</button>'
        for index, (tab_id, label) in enumerate(TABS)
    )
    panels = {
        "overview": _overview_tab(bundle, sections),
        "signals": _signals_tab(bundle),
        "core": _core_watchlist_tab(bundle, sections),
        "research": _research_plans_tab(bundle, sections),
        "technical": _technical_tab(bundle, sections),
        "sectors": _sectors_tab(bundle),
        "risk": _risk_tab(bundle, sections),
        "news": _news_tab(bundle),
        "events": _events_tab(bundle, sections),
        "performance": _outcomes_tab(bundle, sections) + _technical_performance_tab(bundle, sections),
        "provider": _provider_tab(bundle, sections),
        "reports": _reports_tab(bundle),
    }
    panel_html = "".join(
        f'<section id="tab-{tab_id}" class="tab-panel{" active" if index == 0 else ""}">'
        f'<h2>{escape(label)}</h2>{panels[tab_id]}</section>'
        for index, (tab_id, label) in enumerate(TABS)
    )
    return f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{brand} - {report_title}</title>
    <link rel="icon" href="{favicon}">
    <style>
      :root {{
        --bg: #f6f8fb;
        --panel: #ffffff;
        --text: #111827;
        --muted: #64748b;
        --border: #e5e7eb;
        --blue: #2563eb;
        --green: #166534;
        --amber: #92400e;
        --red: #991b1b;
      }}
      body {{ margin:0; background:var(--bg); color:var(--text); font-family:Arial, Helvetica, sans-serif; }}
      .shell {{ max-width:1180px; margin:0 auto; padding:24px 16px 48px; }}
      .hero {{ background:#0f172a; color:#fff; border-radius:10px; padding:30px 22px 26px; text-align:center; }}
      .hero .brand {{ font-size:34px; font-weight:800; line-height:1.12; letter-spacing:0; }}
      .hero .report-title {{ font-size:22px; font-weight:700; margin-top:5px; }}
      .hero .subtitle {{ margin:8px 0 0; color:#cbd5e1; font-size:13px; }}
      .hero .timestamp {{ margin-top:12px; color:#cbd5e1; font-size:12px; }}
      .status-row {{ margin-top:16px; }}
      .status-badge {{ display:inline-block; margin:3px; border-radius:999px; padding:5px 10px; font-size:12px; font-weight:700; }}
      .status-ready {{ background:#dcfce7; color:#166534; border:1px solid #86efac; }}
      .status-warning {{ background:#fef3c7; color:#92400e; border:1px solid #fbbf24; }}
      .status-mode {{ background:#e0f2fe; color:#075985; border:1px solid #7dd3fc; }}
      .tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin:18px 0; position:sticky; top:0; background:var(--bg); padding:10px 0; z-index:2; }}
      .tab-button {{ border:1px solid var(--border); background:#fff; color:#374151; border-radius:8px; padding:9px 11px; font-weight:700; cursor:pointer; }}
      .tab-button.active {{ background:#2563eb; color:#fff; border-color:#2563eb; }}
      .tab-panel {{ display:none; background:var(--panel); border:1px solid var(--border); border-radius:10px; padding:18px; }}
      .tab-panel.active {{ display:block; }}
      .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; }}
      .metric {{ border:1px solid var(--border); border-radius:8px; padding:12px; background:#fff; }}
      .metric span {{ display:block; color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
      .metric strong {{ display:block; margin-top:4px; font-size:20px; }}
      .card {{ border:1px solid var(--border); border-radius:8px; padding:14px; margin:12px 0; background:#fff; }}
      table {{ width:100%; border-collapse:collapse; margin:8px 0 16px; }}
      th {{ text-align:left; color:var(--muted); font-size:11px; text-transform:uppercase; letter-spacing:.04em; padding:8px; border-bottom:1px solid var(--border); }}
      td {{ padding:8px; border-bottom:1px solid #edf0f4; vertical-align:top; font-size:13px; }}
      .badge {{ display:inline-block; border-radius:999px; padding:4px 8px; font-size:12px; font-weight:700; background:#dbeafe; color:#1d4ed8; }}
      .badge.BUY, .badge.STRONG_BUY {{ background:#dcfce7; color:var(--green); }}
      .badge.SELL_REVIEW, .badge.NEEDS_REVIEW {{ background:#fef3c7; color:var(--amber); }}
      .badge.SELL, .badge.AVOID, .badge.DATA_BLOCKED {{ background:#fee2e2; color:var(--red); }}
      .muted {{ color:var(--muted); }}
      .path {{ color:#2563eb; word-break:break-all; }}
      .abs-path {{ color:#9ca3af; font-size:11px; word-break:break-all; }}
      .cell-list {{ margin:4px 0 0; padding-left:18px; line-height:1.45; }}
      details summary {{ color:#2563eb; cursor:pointer; font-weight:700; }}
      @media (max-width: 720px) {{
        .shell {{ padding:14px 10px 36px; }}
        .tab-panel {{ padding:12px; }}
        table {{ display:block; overflow-x:auto; }}
      }}
    </style>
  </head>
  <body>
    <div class="shell">
      <header class="hero">
        {logo}
        <div class="brand">{brand}</div>
        <div class="report-title">{report_title}</div>
        <div class="subtitle">{escape(TAGLINE_SHORT)}</div>
        <div class="report-title" style="font-size:16px;margin-top:14px;">{escape(RESEARCH_CONSOLE_NAME)}</div>
        <div class="status-row">
          <span class="status-badge status-ready">{escape(analysis_badge)}</span>
          <span class="status-badge status-warning">{escape(provider_badge)}</span>
          <span class="status-badge status-mode">Saved Data Mode</span>
          <span class="status-badge status-mode">No Provider Calls</span>
        </div>
        <div class="timestamp">Generated {generated}</div>
      </header>
      <nav class="tabs" aria-label="Report tabs">{tabs}</nav>
      {panel_html}
      <footer class="muted" style="font-size:12px;line-height:1.45;margin-top:16px;">{escape(DIGEST_DISCLAIMER)}</footer>
    </div>
    <script>
      document.querySelectorAll('.tab-button').forEach((button) => {{
        button.addEventListener('click', () => {{
          document.querySelectorAll('.tab-button').forEach((item) => item.classList.remove('active'));
          document.querySelectorAll('.tab-panel').forEach((item) => item.classList.remove('active'));
          button.classList.add('active');
          document.getElementById('tab-' + button.dataset.tab).classList.add('active');
        }});
      }});
    </script>
  </body>
</html>
"""


def _render_sp500_interactive_report(bundle: DigestDataBundle, sections: list[DigestSection], config: dict[str, Any]) -> str:
    section = next((item for item in sections if item.section_id == "sp500_top5"), None)
    items = section.items if section else []
    pending = section.summary.get("pending_candidates", []) if section and isinstance(section.summary.get("pending_candidates"), list) else []
    generated = escape(_human_timestamp(bundle.generated_at, config))
    tabs = [
        ("overview", "Overview"),
        ("complete", "Complete Setups"),
        ("pending", "Pending Watchlist"),
        ("core", "Core 50"),
        ("quality", "Setup Quality"),
        ("plans", "Research Plans"),
        ("risk", "Risk"),
        ("provider", "Provider"),
        ("attachments", "Attachments"),
    ]
    buttons = "".join(f'<button class="tab-button{" active" if i == 0 else ""}" type="button" data-tab="{tab}">{escape(label)}</button>' for i, (tab, label) in enumerate(tabs))
    panels = {
        "overview": f"<p>{len(items)} complete setup(s) available from saved S&P 500/Core 50 outputs.</p>" + _sp500_report_metadata_card(bundle, config),
        "complete": _sp500_complete_panel(items),
        "pending": _sp500_pending_panel(pending),
        "core": _core_watchlist_tab(bundle, sections),
        "quality": _sp500_quality_panel(bundle),
        "plans": _research_plans_tab(bundle, sections),
        "risk": _risk_tab(bundle, sections),
        "provider": _provider_tab(bundle, sections),
        "attachments": _sp500_attachments_panel(bundle),
    }
    panel_html = "".join(f'<section id="tab-{tab}" class="tab-panel{" active" if i == 0 else ""}"><h2>{escape(label)}</h2>{panels[tab]}</section>' for i, (tab, label) in enumerate(tabs))
    return f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{PRODUCT_BRAND} - S&amp;P 500 Top Setups</title>
    <link rel="icon" href="{favicon_data_uri()}">
    <style>
      body {{ margin:0; background:#f6f8fb; color:#111827; font-family:Arial, Helvetica, sans-serif; }}
      .shell {{ max-width:1180px; margin:0 auto; padding:24px 16px 48px; }}
      .hero {{ background:#0f172a; color:#fff; border-radius:10px; padding:30px 22px 26px; text-align:center; }}
      .brand {{ font-size:34px; font-weight:800; }}
      .report-title {{ font-size:22px; font-weight:700; margin-top:5px; }}
      .subtitle {{ color:#cbd5e1; margin-top:8px; }}
      .tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin:18px 0; position:sticky; top:0; background:#f6f8fb; padding:10px 0; }}
      .tab-button {{ border:1px solid #e5e7eb; background:#fff; color:#374151; border-radius:8px; padding:9px 11px; font-weight:700; cursor:pointer; }}
      .tab-button.active {{ background:#2563eb; color:#fff; }}
      .tab-panel {{ display:none; background:#fff; border:1px solid #e5e7eb; border-radius:10px; padding:18px; }}
      .tab-panel.active {{ display:block; }}
      .card {{ border:1px solid #e5e7eb; border-radius:8px; padding:14px; margin:12px 0; background:#fff; }}
      table {{ width:100%; border-collapse:collapse; margin:8px 0 16px; }}
      th, td {{ padding:8px; border-bottom:1px solid #edf0f4; text-align:left; vertical-align:top; font-size:13px; }}
      th {{ color:#64748b; text-transform:uppercase; font-size:11px; letter-spacing:.04em; }}
      .muted {{ color:#64748b; }}
      .path {{ color:#2563eb; word-break:break-all; }}
      ul {{ line-height:1.45; }}
    </style>
  </head>
  <body>
    <div class="shell">
      <header class="hero">
        {data_uri_img_tag("sp500_banner", width=760, style="display:block;width:100%;max-width:760px;height:auto;margin:0 auto 14px;border:0;border-radius:8px;background:#fff;")}
        <div class="subtitle">Generated {generated}</div>
      </header>
      <nav class="tabs">{buttons}</nav>
      {panel_html}
      <footer class="muted" style="font-size:12px;line-height:1.45;margin-top:16px;">{escape(DIGEST_DISCLAIMER)}</footer>
    </div>
    <script>
      document.querySelectorAll('.tab-button').forEach((button) => {{
        button.addEventListener('click', () => {{
          document.querySelectorAll('.tab-button').forEach((item) => item.classList.remove('active'));
          document.querySelectorAll('.tab-panel').forEach((item) => item.classList.remove('active'));
          button.classList.add('active');
          document.getElementById('tab-' + button.dataset.tab).classList.add('active');
        }});
      }});
    </script>
  </body>
</html>"""


def _sp500_interactive_shell(*, title: str, subtitle: str, generated: str, buttons: str, panel_html: str) -> str:
    logo = data_uri_img_tag("sp500_banner", width=760, style="display:block;width:100%;max-width:760px;height:auto;margin:0 auto 14px;border:0;border-radius:8px;background:#fff;")
    return f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{PRODUCT_BRAND} - {escape(title)}</title>
    <link rel="icon" href="{favicon_data_uri()}">
    <style>
      body {{ margin:0; background:#f6f8fb; color:#111827; font-family:Arial, Helvetica, sans-serif; }}
      .shell {{ max-width:1180px; margin:0 auto; padding:24px 16px 48px; }}
      .hero {{ background:#0f172a; color:#fff; border-radius:10px; padding:30px 22px 26px; text-align:center; }}
      .brand {{ font-size:34px; font-weight:800; }}
      .report-title {{ font-size:22px; font-weight:700; margin-top:5px; }}
      .subtitle {{ color:#cbd5e1; margin-top:8px; }}
      .tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin:18px 0; position:sticky; top:0; background:#f6f8fb; padding:10px 0; }}
      .tab-button {{ border:1px solid #e5e7eb; background:#fff; color:#374151; border-radius:8px; padding:9px 11px; font-weight:700; cursor:pointer; }}
      .tab-button.active {{ background:#2563eb; color:#fff; }}
      .tab-panel {{ display:none; background:#fff; border:1px solid #e5e7eb; border-radius:10px; padding:18px; }}
      .tab-panel.active {{ display:block; }}
      .card {{ border:1px solid #e5e7eb; border-radius:8px; padding:14px; margin:12px 0; background:#fff; }}
      table {{ width:100%; border-collapse:collapse; margin:8px 0 16px; }}
      th, td {{ padding:8px; border-bottom:1px solid #edf0f4; text-align:left; vertical-align:top; font-size:13px; }}
      th {{ color:#64748b; text-transform:uppercase; font-size:11px; letter-spacing:.04em; }}
      .muted {{ color:#64748b; }}
      .path {{ color:#2563eb; word-break:break-all; }}
      ul {{ line-height:1.45; }}
    </style>
  </head>
  <body>
    <div class="shell">
      <header class="hero">
        {logo}
        <div class="subtitle">Generated {generated}</div>
      </header>
      <nav class="tabs">{buttons}</nav>
      {panel_html}
      <footer class="muted" style="font-size:12px;line-height:1.45;margin-top:16px;">{escape(DIGEST_DISCLAIMER)}</footer>
    </div>
    <script>
      document.querySelectorAll('.tab-button').forEach((button) => {{
        button.addEventListener('click', () => {{
          document.querySelectorAll('.tab-button').forEach((item) => item.classList.remove('active'));
          document.querySelectorAll('.tab-panel').forEach((item) => item.classList.remove('active'));
          button.classList.add('active');
          document.getElementById('tab-' + button.dataset.tab).classList.add('active');
        }});
      }});
    </script>
  </body>
</html>"""


def _render_sp500_nightly_interactive_report(bundle: DigestDataBundle, sections: list[DigestSection], config: dict[str, Any]) -> str:
    movers = next((item for item in sections if item.section_id == "sp500_movers"), None)
    picks = next((item for item in sections if item.section_id == "sp500_top5"), None)
    emerging = next((item for item in sections if item.section_id == "emerging_leaders"), None)
    pending = picks.summary.get("pending_candidates", []) if picks and isinstance(picks.summary.get("pending_candidates"), list) else []
    generated = escape(_human_timestamp(bundle.generated_at, config))
    tabs = [
        ("overview", "Overview"),
        ("movers", "Top Movers"),
        ("picks", "Top Picks"),
        ("emerging", "Emerging Leaders"),
        ("plans", "Research Plans"),
        ("pending", "Pending Watchlist"),
        ("core", "Core 50"),
        ("risk", "Risk"),
        ("provider", "Provider"),
        ("reports", "Reports"),
    ]
    buttons = "".join(f'<button class="tab-button{" active" if i == 0 else ""}" type="button" data-tab="{tab}">{escape(label)}</button>' for i, (tab, label) in enumerate(tabs))
    panels = {
        "overview": (
            f"<p>{len(movers.items) if movers else 0} mover(s), {len(picks.items) if picks else 0} complete pick(s), and {len(emerging.items) if emerging else 0} emerging leader candidate(s) are available from saved S&amp;P 500 outputs.</p>"
            "<p>Movers are recent price/volume action. Picks require complete research-plan levels and setup quality. Emerging Leaders identify quiet pre-breakout construction.</p>"
            + _sp500_report_metadata_card(bundle, config)
        ),
        "movers": _sp500_movers_panel(movers.items if movers else []),
        "picks": _sp500_complete_panel(picks.items if picks else []),
        "emerging": _sp500_emerging_panel(emerging.items if emerging else [], emerging.summary if emerging else {}),
        "plans": _research_plans_tab(bundle, sections),
        "pending": _sp500_pending_panel(pending),
        "core": _core_watchlist_tab(bundle, sections),
        "risk": _risk_tab(bundle, sections),
        "provider": _provider_tab(bundle, sections),
        "reports": _reports_tab(bundle),
    }
    panel_html = "".join(f'<section id="tab-{tab}" class="tab-panel{" active" if i == 0 else ""}"><h2>{escape(label)}</h2>{panels[tab]}</section>' for i, (tab, label) in enumerate(tabs))
    return _sp500_interactive_shell(
        title=SP500_BRIEF_NAME,
        subtitle=RESEARCH_CONSOLE_NAME,
        generated=generated,
        buttons=buttons,
        panel_html=panel_html,
    )


def _sp500_report_metadata_card(bundle: DigestDataBundle, config: dict[str, Any]) -> str:
    metadata = [
        ("Console", RESEARCH_CONSOLE_NAME),
        ("Analysis status", analysis_status_to_human(bundle.status.scanner_status, bundle.status.errors)),
        ("Provider status", provider_status_to_human(bundle.status.provider_status)),
        ("Data mode", "Saved data mode"),
        ("Provider calls", 0),
        ("FMP calls", 0),
        ("Run profile", "sp500-nightly" if config.get("_sp500_nightly_enabled") else "sp500-top-setups"),
        ("Generated", _human_timestamp(bundle.generated_at, config)),
    ]
    return _card("Report Metadata", _key_value_table(metadata))


def _sp500_complete_panel(items: list[dict[str, Any]]) -> str:
    if not items:
        return "<p>No complete research setups passed the saved-output completeness gate today.</p>"
    rows = "".join(
        f"<tr><td>{escape(str(item.get('rank') or ''))}</td><td><strong>{escape(str(item.get('ticker') or ''))}</strong></td><td>{escape(str(item.get('sector') or 'Unknown'))}</td><td>{escape(humanize_signal(item.get('signal')))}</td><td>{escape(str(item.get('setup_type') or ''))}</td><td>{escape(str(item.get('plan_status') or ''))}</td><td>{escape(str(item.get('time_horizon') or ''))}</td><td>{escape(str(item.get('entry_zone') or ''))}</td><td>{escape(_money(item.get('target_1')))}</td><td>{escape(_money(item.get('target_2')))}</td><td>{escape(str(item.get('reward_risk') or ''))}</td><td>{escape(str(item.get('setup_quality_score') or ''))}</td></tr>"
        for item in items
    )
    return f"<table><thead><tr><th>#</th><th>Ticker</th><th>Sector</th><th>Signal</th><th>Setup</th><th>Status</th><th>Time Horizon</th><th>Entry</th><th>Target 1</th><th>Target 2</th><th>R/R</th><th>Quality</th></tr></thead><tbody>{rows}</tbody></table>" + "".join(_sp500_interactive_card(item) for item in items)


def _sp500_movers_panel(items: list[dict[str, Any]]) -> str:
    if not items:
        return "<p>No S&P 500 movers were available from saved local data.</p>"
    rows = "".join(
        f"<tr><td>{escape(str(item.get('rank') or ''))}</td><td><strong>{escape(str(item.get('ticker') or ''))}</strong></td><td>{escape(str(item.get('sector') or 'Unknown'))}</td><td>{escape(str(item.get('mover_type') or 'Unusual Volume Watch'))}</td><td>{escape(_pct(item.get('percent_change_1d')))}</td><td>{escape(_multiple(item.get('relative_volume')))}</td><td>{escape(_atr(item.get('atr_move')))}</td><td>{escape(str(item.get('volume_confirmation') or 'Unknown'))}</td><td>{escape(_money(item.get('follow_through_watch_level')))}</td><td>{escape(_money(item.get('fade_watch_level')))}</td></tr>"
        for item in items
    )
    cards = "".join(
        f"<article class=\"card\"><h3>Mover {int(item.get('rank') or 0):02d} - {escape(str(item.get('mover_type') or 'Unusual Volume Watch'))}</h3><p><strong>{escape(str(item.get('ticker') or ''))}</strong> - {escape(str(item.get('company_name') or ''))}</p><p>{escape(str(item.get('move_reason') or 'Price and volume action ranked strongly in saved local data.'))}</p><ul><li>Mover Window: {escape(str(item.get('mover_time_window') or '1-3 trading days'))}</li><li>Follow-through watch: {escape(_money(item.get('follow_through_watch_level')))}</li><li>Fade watch: {escape(_money(item.get('fade_watch_level')))}</li></ul></article>"
        for item in items
    )
    return f"<table><thead><tr><th>#</th><th>Ticker</th><th>Sector</th><th>Type</th><th>Move</th><th>Rel Vol</th><th>ATR Move</th><th>Volume</th><th>Follow-Through</th><th>Fade Watch</th></tr></thead><tbody>{rows}</tbody></table>{cards}"


def _sp500_emerging_panel(items: list[dict[str, Any]], summary: dict[str, Any]) -> str:
    if not items:
        diagnostics = summary.get("diagnostics", []) if isinstance(summary.get("diagnostics"), list) else []
        rows = "".join(
            f"<tr><td>{escape(str(item.get('ticker') or ''))}</td><td>{escape(str(item.get('rejected_reason') or ''))}</td><td>{escape(str(item.get('recommended_fix') or ''))}</td></tr>"
            for item in diagnostics[:10]
        )
        return "<p>No complete emerging leader candidates passed the local completeness gate.</p><table><thead><tr><th>Ticker</th><th>Reason</th><th>Recommended Fix</th></tr></thead><tbody>" + (rows or '<tr><td colspan="3">No diagnostics.</td></tr>') + "</tbody></table>"
    rows = "".join(
        f"<tr><td>{escape(str(item.get('rank') or ''))}</td><td><strong>{escape(str(item.get('ticker') or ''))}</strong></td><td>{escape(str(item.get('theme') or 'Unknown / Other'))}</td><td>{escape(str(item.get('pre_breakout_stage') or 'Watch only'))}</td><td>{escape(str(item.get('setup_type') or 'Pre-Breakout Base'))}</td><td>{escape(_money(item.get('current_price')))}</td><td>{escape(_money(item.get('breakout_level')))}</td><td>{escape(_pct(item.get('distance_to_breakout_pct')))}</td><td>{escape(str(item.get('entry_zone') or ''))}</td><td>{escape(_money(item.get('target_1')))}</td><td>{escape(_money(item.get('target_2')))}</td><td>{escape(_money(item.get('invalidation_level')))}</td><td>{escape(str(item.get('reward_risk') or ''))}</td><td>{escape(str(item.get('time_horizon') or ''))}</td></tr>"
        for item in items
    )
    cards = "".join(render_research_card_static_html(research_card_from_emerging_leader(item)) for item in items)
    return f"<table><thead><tr><th>#</th><th>Ticker</th><th>Theme</th><th>Stage</th><th>Setup</th><th>Current</th><th>Breakout Level</th><th>Distance</th><th>Entry</th><th>Target 1</th><th>Target 2</th><th>Invalidation</th><th>R/R</th><th>Horizon</th></tr></thead><tbody>{rows}</tbody></table>{cards}"


def _sp500_interactive_card(item: dict[str, Any]) -> str:
    return render_research_card_static_html(research_card_from_sp500_setup(item))


def _sp500_pending_panel(pending: list[dict[str, Any]]) -> str:
    if not pending:
        return "<p>No pending watchlist candidates.</p>"
    rows = "".join(
        f"<tr><td>{escape(str(item.get('ticker') or ''))}</td><td>{escape(str(item.get('sector') or 'Unknown'))}</td><td>{escape(str(item.get('core_watchlist_score') or 'n/a'))}</td><td>{escape(', '.join(str(reason) for reason in (item.get('completion_reasons_display') or item.get('completion_reasons') or [])[:4]))}</td></tr>"
        for item in pending[:10]
    )
    return f"<table><thead><tr><th>Ticker</th><th>Sector</th><th>Core Score</th><th>Missing</th></tr></thead><tbody>{rows}</tbody></table>"


def _sp500_quality_panel(bundle: DigestDataBundle) -> str:
    payload = bundle.raw.get("sp500_top5_json") if isinstance(bundle.raw.get("sp500_top5_json"), dict) else {}
    warnings = payload.get("warnings", [])
    errors = payload.get("errors", [])
    return "<h3>Warnings</h3>" + html_bullets(warnings or ["None."]) + "<h3>Errors</h3>" + html_bullets(errors or ["None."])


def _sp500_attachments_panel(bundle: DigestDataBundle) -> str:
    rows = "".join(f"<li>{escape(label)}: <span class=\"path\">{escape(path)}</span></li>" for label, path in bundle.report_paths.items() if "S&P 500" in label or "Research Plans" in label or "Core 50" in label)
    return "<ul>" + (rows or "<li>Attachment manifest is generated during email packaging.</li>") + "</ul>"


def _overview_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    summary = _section_summary(sections, "executive_summary")
    signals = _signal_counts(bundle)
    metrics = [
        ("Analysis Status", analysis_status_to_human(summary.get("scanner_status") or bundle.status.scanner_status, bundle.status.errors)),
        ("Candidates Scored", summary.get("candidates_scored") or bundle.status.candidates_scored),
        ("Alerts", summary.get("total_alert_count") or bundle.status.alert_count),
        ("Provider Status", summary.get("provider_display_status") or provider_status_to_human(bundle.status.provider_status)),
        ("Critical Data", summary.get("critical_data_status") or _freshness_summary(bundle).get("critical_data_status", "unknown")),
        ("Backtest", summary.get("backtest_status") or bundle.status.backtest_status),
    ]
    signal_metrics = [(humanize_signal(key), signals.get(key, 0)) for key in ["STRONG_BUY", "BUY", "WATCH", "SELL_REVIEW", "DATA_BLOCKED"]]
    metadata = [
        ("Report type", "Interactive Market Intelligence Report"),
        ("Data mode", data_mode_to_human(summary.get("fmp_usage_mode"))),
        ("Provider status", summary.get("provider_display_status") or provider_status_to_human(bundle.status.provider_status)),
        ("Provider calls made", 0),
        ("FMP calls made", 0),
        ("Generated", _human_timestamp(bundle.generated_at, {"timezone": "America/New_York"})),
        ("Raw timestamp", bundle.generated_at),
    ]
    return (
        '<div class="grid">'
        + "".join(_metric(label, value) for label, value in metrics + signal_metrics)
        + "</div>"
        + _card(
            "Executive Summary",
            "<ul>"
            f"<li>{escape(_display(summary.get('candidates_scored')))} candidates were scored across {escape(_display(summary.get('universe_scanned')))} universe symbols.</li>"
            f"<li>Signal-blocking stale data: {escape(_display(summary.get('signal_blocking_stale_candidate_count', 0)))} candidate(s).</li>"
            f"<li>Optional news/catalyst unknown: {escape(_display(summary.get('optional_unknown_candidate_count', 0)))} candidate(s).</li>"
            "</ul>",
        )
        + _card("Report Metadata", _key_value_table(metadata))
    )


def _signals_tab(bundle: DigestDataBundle) -> str:
    rows = _signals(bundle)
    counts = _signal_counts(bundle)
    count_html = '<div class="grid">' + "".join(_metric(key, counts.get(key, 0)) for key in ["STRONG_BUY", "BUY", "WATCH", "HOLD", "SELL_REVIEW", "SELL", "AVOID", "NEEDS_REVIEW", "DATA_BLOCKED"]) + "</div>"
    table_rows = []
    for item in rows:
        confidence = item.get("confidence_explanation") if isinstance(item.get("confidence_explanation"), dict) else {}
        table_rows.append(
            "<tr>"
            f'<td>{_signal_badge(item.get("signal"))}</td>'
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong><div class="muted">{escape(str(item.get("company_name") or ""))}</div></td>'
            f'<td>{escape(_display(item.get("brain_v2_score")))}</td>'
            f'<td>{confidence_html(confidence, item.get("confidence"))}</td>'
            f'<td>{escape(_display(item.get("positive_evidence_score")))}</td>'
            f'<td>{escape(_display(item.get("data_reliability_score")))}</td>'
            f'<td>{signal_reason_html(item)}</td>'
            f'<td>{html_bullets(manual_checks_to_bullets(item.get("manual_checks_required"), max_items=3), muted=True)}</td>'
            "</tr>"
        )
    return count_html + _table(["Signal", "Ticker", "Score", "Confidence", "Evidence", "Reliability", "Reason", "Manual Checks"], table_rows)


def _sectors_tab(bundle: DigestDataBundle) -> str:
    payload = bundle.raw.get("sector_watchlist_json") if isinstance(bundle.raw.get("sector_watchlist_json"), dict) else {}
    sectors = [sector for sector in payload.get("sectors", []) if isinstance(sector, dict) and sector.get("candidate_count")]
    if not sectors:
        return _empty("No sector watchlist groups were available.")
    blocks = []
    for sector in sectors:
        rows = []
        for item in sector.get("items", []):
            rows.append(
                "<tr>"
                f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong><div class="muted">{escape(str(item.get("company_name") or ""))}</div></td>'
                f'<td>{_signal_badge(item.get("directional_signal"))}</td>'
                f'<td>{escape(_display(item.get("score")))}</td>'
                f'<td>{escape(_display(item.get("catalyst_count")))}</td>'
                f'<td>{html_bullets([humanize_flag(value) + "." for value in (item.get("risk_flags") or [])[:3]], muted=True)}</td>'
                f'<td>{html_bullets([humanize_flag(value) + "." for value in (item.get("stale_flags") or [])[:3]], muted=True)}</td>'
                f'<td>{sector_context_html(item, include_news=False)}</td>'
                "</tr>"
            )
        summary = (
            f'{escape(_display(sector.get("candidate_count")))} candidates · '
            f'{escape(_display(sector.get("buy_count", 0)))} {escape(humanize_signal("BUY"))} · '
            f'{escape(_display(sector.get("watch_count", 0)))} {escape(humanize_signal("WATCH"))} · '
            f'{escape(_display(sector.get("needs_review_count", 0)))} {escape(humanize_signal("NEEDS_REVIEW"))} · '
            f'{escape(_display(sector.get("sell_review_count", 0)))} {escape(humanize_signal("SELL_REVIEW"))} · '
            f'{escape(_display(sector.get("catalyst_count", 0)))} catalysts'
        )
        blocks.append(_card(str(sector.get("sector_group") or "Other / Unknown"), f'<p class="muted">{summary}</p>' + _table(["Ticker", "Signal", "Score", "Catalysts", "Risks", "Stale Flags", "Reason"], rows)))
    return "".join(blocks)


def _research_plans_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    section = next((item for item in sections if item.section_id == "research_plans"), None)
    payload = bundle.raw.get("research_plans_json") if isinstance(bundle.raw.get("research_plans_json"), dict) else {}
    cards = payload.get("cards", []) if isinstance(payload, dict) else []
    cards = [card for card in cards if isinstance(card, dict)]
    summary = section.summary if section else payload.get("summary", {})
    if not cards:
        return _empty("Research plans are unavailable. Run research-plans-only from local outputs.")
    generated = [card for card in cards if card.get("plan_status") == "generated"]
    generated.sort(key=lambda card: (_plan_status_rank(card.get("plan_status_detail")), str(card.get("ticker") or "")))
    metrics = [
        ("Plans Generated", summary.get("plans_generated", len(generated))),
        ("Plans Unavailable", summary.get("plans_unavailable", 0)),
        ("Risk-Only Cards", summary.get("risk_only_cards", 0)),
        ("Avg R/R Target 2", _rr(summary.get("average_reward_risk_target_2"))),
        ("Provider Calls", summary.get("provider_calls_made", 0)),
    ]
    quick_rows = []
    for index, card in enumerate(generated, start=1):
        quick_rows.append(
            "<tr>"
            f"<td>{index}</td>"
            f'<td><strong>{escape(str(card.get("ticker") or ""))}</strong></td>'
            f'<td>{_signal_badge(card.get("signal"))}</td>'
            f'<td>{escape(str(card.get("setup_type") or "n/a"))}</td>'
            f'<td>{escape(str(card.get("plan_actionability_label") or card.get("plan_status_detail") or "Plan Unavailable"))}</td>'
            f'<td>{escape(_money(card.get("current_price")))}</td>'
            f'<td>{escape(_price_zone(card))}</td>'
            f'<td>{escape(_money(card.get("target_2")))}</td>'
            f'<td>{escape(_money(card.get("invalidation_level")))}</td>'
            f'<td>{escape(str(card.get("current_price_rr_label") or "Unknown"))}</td>'
            f'<td>{escape(str(card.get("entry_zone_rr_label") or "Unknown"))}</td>'
            f'<td>{html_bullets((card.get("caution_bullets") or card.get("main_risk_bullets") or [])[:2], muted=True)}</td>'
            "</tr>"
        )
    blocks = [
        '<div class="grid">' + "".join(_metric(label, value) for label, value in metrics) + "</div>",
        _card("Quick Reference", _table(["#", "Ticker", "Signal", "Setup", "Actionability", "Current Price", "Entry Zone", "Target 2", "Invalidation", "Current R/R", "Entry R/R", "Caution"], quick_rows) if quick_rows else _empty("No generated plans.")),
    ]
    for title, predicate in [
        ("Active / Entry Zone Active", lambda card: card.get("plan_actionability_label") in {"Active Setup", "Entry Zone Active"} and card.get("plan_status") == "generated"),
        ("Wait for Breakout", lambda card: card.get("plan_actionability_label") == "Wait for Breakout" and card.get("plan_status") == "generated"),
        ("Wait for Pullback", lambda card: card.get("plan_actionability_label") == "Wait for Pullback" and card.get("plan_status") == "generated"),
        ("Wait for Deep Pullback", lambda card: card.get("plan_actionability_label") == "Wait for Deep Pullback" and card.get("plan_status") == "generated"),
        ("Monitor Only", lambda card: card.get("plan_actionability_label") == "Monitor Only" and card.get("plan_status") == "generated"),
        ("Risk Review Only", lambda card: card.get("plan_actionability_label") == "Risk Review Only" and card.get("plan_status") == "generated"),
        ("Risk-Only Cards", lambda card: card.get("plan_status") == "risk_only"),
        ("Invalid / Unavailable Plans", lambda card: card.get("plan_status") in {"invalid", "unavailable", "stale", "data_blocked"}),
    ]:
        html = "".join(_research_plan_card(card) for card in cards if predicate(card))
        blocks.append(_card(title, html or _empty("None.")))
    methodology = html_bullets(
        [
            "Entry zones use cached OHLCV, ATR, support, and resistance.",
            "Targets use R multiples and technical resistance when available.",
            "Invalidation levels use support plus an ATR buffer.",
            "Reward/risk uses planned entry, not current price.",
            "Deep pullback plans may show targets below current price.",
            "Plans require fresh price validation before use.",
            "No provider calls are made.",
            "Options-chain plans are not available without local options data.",
        ]
    )
    blocks.append(_card("Methodology", methodology))
    setup_quality_methodology = html_bullets(
        [
            "Setup quality separates trend support, entry support, confirmation, risk, and reward/risk.",
            "ATR checks compare invalidation and target distances with recent volatility.",
            "Volume confirmation is evaluated separately from trend and momentum.",
            "Relative strength uses saved benchmark or peer data when available.",
            "Reward/risk is shown from the entry zone and current price so waiting plans are clear.",
        ]
    )
    blocks.append(_card("Setup Quality Methodology", setup_quality_methodology))
    validation = payload.get("validation", {}) if isinstance(payload.get("validation"), dict) else {}
    setup_quality = payload.get("research_setup_quality", {}) if isinstance(payload.get("research_setup_quality"), dict) else {}
    blocks.append(
        _card(
            "Quality Diagnostics",
            html_bullets(
                [
                    f"Validation status: {validation.get('validation_status', 'unknown')}.",
                    f"Research setup quality: {humanize_flag(setup_quality.get('status', 'unknown'))}.",
                    f"Invalid plans: {validation.get('invalid_count', 0)}.",
                    f"Valid with warnings: {validation.get('valid_with_warnings_count', 0)}.",
                    f"Invalid plans are excluded from the email cards.",
                ]
            ),
        )
    )
    if summary.get("report_path"):
        blocks.append(_card("Research Plan Report", f'<span class="path">{escape(_relative_path(str(summary.get("report_path"))))}</span>'))
    return "".join(blocks)


def _research_plan_card(card: dict[str, Any]) -> str:
    is_review = str(card.get("signal") or "").upper() == "SELL_REVIEW" or card.get("plan_status_detail") == "Risk Review Only"
    plan_rows = _review_plan_rows(card) if is_review else _positive_plan_rows(card)
    note = f'<p class="muted"><strong>Plan note:</strong> {escape(str(card.get("plan_geometry_note")))}</p>' if card.get("plan_geometry_note") else ""
    return (
        '<div class="card">'
        f'<h3>{escape(str(card.get("ticker") or ""))} - {escape(str(card.get("setup_type") or "Research Setup"))}</h3>'
        f'<p class="muted">Signal: {escape(humanize_signal(card.get("signal")))} · Actionability: {escape(str(card.get("plan_actionability_label") or card.get("plan_status_detail") or "Plan Unavailable"))} · Current Price: {escape(_money(card.get("current_price")))}</p>'
        f'{_setup_plan_table(plan_rows)}'
        f'{note}'
        '<div class="grid">'
        f'{_metric("Setup Type", card.get("setup_type"))}'
        f'{_metric("Actionability", card.get("plan_actionability_label") or card.get("plan_status_detail"))}'
        f'{_metric("ATR Check", card.get("atr_check_label"))}'
        f'{_metric("Volume", card.get("volume_confirmation_label"))}'
        f'{_metric("Relative Strength", card.get("relative_strength_label"))}'
        f'{_metric("Time Horizon", card.get("time_horizon"))}'
        "</div>"
        + _card("Setup Snapshot", html_bullets(_setup_snapshot_bullets(card)))
        + _card("Trend Support", html_bullets(card.get("trend_support_bullets") or []))
        + _card("Entry Support", html_bullets(card.get("entry_support_bullets") or []))
        + _card("Confirmation", html_bullets(card.get("confirmation_bullets") or []))
        + _card("Risk", html_bullets(card.get("risk_bullets") or [], limit=6))
        + _card("Reward/Risk", html_bullets(card.get("reward_risk_bullets") or [], limit=6))
        + _card("The Thesis", html_bullets(card.get("thesis_bullets") or []))
        + _card("Technical Readout", html_bullets(card.get("technical_readout_bullets") or []))
        + _card("Caution", html_bullets(card.get("caution_bullets") or card.get("main_risk_bullets") or [], limit=5))
        + _card("Research Invalidation", html_bullets(card.get("research_invalidation_bullets") or [], limit=5))
        + _card("Next Checks", html_bullets(card.get("next_check_bullets") or []))
        + _card(
            "Source / Freshness",
            html_bullets(
                [
                    f"Price date: {card.get('price_date') or 'n/a'}.",
                    f"Price freshness: {card.get('price_freshness') or 'unknown'}.",
                    f"Price history days: {card.get('price_history_days') or 0}.",
                    f"Provider calls made: {card.get('provider_calls_made', 0)}.",
                ]
            ),
        )
        + "</div>"
    )


def _positive_plan_rows(card: dict[str, Any]) -> list[tuple[str, str]]:
    rows = [
        ("Current Price", _money(card.get("current_price"))),
        ("Plan Status", str(card.get("plan_actionability_label") or card.get("plan_status_detail") or "Plan Unavailable")),
        ("Ideal Entry Zone", _price_zone(card)),
    ]
    if card.get("trigger_price") is not None:
        rows.append(("Trigger Price", _money(card.get("trigger_price"))))
    rows.extend(
        [
            ("Target 1", _money(card.get("target_1"))),
            ("Target 2", _money(card.get("target_2"))),
            ("Stretch Target", _money(card.get("stretch_target"))),
            ("Invalidation Level", _money(card.get("invalidation_level"))),
            ("Entry Zone R/R", str(card.get("entry_zone_rr_label") or "Unknown")),
            ("Current Price R/R", str(card.get("current_price_rr_label") or "Unknown")),
        ]
    )
    return rows


def _review_plan_rows(card: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        ("Current Price", _money(card.get("current_price"))),
        ("Plan Status", str(card.get("plan_actionability_label") or card.get("plan_status_detail") or "Risk Review Only")),
        ("Recovery Trigger", _money(card.get("recovery_trigger"))),
        ("Deterioration Trigger", _money(card.get("deterioration_trigger"))),
        ("Downside Watch Level", _money(card.get("downside_watch_level"))),
        ("Review Horizon", str(card.get("time_horizon") or "Needs manual timing review")),
    ]


def _setup_plan_table(rows: list[tuple[str, str]]) -> str:
    body = "".join(f"<tr><td>{escape(label)}</td><td><strong>{escape(value)}</strong></td></tr>" for label, value in rows)
    return f"<table><tbody>{body}</tbody></table>"


def _setup_snapshot_bullets(card: dict[str, Any]) -> list[str]:
    return [
        f"Setup family: {card.get('setup_family') or 'n/a'}.",
        f"Setup stage: {card.get('setup_stage') or 'n/a'}.",
        f"Actionability: {card.get('plan_actionability_label') or card.get('plan_status_detail') or 'n/a'}.",
        f"ATR check: {card.get('atr_check_label') or 'Unknown'}.",
        f"Volume confirmation: {card.get('volume_confirmation_label') or 'Unknown'}.",
        f"Relative strength: {card.get('relative_strength_label') or 'Unknown'}.",
    ]


def _plan_status_rank(value: Any) -> int:
    return {
        "Entry Zone Active": 0,
        "Wait for Breakout": 1,
        "Wait for Pullback": 2,
        "Wait for Retest": 3,
        "Wait for Deep Pullback": 4,
        "Monitor Only": 5,
        "Risk Review Only": 6,
        "Plan Unavailable": 7,
        "Invalid Plan Geometry": 8,
    }.get(str(value or ""), 9)


def _core_watchlist_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    section = next((item for item in sections if item.section_id == "core_watchlist"), None)
    payload = bundle.raw.get("core_watchlist_json") if isinstance(bundle.raw.get("core_watchlist_json"), dict) else {}
    summary = section.summary if section else (payload.get("summary", {}) if isinstance(payload, dict) else {})
    selected = payload.get("selected", []) if isinstance(payload, dict) else []
    selected = [row for row in selected if isinstance(row, dict)]
    if not selected:
        return _empty("Core 50 watchlist is unavailable. Run core-watchlist-only from local cache data.")
    metrics = [
        ("Selected", summary.get("selected_count", len(selected))),
        ("Sectors", summary.get("sector_coverage_count")),
        ("Provider Calls", summary.get("provider_calls_made", 0)),
        ("FMP Calls", summary.get("fmp_calls_made", 0)),
    ]
    sector_rows = [
        f"<tr><td><strong>{escape(str(sector))}</strong></td><td>{escape(str(count))}</td></tr>"
        for sector, count in sorted((summary.get("sector_counts") or {}).items())
    ]
    full_rows = []
    for item in selected:
        full_rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong><div class="muted">{escape(str(item.get("company_name") or ""))}</div></td>'
            f'<td>{escape(str(item.get("sector") or "Unknown"))}</td>'
            f'<td>{escape(_display(item.get("core_watchlist_score")))}</td>'
            f'<td>{escape(_display(item.get("liquidity_score")))}</td>'
            f'<td>{escape(_display(item.get("track_record_score")))}</td>'
            f'<td>{escape(_display(item.get("quality_score")))}</td>'
            f'<td>{escape(_display(item.get("technical_volume_score")))}</td>'
            f'<td>{escape(str(item.get("turnover_status") or "").replace("_", " ").title())}</td>'
            "</tr>"
        )
    def leaders(title: str, key: str) -> str:
        rows = sorted(selected, key=lambda item: item.get(key) or 0, reverse=True)[:10]
        return _card(title, html_bullets([f"{row.get('ticker')} - {_display(row.get(key))}" for row in rows]))
    additions = summary.get("additions", []) if isinstance(summary.get("additions"), list) else []
    removals = summary.get("review_for_removal", []) if isinstance(summary.get("review_for_removal"), list) else []
    report_path = summary.get("report_path") or bundle.report_paths.get("Core 50 Watchlist")
    report = _card("Full Report Links", f'<span class="path">{escape(_relative_path(str(report_path)))}</span>') if report_path else ""
    return (
        '<div class="grid">' + "".join(_metric(label, value) for label, value in metrics) + "</div>"
        + _card("Sector Allocation", _table(["Sector", "Count"], sector_rows) if sector_rows else _empty("No sector allocation available."))
        + _card("Full Core 50 Table", _table(["Ticker", "Sector", "Core", "Liquidity", "Track", "Quality", "Volume", "Turnover"], full_rows))
        + leaders("Liquidity Leaders", "liquidity_score")
        + leaders("Track Record Leaders", "track_record_score")
        + leaders("Heavy Volume Action", "technical_volume_score")
        + _card("Additions / Removals", html_bullets([f"Additions: {len(additions)}.", f"Review for removal: {len(removals)}."]))
        + _card("Methodology", html_bullets(["Constituents come from the local S&P 500 cache or static seed.", "Scores use local liquidity, history, fundamentals, technical volume, and data reliability.", "Sector balancing keeps the watchlist diversified.", "No provider calls are made by default."]))
        + report
    )


def _technical_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    summary = _section_summary(sections, "technical_confirmation")
    signals_payload = bundle.raw.get("technical_signals_json") if isinstance(bundle.raw.get("technical_signals_json"), dict) else {}
    alignment_payload = bundle.raw.get("technical_alignment_json") if isinstance(bundle.raw.get("technical_alignment_json"), dict) else {}
    alignment_by_ticker = {
        str(item.get("ticker", "")).upper(): item
        for item in alignment_payload.get("alignments", [])
        if isinstance(item, dict) and item.get("ticker")
    } if isinstance(alignment_payload, dict) else {}
    rows = signals_payload.get("composites", []) if isinstance(signals_payload, dict) else []
    rows = [item for item in rows if isinstance(item, dict)]
    if not summary:
        return _empty("Technical indicators unavailable: install ta==0.11.0 or run technical-only mode.")
    overview = _card(
        "Technical Summary",
        "<ul>"
        f"<li>Mode: {escape(_display(summary.get('mode')))}</li>"
        f"<li>ta available: {escape(_display(summary.get('ta_available')))}</li>"
        f"<li>Strong clean confirmations: {escape(_display(summary.get('strong_clean_confirmation_count')))}</li>"
        f"<li>Positive with risk: {escape(_display(summary.get('positive_with_risk_count')))}</li>"
        f"<li>Mixed setups: {escape(_display(summary.get('mixed_technical_setup_count')))}</li>"
        f"<li>Overextended risk: {escape(_display(summary.get('overextended_risk_count')))}</li>"
        f"<li>Technical/directional conflicts: {escape(_display(summary.get('technical_directional_conflict_count')))}</li>"
        f"<li>Insufficient data: {escape(_display(summary.get('insufficient_history_count')))}</li>"
        f"<li>Provider calls made: {escape(_display(summary.get('provider_calls_made', 0)))}</li>"
        "</ul>",
    )
    if not rows:
        return overview + _empty("No technical composite rows were available.")
    table_rows = []
    for item in rows[:50]:
        alignment = alignment_by_ticker.get(str(item.get("ticker", "")).upper(), {})
        table_rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong><div class="muted">{escape(str(item.get("company_name") or ""))}</div></td>'
            f'<td>{_signal_badge(alignment.get("directional_signal"))}</td>'
            f'<td>{escape(str(item.get("technical_confirmation_label") or ""))}</td>'
            f'<td>{escape(str(item.get("technical_confirmation_subtype") or ""))}</td>'
            f'<td>{escape(_display(item.get("technical_composite_score")))}</td>'
            f'<td>{escape(_display(item.get("trend_score")))}</td>'
            f'<td>{escape(_display(item.get("momentum_score")))}</td>'
            f'<td>{escape(_display(item.get("volume_confirmation_score")))}</td>'
            f'<td>{escape(_display(item.get("volatility_risk_score")))}</td>'
            f'<td>{html_bullets(caveats_to_bullets(item.get("technical_conflict_summary") or alignment.get("alignment_category"), max_items=2), muted=True)}</td>'
            f'<td>{technical_cell_html(item)}</td>'
            "</tr>"
        )
    report_path = summary.get("report_path") or bundle.report_paths.get("Technical Indicators")
    alignment_path = summary.get("alignment_report_path") or bundle.report_paths.get("Technical / Directional Alignment")
    report = _card("Full Technical Report", f'<span class="path">{escape(_relative_path(str(report_path)))}</span>') if report_path else ""
    alignment_report = _card("Technical vs Directional Alignment", f'<span class="path">{escape(_relative_path(str(alignment_path)))}</span>') if alignment_path else ""
    grouped = (
        _card("Clean Confirmations", _technical_subset_table(rows, alignment_by_ticker, lambda item: item.get("technical_confirmation_subtype") == "Clean") or _empty("No clean confirmations."))
        + _card("Confirmations With Risk", _technical_subset_table(rows, alignment_by_ticker, lambda item: item.get("technical_confirmation_subtype") == "With Risk") or _empty("No confirmations with risk."))
        + _card("Overextended Risk", _technical_subset_table(rows, alignment_by_ticker, lambda item: item.get("technical_confirmation_label") == "Overextended Risk") or _empty("No overextended-risk rows."))
        + _card("Mixed / Weak / Deterioration", _technical_subset_table(rows, alignment_by_ticker, lambda item: item.get("technical_confirmation_label") in {"Mixed Technical Setup", "Weak Technical Setup", "Deterioration Risk"}) or _empty("No mixed, weak, or deterioration rows."))
    )
    return overview + grouped + _table(["Ticker", "Directional", "Label", "Subtype", "Composite", "Trend", "Momentum", "Volume", "Volatility Risk", "Conflict", "Risk Detail"], table_rows) + report + alignment_report


def _technical_performance_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    summary = _section_summary(sections, "technical_performance")
    payload = bundle.raw.get("technical_performance_json") if isinstance(bundle.raw.get("technical_performance_json"), dict) else {}
    if not summary:
        return _empty("Technical performance tracking has not run yet.")
    overview = _card(
        "Event Store Summary",
        "<ul>"
        f"<li>Data mode: {escape(data_mode_to_human(summary.get('mode')))}</li>"
        f"<li>Events tracked: {escape(_display(summary.get('events_total')))}</li>"
        f"<li>Events added this run: {escape(_display(summary.get('events_added_this_run')))}</li>"
        f"<li>Completed windows: {escape(_display(summary.get('completed_windows')))}</li>"
        f"<li>Pending windows: {escape(_display(summary.get('pending_windows')))}</li>"
        f"<li>Unavailable windows: {escape(_display(summary.get('unavailable_windows')))}</li>"
        f"<li>Provider calls made: {escape(_display(summary.get('provider_calls_made', 0)))}</li>"
        "</ul>",
    )
    cohort_rows = []
    for row in payload.get("cohorts", [])[:40] if isinstance(payload.get("cohorts"), list) else []:
        cohort_rows.append(
            "<tr>"
            f'<td>{escape(humanize_flag(row.get("cohort_type")))}</td>'
            f'<td><strong>{escape(str(row.get("cohort_name") or ""))}</strong></td>'
            f'<td>{escape(str(row.get("window_name") or ""))}</td>'
            f'<td>{escape(_display(row.get("completed_count")))}</td>'
            f'<td>{escape(_display(row.get("pending_count")))}</td>'
            f'<td>{escape(_display(row.get("average_return")))}</td>'
            f'<td>{escape(_display(row.get("hit_rate")))}</td>'
            f'<td>{escape("sample too small" if row.get("limited_sample_warning") else "")}</td>'
            "</tr>"
        )
    indicator_rows = []
    for row in payload.get("indicator_effectiveness", [])[:30] if isinstance(payload.get("indicator_effectiveness"), list) else []:
        metrics = row.get("metrics", {})
        indicator_rows.append(
            "<tr>"
            f'<td><strong>{escape(humanize_flag(row.get("indicator_flag")))}</strong></td>'
            f'<td>{escape(str(row.get("window_name") or ""))}</td>'
            f'<td>{escape(_display(metrics.get("completed_count")))}</td>'
            f'<td>{escape(_display(metrics.get("average_return")))}</td>'
            f'<td>{escape(_display(metrics.get("hit_rate")))}</td>'
            "</tr>"
        )
    suggestion_rows = []
    for item in payload.get("calibration_suggestions", []) if isinstance(payload.get("calibration_suggestions"), list) else []:
        suggestion_rows.append(
            "<tr>"
            f'<td><strong>{escape(humanize_flag(item.get("suggestion_id")))}</strong></td>'
            f'<td>{escape(str(item.get("suggestion") or ""))}</td>'
            f'<td>{escape(_display(item.get("sample_size")))}</td>'
            f'<td>{escape(_display(item.get("apply_automatically")))}</td>'
            "</tr>"
        )
    links = []
    if summary.get("report_path"):
        links.append(f'<li><span class="path">{escape(_relative_path(str(summary.get("report_path"))))}</span></li>')
    if summary.get("suggestions_path"):
        links.append(f'<li><span class="path">{escape(_relative_path(str(summary.get("suggestions_path"))))}</span></li>')
    return (
        overview
        + _card("Technical Label / Alignment Cohorts", _table(["Type", "Cohort", "Window", "Completed", "Pending", "Avg Return", "Hit Rate", "Warning"], cohort_rows) if cohort_rows else _empty("No cohort rows yet."))
        + _card("Indicator Effectiveness", _table(["Flag", "Window", "Completed", "Avg Return", "Hit Rate"], indicator_rows) if indicator_rows else _empty("No indicator effectiveness rows yet."))
        + _card("Calibration Suggestions", _table(["ID", "Suggestion", "Sample", "Automatic"], suggestion_rows) if suggestion_rows else _empty("No calibration suggestions yet."))
        + _card("Report Links", "<ul>" + "".join(links) + "</ul>" if links else _empty("No technical performance report links were available."))
    )


def _review_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    review = _section_items(sections, "review_queue")
    if not review:
        return _empty("No review queue items were available.")
    rows = []
    for item in review:
        confidence = item.get("confidence_explanation") if isinstance(item.get("confidence_explanation"), dict) else {}
        rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong><div class="muted">{escape(str(item.get("company_name") or ""))}</div></td>'
            f'<td>{_signal_badge(item.get("directional_signal"))}</td>'
            f'<td>{escape(_display(item.get("score")))}</td>'
            f'<td>{review_cell_html(item)}</td>'
            f'<td>{html_bullets([humanize_flag(value) + "." for value in (item.get("positive_drivers") or [])[:4]])}</td>'
            f'<td>{html_bullets([humanize_flag(value) + "." for value in (item.get("risk_flags") or [item.get("key_risk")]) if value][:4], muted=True)}</td>'
            f'<td>{confidence_html(confidence, item.get("confidence"))}</td>'
            "</tr>"
        )
    return _table(["Ticker", "Signal", "Score", "Why Now", "Positive Drivers", "Risks", "Confidence"], rows)


def _risk_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    signals = _signals(bundle)
    caveats = [
        item
        for item in signals
        if _has_text(item.get("negative_drivers"), "partial_data")
        or _has_text(item.get("risk_flags"), "partial_data")
        or _has_text(item.get("missing_data"), "missing")
    ]
    high_risk = [
        item
        for item in _section_items(sections, "high_risk")
        if item.get("directional_signal") not in {"BUY", "STRONG_BUY"} or not _has_text(item.get("risk_flags"), "partial_data")
    ]
    blocked = [item for item in signals if item.get("signal") == "DATA_BLOCKED"]
    parts = [_card("Data / Confidence Caveats", _risk_rows(caveats) or _empty("No data/confidence caveats were available."))]
    parts.append(_card("High-Risk Candidates", _risk_rows(high_risk) or _empty("No high-risk candidates were available.")))
    parts.append(_card("Data-Blocked Signals", _risk_rows(blocked) or _empty("No data-blocked signals were present.")))
    freshness = _freshness_summary(bundle)
    parts.append(
        _card(
            "Freshness Impact",
            "<ul>"
            f"<li>Critical stale candidates: {escape(_display(freshness.get('critical_stale_candidate_count', 0)))}</li>"
            f"<li>Optional unknown candidates: {escape(_display(freshness.get('optional_unknown_candidate_count', 0)))}</li>"
            f"<li>Stale candidates: {escape(_display(freshness.get('stale_candidate_count', 0)))}</li>"
            "</ul>",
        )
    )
    review_html = _review_tab(bundle, sections)
    parts.append(_card("Review Queue", review_html if review_html else _empty("No review queue items were available.")))
    return "".join(parts)


def _news_tab(bundle: DigestDataBundle) -> str:
    summary = bundle.raw.get("news_summary_json") if isinstance(bundle.raw.get("news_summary_json"), dict) else {}
    catalysts_payload = bundle.raw.get("catalysts_json")
    catalysts = catalysts_payload.get("catalysts", []) if isinstance(catalysts_payload, dict) else catalysts_payload if isinstance(catalysts_payload, list) else []
    rows = []
    for item in catalysts if isinstance(catalysts, list) else []:
        if not isinstance(item, dict):
            continue
        rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong></td>'
            f'<td>{escape(str(item.get("category") or ""))}</td>'
            f'<td>{escape(str(item.get("sentiment_label") or "unknown"))}</td>'
            f'<td>{escape(str(item.get("title") or ""))}<div class="muted">{escape(str(item.get("publisher") or ""))}</div></td>'
            f'<td>{escape(_display(item.get("age_days")))}</td>'
            "</tr>"
        )
    message = "News scan completed. No high-confidence catalysts detected." if summary else "News freshness is unknown in local outputs. No high-confidence catalysts are available."
    news_bullets = [
        f"Catalyst count: {_display(summary.get('catalyst_count', len(rows)))}.",
        f"Positive catalysts: {_display(summary.get('positive_catalyst_count', 0))}.",
        f"Risk catalysts: {_display(summary.get('risk_catalyst_count', 0))}.",
        message,
    ]
    if "unknown" in message.lower():
        news_bullets.extend(["Local outputs do not include fresh catalyst data.", "Catalyst boost was not applied."])
    overview = _card("News Status", html_bullets(news_bullets))
    return overview + (_table(["Ticker", "Category", "Sentiment", "Headline", "Age Days"], rows) if rows else _empty(message))


def _events_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    items: list[dict[str, Any]] = []
    review = _section_items(sections, "review_queue")
    candidate_rows = [candidate.to_dict() for candidate in bundle.candidates]
    seen: set[str] = set()
    for item in review + candidate_rows:
        text = " ".join(str(value) for value in item.get("bucket_names", [])) + " " + str(item.get("reason") or item.get("main_reason") or "")
        if "earnings" not in text.lower():
            continue
        ticker = str(item.get("ticker") or "").upper()
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        items.append({"ticker": ticker, "event": "Upcoming earnings watch", "context": "Event timing needs manual confirmation."})
    if not items:
        return _card(
            "Events Ahead",
            html_bullets(
                [
                    "No major candidate events found in saved data.",
                    "Earnings data is unavailable or not refreshed.",
                    "Review the full report before relying on event timing.",
                ]
            ),
        )
    rows = []
    for item in items[:20]:
        rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong></td>'
            f'<td>{escape(str(item.get("event") or ""))}</td>'
            f'<td>{escape(str(item.get("context") or ""))}</td>'
            "</tr>"
        )
    return _card("Events Ahead", _table(["Ticker", "Event", "Context"], rows))


def _outcomes_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    weak = _section_items(sections, "weak_outcomes")
    backtest = _section_summary(sections, "backtest_snapshot") or bundle.backtest.to_dict()
    weak_rows = []
    for item in weak:
        weak_rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong></td>'
            f'<td>{escape(str(item.get("reason") or ""))}</td>'
            f'<td>{escape(_join(item.get("bucket_names")))}</td>'
            "</tr>"
        )
    backtest_bullets = [
        f"Backtest scenarios reviewed: {_display(backtest.get('strategy_count'))}.",
        f"Completed windows: {_display(backtest.get('completed_candidate_windows'))}.",
        f"Pending windows: {_display(backtest.get('pending_candidate_windows'))}.",
    ]
    if (backtest.get("completed_candidate_windows") or 0) == 0 and (backtest.get("pending_candidate_windows") or 0):
        backtest_bullets.extend(["Backtest is warming up.", "Do not rely on backtest ranking yet."])
    if backtest.get("sample_size_warnings"):
        backtest_bullets.extend(["Sample size is limited.", "Treat early results as directional only."])
    backtest_html = _card("Lightweight Backtest Snapshot", html_bullets(backtest_bullets))
    return (_table(["Ticker", "Reason", "Buckets"], weak_rows) if weak_rows else _empty("No weak outcome warnings were available.")) + backtest_html


def _provider_tab(bundle: DigestDataBundle, sections: list[DigestSection]) -> str:
    provider = bundle.provider_quality.to_dict()
    freshness = _section_summary(sections, "provider_quality") or _freshness_summary(bundle)
    rows = [
        ("Provider status", freshness.get("provider_display_status") or provider_status_to_human(provider.get("status"))),
        ("Provider detail", provider_status_to_human(freshness.get("raw_provider_status") or provider.get("status"))),
        ("Primary provider", provider.get("primary_provider")),
        ("Data mode", data_mode_to_human(freshness.get("fmp_mode"))),
        ("Fallback count", provider.get("fallback_count")),
        ("Conflicts", provider.get("provider_conflict_count")),
        ("Critical data", freshness_status_to_human(freshness.get("critical_data_status"))),
        ("Price freshness", freshness_status_to_human(freshness.get("price_data_status"))),
        ("Fundamentals freshness", freshness_status_to_human(freshness.get("fundamentals_status"))),
        ("Optional news/catalysts", freshness_status_to_human(freshness.get("optional_data_status"))),
        ("Provider validation", freshness_status_to_human(freshness.get("provider_validation_status"))),
        ("Signal-blocking stale data", freshness.get("signal_blocking_stale_candidate_count")),
    ]
    explanation = _card(
        "What Saved Data Mode Means",
        html_bullets([
            "Report used saved Qavorel data.",
            "No provider calls were made.",
            "FMP free-tier usage was protected.",
        ]),
    )
    return _key_value_table(rows) + explanation


def _human_timestamp(value: Any, config: dict[str, Any]) -> str:
    return format_generated_timestamp(value, str(config.get("timezone") or "America/New_York"))


def _reports_tab(bundle: DigestDataBundle) -> str:
    groups = {
        "Core Reports": ["Main Report", "Alerts", "Triage", "Outcomes"],
        "Signal Reports": ["Directional Signals", "Directional Signal Diagnostics", "Signal Calibration", "Research Plans", "Research Plan Validation", "Research Plan Quality", "Core 50 Watchlist"],
        "Context Reports": ["Technical Indicators", "Technical / Directional Alignment", "Technical Performance", "Technical Calibration Suggestions", "News & Catalysts", "Sector Watchlists", "Data Freshness", "Backtest"],
        "Provider Reports": ["Provider Validation", "Calibration"],
    }
    blocks = []
    for title, labels in groups.items():
        rows = []
        for label in labels:
            path = bundle.report_paths.get(label)
            if not path:
                continue
            rows.append(
                "<tr>"
                f"<td><strong>{escape(label)}</strong></td>"
                f'<td><span class="path">{escape(_relative_path(path))}</span><div class="abs-path">{escape(path)}</div></td>'
                "</tr>"
            )
        if rows:
            blocks.append(_card(title, _table(["Report", "Path"], rows)))
    return "".join(blocks) if blocks else _empty("No report paths were available.")


def _risk_rows(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    table_rows = []
    for item in rows:
        table_rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong></td>'
            f'<td>{_signal_badge(item.get("signal") or item.get("directional_signal"))}</td>'
            f'<td>{escape(_display(item.get("brain_v2_score") or item.get("score")))}</td>'
            f'<td>{html_bullets([humanize_flag(value) + "." for value in (item.get("risk_flags") or item.get("negative_drivers") or [])[:4]], muted=True)}</td>'
            f'<td>{risk_cell_html(item)}</td>'
            "</tr>"
        )
    return _table(["Ticker", "Signal", "Score", "Flags", "Reason"], table_rows)


def _technical_subset_table(rows: list[dict[str, Any]], alignment_by_ticker: dict[str, dict[str, Any]], predicate: Any) -> str:
    table_rows = []
    for item in [row for row in rows if predicate(row)][:12]:
        alignment = alignment_by_ticker.get(str(item.get("ticker", "")).upper(), {})
        table_rows.append(
            "<tr>"
            f'<td><strong>{escape(str(item.get("ticker") or ""))}</strong></td>'
            f'<td>{_signal_badge(alignment.get("directional_signal"))}</td>'
            f'<td>{escape(str(item.get("technical_confirmation_label") or ""))}</td>'
            f'<td>{escape(str(item.get("technical_confirmation_subtype") or ""))}</td>'
            f'<td>{escape(_display(item.get("technical_composite_score")))}</td>'
            f'<td>{html_bullets(caveats_to_bullets(item.get("technical_conflict_summary") or alignment.get("alignment_category"), max_items=2), muted=True)}</td>'
            f'<td>{technical_cell_html(item)}</td>'
            "</tr>"
        )
    return _table(["Ticker", "Directional", "Label", "Subtype", "Composite", "Conflict", "Risk Detail"], table_rows) if table_rows else ""


def _section_summary(sections: list[DigestSection], section_id: str) -> dict[str, Any]:
    section = next((item for item in sections if item.section_id == section_id), None)
    return section.summary if section else {}


def _section_items(sections: list[DigestSection], section_id: str) -> list[dict[str, Any]]:
    section = next((item for item in sections if item.section_id == section_id), None)
    return section.items if section else []


def _signals(bundle: DigestDataBundle) -> list[dict[str, Any]]:
    payload = bundle.raw.get("directional_signals_json")
    rows = payload.get("signals", []) if isinstance(payload, dict) else []
    return [item for item in rows if isinstance(item, dict)]


def _signal_counts(bundle: DigestDataBundle) -> dict[str, Any]:
    summary = bundle.raw.get("directional_signal_summary_json")
    if isinstance(summary, dict) and isinstance(summary.get("signal_counts"), dict):
        return summary["signal_counts"]
    payload = bundle.raw.get("directional_signals_json")
    if isinstance(payload, dict) and isinstance(payload.get("summary"), dict):
        return payload["summary"].get("signal_counts", {})
    return {}


def _freshness_summary(bundle: DigestDataBundle) -> dict[str, Any]:
    summary = bundle.raw.get("freshness_summary_json")
    if isinstance(summary, dict):
        return summary
    payload = bundle.raw.get("freshness_json")
    if isinstance(payload, dict) and isinstance(payload.get("summary"), dict):
        return payload["summary"]
    return {}


def _metric(label: str, value: Any) -> str:
    return f'<div class="metric"><span>{escape(label)}</span><strong>{escape(_display(value))}</strong></div>'


def _card(title: str, html: str) -> str:
    return f'<div class="card"><h3>{escape(title)}</h3>{html}</div>'


def _table(headers: list[str], rows: list[str]) -> str:
    if not rows:
        return _empty("No rows available.")
    head = "".join(f"<th>{escape(header)}</th>" for header in headers)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def _key_value_table(rows: list[tuple[str, Any]]) -> str:
    table_rows = [f"<tr><td>{escape(label)}</td><td><strong>{escape(_display(value))}</strong></td></tr>" for label, value in rows]
    return _table(["Field", "Value"], table_rows)


def _signal_badge(signal: Any) -> str:
    text = str(signal or "n/a")
    return f'<span class="badge {escape(text)}">{escape(humanize_signal(text))}</span>'


def _confidence_text(explanation: dict[str, Any], fallback: Any) -> str:
    if explanation:
        return f"{_display(explanation.get('confidence_band'))} {_display(explanation.get('confidence_percent'))}%"
    return _display(fallback)


def _display(value: Any) -> str:
    if value is None or value == "":
        return "n/a"
    if isinstance(value, float):
        return f"{value:.1f}" if abs(value) >= 1 else f"{value:.2f}"
    return str(value)


def _money(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"${numeric:.2f}"


def _pct(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"{numeric:+.2f}%"


def _multiple(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"{numeric:.2f}x"


def _atr(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"{numeric:.2f} ATR"


def _rr(value: Any) -> str:
    numeric = _number(value)
    return "n/a" if numeric is None else f"{numeric:.2f}R"


def _price_zone(card: dict[str, Any]) -> str:
    low = _money(card.get("ideal_entry_low"))
    high = _money(card.get("ideal_entry_high"))
    return "n/a" if low == "n/a" or high == "n/a" else f"{low} - {high}"


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _join(values: Any) -> str:
    if not isinstance(values, list):
        return str(values or "none")
    clean = [str(value) for value in values if value]
    return ", ".join(clean[:6]) if clean else "none"


def _has_text(values: Any, needle: str) -> bool:
    return needle in _join(values)


def _relative_path(path: str) -> str:
    marker = "projects/alphahunter/"
    if marker in path:
        return marker + path.split(marker, 1)[1]
    return path


def _empty(message: str) -> str:
    return f'<p class="muted">{escape(message)}</p>'
