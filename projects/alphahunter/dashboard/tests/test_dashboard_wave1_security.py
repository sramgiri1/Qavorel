from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_action_security import write_persisted_action_token
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard
from projects.alphahunter.dashboard.dashboard_server import create_dashboard_server
from projects.alphahunter.dashboard import dashboard_action_security as security


def test_session_token_file_is_mode_0600(tmp_path, monkeypatch) -> None:
    token_path = tmp_path / "latest_dashboard_action_session.json"
    monkeypatch.setattr(security, "DASHBOARD_ACTION_SESSION_JSON", token_path)
    write_persisted_action_token("secret-token")
    assert token_path.exists()
    assert oct(token_path.stat().st_mode & 0o777) == "0o600"


def test_generated_dashboard_artifacts_omit_bearer_token(tmp_path: Path) -> None:
    outputs = generate_dashboard(
        output_dir=tmp_path / "dashboard",
        data_mode="mock_data",
        dashboard_actions_enabled=True,
        dashboard_action_token="super-secret-token",
    )
    data = Path(outputs["data"]).read_text(encoding="utf-8")
    html = Path(outputs["html"]).read_text(encoding="utf-8")
    assert "super-secret-token" not in data
    assert "super-secret-token" not in html
    payload = json.loads(data)
    assert payload.get("dashboard_action_token") in {"", None}


def test_status_endpoint_requires_bearer_token(tmp_path: Path) -> None:
    root = tmp_path / "output"
    (root / "dashboard").mkdir(parents=True)
    (root / "dashboard" / "latest_dashboard.html").write_text("Qavorel Dashboard", encoding="utf-8")
    server = create_dashboard_server(port=0, output_root=root, actions_enabled=True, session_token="TOKEN")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        _, port = server.server_address
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/actions/latest/status", timeout=3)
            assert False, "status should require a token"
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/actions/latest/status",
            headers={"Authorization": "Bearer TOKEN"},
        )
        with urllib.request.urlopen(req, timeout=3) as response:
            assert response.status == 200
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/actions/session", timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        assert payload["token"] == "TOKEN"
    finally:
        server.shutdown()
        server.server_close()


def test_oauth_http_response_redacts_authorization_url(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "output"
    (root / "dashboard").mkdir(parents=True)
    (root / "dashboard" / "latest_dashboard.html").write_text("Qavorel Dashboard", encoding="utf-8")

    class Result:
        def to_dict(self):
            return {
                "status": "completed",
                "data": {
                    "flow_id": "etrade-sandbox-abc",
                    "authorization_url": "https://us.etrade.com/e/t/etws/authorize?key=secret&token=reqtoken",
                    "authorization_url_redacted": "https://us.etrade.com/e/t/etws/authorize?key=%2A%2A%2A&token=%2A%2A%2A",
                },
            }

    monkeypatch.setattr("projects.alphahunter.dashboard.dashboard_server.run_dashboard_action", lambda request, config=None: Result())
    server = create_dashboard_server(port=0, output_root=root, actions_enabled=True, session_token="TOKEN")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        _, port = server.server_address
        body = json.dumps({"token": "TOKEN", "action_type": "etrade_start_manual_oauth_login", "payload": {"environment": "sandbox"}}).encode("utf-8")
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/actions", data=body, method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        dumped = json.dumps(payload)
        assert "reqtoken" not in dumped
        assert "authorization_url" not in payload.get("data", {})
        assert payload["data"]["oauth_redirect_path"].startswith("/api/etrade/oauth-redirect")
    finally:
        server.shutdown()
        server.server_close()
