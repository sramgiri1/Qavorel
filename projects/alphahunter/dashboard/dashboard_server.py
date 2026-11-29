"""Localhost viewer and optional safe action server for Qavorel dashboard artifacts."""

from __future__ import annotations

import json
import threading
import uuid
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

from .dashboard_action_audit import write_disabled_action_audit
from .dashboard_action_runner import DashboardActionRunnerConfig, run_dashboard_action
from .dashboard_action_security import generate_session_token, get_or_create_persisted_action_token, redact_payload, validate_action_token
from .dashboard_action_store import read_action_status, read_latest_status, utc_now, write_action_status_by_id
from .dashboard_action_types import DashboardActionRequest, ETRADE_CONNECTION_ACTIONS
from .dashboard_config import ARTIFACT_ROOT


class QavorelDashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[SimpleHTTPRequestHandler],
        *,
        actions_enabled: bool = False,
        session_token: str | None = None,
        action_timeout_minutes: int = 60,
        action_dry_run: bool = False,
        auto_refresh_after_action: bool = True,
        max_concurrent_analysis_actions: int = 1,
        broker_action_lock: bool = True,
    ) -> None:
        super().__init__(server_address, handler_class)
        self.actions_enabled = bool(actions_enabled)
        self.session_token = session_token or (get_or_create_persisted_action_token() if self.actions_enabled else generate_session_token())
        self.action_timeout_minutes = int(action_timeout_minutes or 60)
        self.action_dry_run = bool(action_dry_run)
        self.auto_refresh_after_action = bool(auto_refresh_after_action)
        self.analysis_semaphore = threading.Semaphore(max(1, int(max_concurrent_analysis_actions or 1)))
        self.broker_lock = threading.Lock() if broker_action_lock else _NullLock()


class _NullLock:
    def __enter__(self) -> "_NullLock":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None


class DashboardHandler(SimpleHTTPRequestHandler):
    server_version = "QavorelDashboard/0.3"

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
        path = urlparse(self.path).path
        if path.startswith("/api/actions/") and path.endswith("/status"):
            action_id = path.split("/")[-2]
            self._send_json(read_action_status(action_id) or {"action_id": action_id, "status": "unknown"})
            return
        if path == "/api/actions/latest/status":
            self._send_json(read_latest_status() or {"status": "none"})
            return
        if path.startswith("/api/actions"):
            self.send_error(405, "GET action mutation is not allowed. Use POST /api/actions.")
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path != "/api/actions":
            self.send_error(405, "POST is available only for /api/actions when enabled.")
            return
        server = self._server()
        if not server.actions_enabled:
            write_disabled_action_audit("unknown", {})
            self.send_error(405, "Dashboard action server is disabled. Restart with --dashboard-actions-enabled.")
            return
        body = self._read_json_body()
        if body is None:
            self.send_error(400, "Invalid JSON body.")
            return
        token = str(body.get("token") or "")
        if not validate_action_token(token, server.session_token):
            self._send_json({"status": "blocked", "errors": ["Missing or invalid dashboard action token."]}, status=403)
            return
        action_type = str(body.get("action_type") or "")
        payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
        action_id = f"dash-{uuid.uuid4().hex[:12]}"
        request = DashboardActionRequest(action_type=action_type, payload=payload, token="[REDACTED]", action_id=action_id, requested_at=utc_now())
        status = {
            "action_id": action_id,
            "action_type": action_type,
            "requested_at": request.requested_at,
            "status": "queued",
            "current_stage": "queued",
            "progress_message": "Dashboard action queued.",
            "payload": redact_payload(payload),
            "warnings": [],
            "errors": [],
            "output_paths": {},
        }
        write_action_status_by_id(action_id, status)
        if action_type in ETRADE_CONNECTION_ACTIONS:
            result = self._run_request_sync(request)
            self._send_json(result.to_dict(), status=200)
            return
        thread = threading.Thread(target=self._run_request, args=(request,), daemon=True)
        thread.start()
        self._send_json({"action_id": action_id, "status": "queued", "status_url": f"/api/actions/{action_id}/status"}, status=202)

    def do_PUT(self) -> None:  # noqa: N802
        self.send_error(405, "PUT actions are not supported.")

    def do_DELETE(self) -> None:  # noqa: N802
        self.send_error(405, "DELETE actions are not supported.")

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return

    def _run_request(self, request: DashboardActionRequest) -> None:
        server = self._server()
        broker_actions = {"sandbox_preview", "sandbox_sell_preview", "production_preview", "live_canary_dry_run", "sandbox_place_from_preview", "sandbox_sell_place_from_preview"} | ETRADE_CONNECTION_ACTIONS
        lock = server.broker_lock if request.action_type in broker_actions else server.analysis_semaphore
        with lock:
            cfg = DashboardActionRunnerConfig(
                timeout_minutes=server.action_timeout_minutes,
                dry_run=server.action_dry_run,
                auto_refresh_after_action=server.auto_refresh_after_action,
                dashboard_actions_enabled=server.actions_enabled,
                dashboard_action_token=server.session_token,
            )
            run_dashboard_action(request, config=cfg)

    def _run_request_sync(self, request: DashboardActionRequest):
        server = self._server()
        with server.broker_lock:
            cfg = DashboardActionRunnerConfig(
                timeout_minutes=server.action_timeout_minutes,
                dry_run=server.action_dry_run,
                auto_refresh_after_action=server.auto_refresh_after_action,
                dashboard_actions_enabled=server.actions_enabled,
                dashboard_action_token=server.session_token,
            )
            return run_dashboard_action(request, config=cfg)

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(min(length, 2_000_000))
            loaded = json.loads(raw.decode("utf-8") or "{}")
            return loaded if isinstance(loaded, dict) else None
        except Exception:
            return None

    def _send_json(self, payload: dict[str, Any], *, status: int = 200) -> None:
        data = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _server(self) -> QavorelDashboardServer:
        return self.server  # type: ignore[return-value]


def create_dashboard_server(
    *,
    port: int = 8766,
    output_root: str | Path = ARTIFACT_ROOT,
    actions_enabled: bool = False,
    session_token: str | None = None,
    action_timeout_minutes: int = 60,
    action_dry_run: bool = False,
    auto_refresh_after_action: bool = True,
    max_concurrent_analysis_actions: int = 1,
    broker_action_lock: bool = True,
) -> QavorelDashboardServer:
    root = Path(output_root).resolve()
    handler = partial(DashboardHandler, directory=str(root))
    return QavorelDashboardServer(
        ("127.0.0.1", int(port)),
        handler,
        actions_enabled=actions_enabled,
        session_token=session_token,
        action_timeout_minutes=action_timeout_minutes,
        action_dry_run=action_dry_run,
        auto_refresh_after_action=auto_refresh_after_action,
        max_concurrent_analysis_actions=max_concurrent_analysis_actions,
        broker_action_lock=broker_action_lock,
    )


@contextmanager
def dashboard_server_context(*, port: int = 8766, output_root: str | Path = ARTIFACT_ROOT, actions_enabled: bool = False) -> Iterator[QavorelDashboardServer]:
    server = create_dashboard_server(port=port, output_root=output_root, actions_enabled=actions_enabled)
    try:
        yield server
    finally:
        server.server_close()


def dashboard_url(*, port: int = 8766) -> str:
    return f"http://127.0.0.1:{int(port)}/dashboard/latest_dashboard.html"
