"""CLI for generating and serving the Qavorel dashboard."""

from __future__ import annotations

import argparse
import json
import shutil
import threading
import webbrowser
from pathlib import Path

from .dashboard_config import (
    ARTIFACT_ROOT,
    LATEST_DASHBOARD_DATA,
    LATEST_DASHBOARD_QUALITY_HTML,
    LATEST_SCREENSHOT_DIR,
    OUTPUT_DIR,
    QUALITY_HTML,
    SCREENSHOT_DIR,
    SCREENSHOT_MANIFEST_HTML,
)
from .dashboard_action_security import generate_session_token, read_persisted_action_token, write_persisted_action_token
from .dashboard_action_audit import write_action_audit
from .dashboard_dependency_doctor import install_dashboard_screenshot_deps, run_dashboard_dependency_doctor
from .dashboard_quality import run_dashboard_quality
from .dashboard_renderer import generate_dashboard, generate_dashboard_mockup
from .dashboard_screenshots import generate_dashboard_screenshots
from .dashboard_home_refresh import refresh_home_data
from .dashboard_action_runner import build_dashboard_command
from .dashboard_server import create_dashboard_server, dashboard_url
from .dashboard_etrade_connection import dashboard_etrade_action


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the Qavorel artifact dashboard.")
    parser.add_argument("--generate-mockup", action="store_true")
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--mock-data", action="store_true")
    parser.add_argument("--real-artifacts", action="store_true")
    parser.add_argument("--artifact-root", default=str(ARTIFACT_ROOT))
    parser.add_argument("--stale-after-minutes", type=int, default=240)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--screenshot", action="store_true")
    parser.add_argument("--contact-sheet", action="store_true")
    parser.add_argument("--serve-check", action="store_true")
    parser.add_argument("--dashboard-actions-enabled", action="store_true")
    parser.add_argument("--dashboard-action-timeout-minutes", type=int, default=60)
    parser.add_argument("--dashboard-max-concurrent-analysis-actions", type=int, default=1)
    parser.add_argument("--dashboard-broker-action-lock", action="store_true", default=True)
    parser.add_argument("--dashboard-action-dry-run", action="store_true")
    parser.add_argument("--dashboard-open-after-action", action="store_true")
    parser.add_argument("--dashboard-auto-refresh-after-action", action="store_true", default=True)
    parser.add_argument("--dashboard-dependency-doctor", action="store_true")
    parser.add_argument("--install-dashboard-screenshot-deps", action="store_true")
    parser.add_argument("--confirm-install-dashboard-screenshot-deps", action="store_true")
    parser.add_argument("--refresh-home-data", action="store_true")
    parser.add_argument("--earnings-post-event-recheck", action="store_true")
    parser.add_argument("--earnings-date", default="today")
    parser.add_argument("--earnings-session", default="all")
    parser.add_argument("--earnings-calendar-source", default="nasdaq")
    parser.add_argument("--earnings-risk-mode", default="conservative")
    parser.add_argument("--earnings-min-price", type=float, default=5)
    parser.add_argument("--earnings-min-dollar-volume", type=float, default=10_000_000)
    parser.add_argument("--provider-mode", default="live")
    parser.add_argument("--etrade-start-oauth-login", action="store_true")
    parser.add_argument("--etrade-submit-oauth-verifier", action="store_true")
    parser.add_argument("--etrade-test-quote", action="store_true")
    parser.add_argument("--environment", choices=["sandbox", "production"], default="sandbox")
    parser.add_argument("--verifier")
    parser.add_argument("--symbol", default="SPY")
    args = parser.parse_args(argv)

    if args.etrade_start_oauth_login or args.etrade_submit_oauth_verifier or args.etrade_test_quote:
        if args.etrade_start_oauth_login:
            payload = dashboard_etrade_action("etrade_start_manual_oauth_login", {"environment": args.environment})
            cli_payload = {key: value for key, value in payload.items() if key != "authorization_url"}
            if payload.get("authorization_url"):
                cli_payload["authorization_url"] = payload["authorization_url"]
        elif args.etrade_submit_oauth_verifier:
            flow_id = ""
            try:
                flow = json.loads(Path("projects/alphahunter/output/dashboard/broker/latest_etrade_oauth_flow.json").read_text(encoding="utf-8"))
                flow_id = str(flow.get("flow_id") or "")
            except Exception:
                pass
            payload = dashboard_etrade_action("etrade_submit_oauth_verifier", {"environment": args.environment, "flow_id": flow_id, "verifier_code": args.verifier or ""})
            cli_payload = payload
        else:
            payload = dashboard_etrade_action("etrade_test_quote", {"environment": args.environment, "symbol": args.symbol})
            cli_payload = payload
        print(json.dumps(cli_payload, indent=2, sort_keys=True))
        return 0 if payload.get("status") in {"connected", "succeeded", "login_url_ready", "account_selection_required"} else 2

    if args.refresh_home_data:
        payload = refresh_home_data(provider_mode=str(args.provider_mode or "live"))
        generate_dashboard(
            data_mode="real_artifacts",
            artifact_root=args.artifact_root,
            stale_after_minutes=args.stale_after_minutes,
            dashboard_actions_enabled=bool(args.dashboard_actions_enabled),
            dashboard_action_token="",
        )
        print(json.dumps({"status": payload.get("status"), "home_refresh_html": "projects/alphahunter/output/dashboard/home_refresh/latest_home_refresh_status.html", "dashboard": "projects/alphahunter/output/dashboard/latest_dashboard.html", "warnings": payload.get("warnings", []), "errors": payload.get("errors", [])}, indent=2))
        return 0 if payload.get("status") in {"completed", "completed_with_warnings"} else 2

    if args.earnings_post_event_recheck:
        import subprocess
        spec = build_dashboard_command(
            "post_event_earnings_recheck",
            {
                "earnings_date": args.earnings_date,
                "earnings_session": args.earnings_session,
                "earnings_calendar_source": args.earnings_calendar_source,
                "earnings_risk_mode": args.earnings_risk_mode,
                "earnings_min_price": args.earnings_min_price,
                "earnings_min_dollar_volume": args.earnings_min_dollar_volume,
                "earnings_no_hold_through_event": True,
                "earnings_include_unknown_time": True,
                "provider_mode": args.provider_mode,
            },
        )
        completed = subprocess.run(spec.args, capture_output=True, text=True, timeout=60 * 60)
        generate_dashboard(
            data_mode="real_artifacts",
            artifact_root=args.artifact_root,
            stale_after_minutes=args.stale_after_minutes,
            dashboard_actions_enabled=bool(args.dashboard_actions_enabled),
            dashboard_action_token="",
        )
        print(json.dumps({"status": "completed" if completed.returncode == 0 else "failed", "returncode": completed.returncode, "earnings_workbench": "projects/alphahunter/output/dashboard/earnings/latest_earnings_dashboard_state.html", "stderr": (completed.stderr or "")[-1000:]}, indent=2))
        return 0 if completed.returncode == 0 else 2

    if args.dashboard_dependency_doctor:
        payload = run_dashboard_dependency_doctor(check_server=bool(args.serve_check), server_url=dashboard_url(port=args.port))
        print(json.dumps({"status": payload.get("status"), "doctor_html": "projects/alphahunter/output/dashboard/latest_dashboard_dependency_doctor.html", "remediation": payload.get("remediation", [])}, indent=2))
        return 0 if payload.get("status") in {"passed", "warnings"} else 2

    if args.install_dashboard_screenshot_deps:
        payload = install_dashboard_screenshot_deps(confirm=bool(args.confirm_install_dashboard_screenshot_deps))
        print(json.dumps({"status": payload.get("status"), "doctor_html": "projects/alphahunter/output/dashboard/latest_dashboard_dependency_doctor.html"}, indent=2))
        return 0 if payload.get("status") == "completed" else 2

    if not (args.generate_mockup or args.generate or args.mock_data or args.real_artifacts or args.serve):
        parser.error("Use --generate --real-artifacts, --generate-mockup, or --serve.")

    if args.generate_mockup:
        result = generate_dashboard_mockup(output_dir=OUTPUT_DIR)
        screenshot_warning = _preserve_existing_contact_sheet()
        quality = run_dashboard_quality(html_path=result["html"], js_path=result["js"], data_path=result["data"], write=True)
        if screenshot_warning:
            quality.setdefault("warnings", []).append(screenshot_warning)
        if args.open and not args.serve:
            webbrowser.open(Path(result["html"]).resolve().as_uri())
        print(json.dumps({"status": quality["status"], "outputs": result, "quality_html": str(QUALITY_HTML), "warnings": quality.get("warnings", [])}, indent=2))
        return 0 if quality["status"] == "passed" else 2

    data_mode = "mock_data" if args.mock_data and not args.real_artifacts else "real_artifacts"
    action_token = _dashboard_action_token(args.dashboard_actions_enabled)
    result = generate_dashboard(
        data_mode=data_mode,
        artifact_root=args.artifact_root,
        stale_after_minutes=args.stale_after_minutes,
        dashboard_actions_enabled=bool(args.dashboard_actions_enabled),
        dashboard_action_token=action_token,
    )
    if args.dashboard_actions_enabled:
        write_action_audit(
            {
                "action_type": "dashboard_server_started",
                "status": "active" if args.serve else "generated",
                "profile": "dashboard",
                "preflight_status": "passed",
                "broker_preview_called": False,
                "broker_place_called": False,
                "production_endpoint_used": False,
                "live_orders_placed": 0,
                "message": "Dashboard action mode enabled with local session token.",
            }
        )

    server = None
    url = dashboard_url(port=args.port)
    server_thread = None
    if args.serve or args.screenshot or args.serve_check:
        server = create_dashboard_server(
            port=args.port,
            output_root=args.artifact_root,
            actions_enabled=bool(args.dashboard_actions_enabled),
            session_token=action_token,
            action_timeout_minutes=int(args.dashboard_action_timeout_minutes or 60),
            action_dry_run=bool(args.dashboard_action_dry_run),
            auto_refresh_after_action=bool(args.dashboard_auto_refresh_after_action),
            max_concurrent_analysis_actions=int(args.dashboard_max_concurrent_analysis_actions or 1),
            broker_action_lock=bool(args.dashboard_broker_action_lock),
        )
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()

    if args.screenshot:
        generate_dashboard_screenshots(dashboard_url=url, output_dir=LATEST_SCREENSHOT_DIR, contact_sheet=bool(args.contact_sheet))

    quality = run_dashboard_quality(
        html_path=result["html"],
        js_path=result["js"],
        data_path=result["data"],
        write=True,
        serve_check_url=url if args.serve_check or args.serve else None,
    )

    if args.open:
        if args.serve:
            webbrowser.open(url)
        else:
            webbrowser.open(Path(result["html"]).resolve().as_uri())

    payload = {
        "status": quality["status"],
        "outputs": result,
        "quality_html": str(LATEST_DASHBOARD_QUALITY_HTML),
        "url": url if args.serve else None,
        "screenshot_manifest": str(SCREENSHOT_MANIFEST_HTML) if args.screenshot else None,
        "dashboard_actions_enabled": bool(args.dashboard_actions_enabled),
        "warnings": quality.get("warnings", []),
    }
    print(json.dumps(payload, indent=2))

    if args.serve:
        print("Qavorel dashboard available at:")
        print(url)
        try:
            assert server is not None
            server_thread.join() if server_thread else server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            server.server_close()
    elif server is not None:
        server.shutdown()
        server.server_close()
    return 0 if quality["status"] == "passed" else 2


def _preserve_existing_contact_sheet() -> str | None:
    """Keep the uploaded contact sheet when screenshot tooling is unavailable."""

    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    contact_sheet = SCREENSHOT_DIR / "contact_sheet.png"
    if contact_sheet.exists():
        return "Screenshot automation was not run; preserved existing contact sheet."
    uploaded = Path("/tmp/qavorel_dashboard_upload/projects/alphahunter/output/dashboard/mockups/screens/contact_sheet.png")
    if uploaded.exists():
        shutil.copyfile(uploaded, contact_sheet)
        return "Screenshot automation was not run; copied uploaded contact sheet."
    return "Screenshot automation was not run; no contact sheet was available."


def _dashboard_action_token(actions_enabled: bool) -> str:
    if not actions_enabled:
        return ""
    token = read_persisted_action_token()
    if token:
        return token
    try:
        existing = json.loads(LATEST_DASHBOARD_DATA.read_text(encoding="utf-8"))
        token = str(existing.get("dashboard_action_token") or "")
        if token:
            return write_persisted_action_token(token)
    except Exception:
        pass
    return write_persisted_action_token(generate_session_token())


if __name__ == "__main__":
    raise SystemExit(main())
