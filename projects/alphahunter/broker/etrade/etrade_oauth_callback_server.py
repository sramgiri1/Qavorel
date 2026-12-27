"""Optional localhost OAuth verifier callback helper for E*TRADE."""

from __future__ import annotations

import argparse
import html
import secrets
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit


def new_oauth_flow_id() -> str:
    return f"etrade-cb-{secrets.token_urlsafe(18)}"


def wait_for_oauth_verifier(
    *,
    port: int = 8765,
    timeout_seconds: int = 180,
    flow_id: str | None = None,
) -> dict[str, Any]:
    expected_flow_id = str(flow_id or new_oauth_flow_id())
    result: dict[str, Any] = {
        "status": "timeout",
        "verifier": None,
        "port": port,
        "flow_id": expected_flow_id,
        "errors": [],
        "consumed": False,
    }
    event = threading.Event()
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - stdlib hook
            query = parse_qs(urlsplit(self.path).query)
            callback_flow_id = (query.get("flow_id") or query.get("state") or [None])[0]
            verifier = (query.get("oauth_verifier") or query.get("verifier") or [None])[0]
            status_code = 200
            with lock:
                if result.get("consumed"):
                    result["replay_rejected"] = True
                    result.setdefault("errors", []).append("OAuth callback flow_id was already consumed.")
                    body = b"Qavorel rejected a replayed E*TRADE callback."
                    status_code = 409
                elif not callback_flow_id:
                    result.update({"status": "missing_flow_id", "errors": ["OAuth callback is missing flow_id."]})
                    body = b"Qavorel callback rejected: missing flow_id."
                    status_code = 400
                elif str(callback_flow_id) != expected_flow_id:
                    result.update({"status": "mismatched_flow_id", "errors": ["OAuth callback flow_id did not match the active login."]})
                    body = b"Qavorel callback rejected: flow_id mismatch."
                    status_code = 403
                elif verifier:
                    result.update({"status": "captured", "verifier": verifier, "consumed": True, "errors": []})
                    body = b"Qavorel captured the E*TRADE verifier. You can close this window."
                    event.set()
                    # Keep serving until timeout so a replayed callback can be rejected.
                else:
                    result.update({"status": "missing_verifier", "errors": ["OAuth callback received no oauth_verifier parameter."]})
                    body = b"Qavorel callback received no oauth_verifier parameter."
                    status_code = 400
            self.send_response(status_code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", int(port)), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        event.wait(timeout=max(1, int(timeout_seconds)))
        # Give a concurrent replay a brief window to be rejected while the flow is still bound.
        if result.get("consumed"):
            threading.Event().wait(0.3)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel E*TRADE localhost OAuth callback helper")
    parser.add_argument("--callback-port", type=int, default=8765)
    parser.add_argument("--timeout-seconds", type=int, default=180)
    parser.add_argument("--flow-id")
    args = parser.parse_args(argv)
    result = wait_for_oauth_verifier(port=args.callback_port, timeout_seconds=args.timeout_seconds, flow_id=args.flow_id)
    print(f"Callback status: {html.escape(str(result.get('status')))}")
    print(f"Flow id: {html.escape(str(result.get('flow_id') or ''))}")
    return 0 if result.get("status") == "captured" else 2


if __name__ == "__main__":
    raise SystemExit(main())
