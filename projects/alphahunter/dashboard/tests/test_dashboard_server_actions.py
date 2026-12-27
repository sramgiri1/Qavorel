from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_server import create_dashboard_server


def _serve(tmp_path: Path, *, actions_enabled: bool = True):
    root = tmp_path / "output"
    (root / "dashboard").mkdir(parents=True)
    (root / "dashboard" / "latest_dashboard.html").write_text("<!doctype html><title>Qavorel Dashboard</title>", encoding="utf-8")
    server = create_dashboard_server(port=0, output_root=root, actions_enabled=actions_enabled, session_token="TOKEN", action_dry_run=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def test_action_server_starts_on_localhost(tmp_path: Path) -> None:
    server = _serve(tmp_path)
    try:
        host, _ = server.server_address
        assert host == "127.0.0.1"
    finally:
        server.shutdown()
        server.server_close()


def test_action_server_rejects_get_mutation(tmp_path: Path) -> None:
    server = _serve(tmp_path)
    try:
        _, port = server.server_address
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/actions?action=run_research", timeout=3)
            assert False, "GET mutation route should be rejected"
        except urllib.error.HTTPError as exc:
            assert exc.code == 405
    finally:
        server.shutdown()
        server.server_close()


def test_action_server_rejects_missing_token(tmp_path: Path) -> None:
    server = _serve(tmp_path)
    try:
        _, port = server.server_address
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/actions", data=b'{"action_type":"run_research","payload":{}}', method="POST", headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=3)
            assert False, "missing token should be rejected"
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
    finally:
        server.shutdown()
        server.server_close()


def test_action_server_rejects_unknown_action(tmp_path: Path) -> None:
    server = _serve(tmp_path)
    try:
        _, port = server.server_address
        body = json.dumps({"token": "TOKEN", "action_type": "unknown_action", "payload": {}}).encode("utf-8")
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/actions", data=body, method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        action_id = payload["action_id"]
        status = {}
        for _ in range(20):
            status_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/actions/{action_id}/status",
                headers={"Authorization": "Bearer TOKEN"},
            )
            with urllib.request.urlopen(status_req, timeout=3) as response:
                status = json.loads(response.read().decode("utf-8"))
            if status.get("status") in {"failed", "blocked"}:
                break
            time.sleep(0.05)
        assert status["status"] == "failed"
        assert status["errors"]
    finally:
        server.shutdown()
        server.server_close()
