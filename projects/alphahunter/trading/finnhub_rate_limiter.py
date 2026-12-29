"""Process-wide Finnhub free-tier rate limiter.

Finnhub's free tier is about 60 calls per minute. This limiter keeps news and
quote traffic under 55 calls per rolling 60 seconds so paper trading, research
news, and mark-to-market quotes share one budget.
"""

from __future__ import annotations

import threading
import time
from collections import deque

DEFAULT_MAX_CALLS = 55
DEFAULT_WINDOW_SECONDS = 60.0


class FinnhubRateLimiter:
    def __init__(self, *, max_calls: int = DEFAULT_MAX_CALLS, window_seconds: float = DEFAULT_WINDOW_SECONDS) -> None:
        self.max_calls = max(1, int(max_calls))
        self.window_seconds = float(window_seconds)
        self._times: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            wait_for = 0.0
            with self._lock:
                now = time.monotonic()
                while self._times and now - self._times[0] >= self.window_seconds:
                    self._times.popleft()
                if len(self._times) < self.max_calls:
                    self._times.append(now)
                    return
                wait_for = self.window_seconds - (now - self._times[0])
            time.sleep(max(wait_for, 0.01))

    def reset(self) -> None:
        with self._lock:
            self._times.clear()


_LIMITER = FinnhubRateLimiter()


def acquire_finnhub_slot() -> None:
    _LIMITER.acquire()


def reset_finnhub_rate_limiter() -> None:
    _LIMITER.reset()
