from __future__ import annotations

import threading
import urllib.error
import urllib.request

from projects.alphahunter.broker.etrade.etrade_oauth_callback_server import wait_for_oauth_verifier


def _get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def test_oauth_callback_requires_matching_one_time_flow_id():
    port = 18765
    flow_id = "flow-wave3-test"
    holder: dict[str, object] = {}

    def _run():
        holder["result"] = wait_for_oauth_verifier(port=port, timeout_seconds=8, flow_id=flow_id)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    missing_status, _ = _wait_get(f"http://127.0.0.1:{port}/callback?oauth_verifier=ABCDE")
    mismatch_status, _ = _get(f"http://127.0.0.1:{port}/callback?flow_id=other&oauth_verifier=ABCDE")
    ok_status, _ = _get(f"http://127.0.0.1:{port}/callback?flow_id={flow_id}&oauth_verifier=ABCDE")
    replay_status, _ = _get(f"http://127.0.0.1:{port}/callback?flow_id={flow_id}&oauth_verifier=ABCDE")
    thread.join(timeout=10)
    result = holder["result"]
    assert missing_status == 400
    assert mismatch_status == 403
    assert ok_status == 200
    assert replay_status == 409
    assert result["status"] == "captured"
    assert result["verifier"] == "ABCDE"
    assert result["consumed"] is True
    assert result.get("replay_rejected") is True


def _wait_get(url: str) -> tuple[int, str]:
    last_error = None
    for _ in range(20):
        try:
            return _get(url)
        except Exception as exc:  # server may not be bound yet
            last_error = exc
            threading.Event().wait(0.1)
    raise AssertionError(f"callback server did not start: {last_error}")
