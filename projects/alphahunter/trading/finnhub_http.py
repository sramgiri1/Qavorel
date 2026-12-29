"""Shared Finnhub HTTP helper with rate limiting and 429 retries.

The API key must never be written to logs or exception text.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from projects.alphahunter.trading.finnhub_rate_limiter import acquire_finnhub_slot

UrlOpener = Callable[..., Any]
DEFAULT_MAX_RETRIES = 3


class FinnhubHTTPError(RuntimeError):
    def __init__(self, status_code: int | None, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def finnhub_get_json(
    url: str,
    *,
    timeout_seconds: int = 10,
    opener: UrlOpener | None = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    sleep_fn: Callable[[float], None] | None = None,
) -> Any:
    open_url = opener or urllib.request.urlopen
    sleeper = sleep_fn or time.sleep
    last_error: Exception | None = None
    attempts = max(1, int(max_retries))
    for attempt in range(attempts):
        acquire_finnhub_slot()
        try:
            with open_url(url, timeout=timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if int(getattr(exc, "code", 0) or 0) == 429 and attempt < attempts - 1:
                sleeper(float(2**attempt))
                continue
            raise FinnhubHTTPError(int(exc.code), f"HTTPError:{exc.code}") from exc
        except Exception as exc:
            last_error = exc
            raise
    if last_error:
        raise last_error
    raise FinnhubHTTPError(None, "finnhub_request_failed")


def http_status_from_exception(exc: BaseException) -> int | None:
    if isinstance(exc, FinnhubHTTPError):
        return exc.status_code
    if isinstance(exc, urllib.error.HTTPError):
        return int(exc.code)
    cause = getattr(exc, "__cause__", None)
    if isinstance(cause, urllib.error.HTTPError):
        return int(cause.code)
    return None
