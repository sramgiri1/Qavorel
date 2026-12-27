"""Static HTML renderer for the Qavorel dashboard scaffold."""

from __future__ import annotations

import html
import json
import shutil
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand_assets import asset_data_uri

from .dashboard_config import (
    CSS_PATH,
    JS_PATH,
    LATEST_DASHBOARD_CSS,
    LATEST_DASHBOARD_DATA,
    LATEST_DASHBOARD_HTML,
    LATEST_DASHBOARD_JS,
    OUTPUT_CSS,
    OUTPUT_DATA,
    OUTPUT_DIR,
    OUTPUT_HTML,
    OUTPUT_JS,
    SCREENSHOT_DIR,
    TEMPLATE_PATH,
)
from .dashboard_report_previews import generate_dashboard_report_previews
from .dashboard_state_builder import apply_dashboard_action_config, build_dashboard_state, build_mock_dashboard_state
from .dashboard_types import DashboardState


def _json_for_script_tag(payload: dict[str, Any]) -> str:
    data_json = json.dumps(payload, sort_keys=True)
    return (
        data_json.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )


def _copy_vendor_assets(output_dir: Path) -> None:
    source = CSS_PATH.parent / "vendor" / "ag-grid"
    target = Path(output_dir) / "vendor" / "ag-grid"
    if not source.exists():
        return
    target.mkdir(parents=True, exist_ok=True)
    for path in source.iterdir():
        if path.is_file():
            shutil.copyfile(path, target / path.name)


def _versioned_asset_name(output_name: str, source_path: Path) -> str:
    version = source_path.stat().st_mtime_ns
    return f"{output_name}?v={version}"


def render_dashboard_html(state: DashboardState, *, css_href: str = "qavorel_dashboard_mockup.css", js_src: str = "qavorel_dashboard_mockup.js") -> str:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    data_json = _json_for_script_tag(state.to_dict())
    return (
        template.replace("{{ css_href }}", html.escape(css_href, quote=True))
        .replace("{{ js_src }}", html.escape(js_src, quote=True))
        .replace("{{ brand_logo_src }}", html.escape(asset_data_uri("horizontal_logo", channel="report"), quote=True))
        .replace("{{ dashboard_data_json }}", data_json)
    )


def generate_dashboard_mockup(*, output_dir: str | Path = OUTPUT_DIR, state: DashboardState | None = None) -> dict[str, Any]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    dashboard_state = state or build_mock_dashboard_state()
    apply_dashboard_action_config(dashboard_state, actions_enabled=False)
    html_text = render_dashboard_html(
        dashboard_state,
        css_href=_versioned_asset_name(OUTPUT_CSS.name, CSS_PATH),
        js_src=_versioned_asset_name(OUTPUT_JS.name, JS_PATH),
    )
    html_path = out / OUTPUT_HTML.name
    css_path = out / OUTPUT_CSS.name
    js_path = out / OUTPUT_JS.name
    data_path = out / OUTPUT_DATA.name
    html_path.write_text(html_text, encoding="utf-8")
    shutil.copyfile(CSS_PATH, css_path)
    shutil.copyfile(JS_PATH, js_path)
    _copy_vendor_assets(out)
    data_path.write_text(json.dumps(dashboard_state.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "html": str(html_path),
        "css": str(css_path),
        "js": str(js_path),
        "data": str(data_path),
    }


def generate_dashboard(
    *,
    output_dir: str | Path = LATEST_DASHBOARD_HTML.parent,
    data_mode: str = "real_artifacts",
    artifact_root: str | Path = "projects/alphahunter/output",
    stale_after_minutes: int = 240,
    state: DashboardState | None = None,
    dashboard_actions_enabled: bool = False,
    dashboard_action_token: str = "",
) -> dict[str, Any]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    dashboard_state = state or build_dashboard_state(data_mode=data_mode, artifact_root=artifact_root, stale_after_minutes=stale_after_minutes)
    apply_dashboard_action_config(dashboard_state, actions_enabled=dashboard_actions_enabled, session_token=dashboard_action_token)
    html_path = out / LATEST_DASHBOARD_HTML.name
    css_path = out / LATEST_DASHBOARD_CSS.name
    js_path = out / LATEST_DASHBOARD_JS.name
    data_path = out / LATEST_DASHBOARD_DATA.name
    html_path.write_text(
        render_dashboard_html(
            dashboard_state,
            css_href=_versioned_asset_name(css_path.name, CSS_PATH),
            js_src=_versioned_asset_name(js_path.name, JS_PATH),
        ),
        encoding="utf-8",
    )
    shutil.copyfile(CSS_PATH, css_path)
    shutil.copyfile(JS_PATH, js_path)
    _copy_vendor_assets(out)
    data_path.write_text(json.dumps(dashboard_state.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    previews = generate_dashboard_report_previews(artifact_root=artifact_root, output_dir=out / "report_previews")
    return {
        "html": str(html_path),
        "css": str(css_path),
        "js": str(js_path),
        "data": str(data_path),
        "previews": previews,
    }
