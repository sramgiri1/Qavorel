from __future__ import annotations

import threading
import urllib.error
import urllib.request
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_server import create_dashboard_server


def test_localhost_viewer_binds_and_serves_dashboard(tmp_path: Path) -> None:
    root = tmp_path / "output"
    dashboard = root / "dashboard"
    dashboard.mkdir(parents=True)
    (dashboard / "latest_dashboard.html").write_text("<!doctype html><title>Qavorel Dashboard</title>", encoding="utf-8")

    server = create_dashboard_server(port=0, output_root=root)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        assert host == "127.0.0.1"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/dashboard/latest_dashboard.html", timeout=3) as response:
            assert response.status == 200
            assert b"Qavorel Dashboard" in response.read()
    finally:
        server.shutdown()
        server.server_close()


def test_localhost_viewer_has_no_mutating_post_endpoint(tmp_path: Path) -> None:
    root = tmp_path / "output"
    (root / "dashboard").mkdir(parents=True)
    (root / "dashboard" / "latest_dashboard.html").write_text("Qavorel Dashboard", encoding="utf-8")

    server = create_dashboard_server(port=0, output_root=root)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        _, port = server.server_address
        req = urllib.request.Request(f"http://127.0.0.1:{port}/dashboard/latest_dashboard.html", data=b"{}", method="POST")
        try:
            urllib.request.urlopen(req, timeout=3)
            assert False, "POST should be rejected"
        except urllib.error.HTTPError as exc:
            assert exc.code == 405
    finally:
        server.shutdown()
        server.server_close()
