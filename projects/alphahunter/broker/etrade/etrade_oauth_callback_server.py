"""Optional localhost OAuth verifier callback helper for E*TRADE."""

from __future__ import annotations

import argparse
import html
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit


def wait_for_oauth_verifier(*, port: int = 8765, timeout_seconds: int = 180) -> dict[str, Any]:
    result: dict[str, Any] = {"status": "timeout", "verifier": None, "port": port, "errors": []}
    event = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - stdlib hook
            query = parse_qs(urlsplit(self.path).query)
            verifier = (query.get("oauth_verifier") or query.get("verifier") or [None])[0]
            if verifier:
                result.update({"status": "captured", "verifier": verifier})
                body = b"Qavorel captured the E*TRADE verifier. You can close this window."
            else:
                result.update({"status": "missing_verifier"})
                body = b"Qavorel callback received no oauth_verifier parameter."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            event.set()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", int(port)), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        event.wait(timeout=max(1, int(timeout_seconds)))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Qavorel E*TRADE localhost OAuth callback helper")
    parser.add_argument("--callback-port", type=int, default=8765)
    parser.add_argument("--timeout-seconds", type=int, default=180)
    args = parser.parse_args(argv)
    result = wait_for_oauth_verifier(port=args.callback_port, timeout_seconds=args.timeout_seconds)
    print(f"Callback status: {html.escape(str(result.get('status')))}")
    return 0 if result.get("status") == "captured" else 2


if __name__ == "__main__":
    raise SystemExit(main())
