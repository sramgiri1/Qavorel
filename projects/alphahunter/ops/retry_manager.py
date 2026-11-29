"""Simple bounded retry helper for AlphaHunter operations."""

from __future__ import annotations

import time
from typing import Any, Callable

from .ops_types import RetryResult


def run_with_retry(action: Callable[[], Any], config: dict[str, Any], *, should_retry: Callable[[Any], bool] | None = None, sleep_fn: Callable[[float], None] | None = None) -> tuple[Any, RetryResult]:
    retry_config = config.get("retry", {})
    max_attempts = int(retry_config.get("max_attempts", 2)) if retry_config.get("enabled", True) else 1
    delay = float(retry_config.get("retry_delay_seconds", 60))
    should_retry = should_retry or (lambda result: not bool(result))
    sleep_fn = sleep_fn or time.sleep
    attempts = 0
    last_result: Any = None
    errors: list[str] = []
    for attempt in range(1, max_attempts + 1):
        attempts = attempt
        try:
            last_result = action()
        except Exception as exc:
            last_result = None
            errors.append(f"{type(exc).__name__}: {exc}")
        if not should_retry(last_result):
            return last_result, RetryResult(status="recovered" if attempt > 1 else "not_needed", attempts=attempts, recovered=attempt > 1, errors=errors)
        if attempt < max_attempts:
            sleep_fn(delay)
    return last_result, RetryResult(status="failed", attempts=attempts, recovered=False, errors=errors or ["retry attempts exhausted"])
