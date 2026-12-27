"""Signed HTTP transport for native E*TRADE calls."""

from __future__ import annotations

import json
import random
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from projects.alphahunter.broker.broker_errors import BrokerAuthError, BrokerHTTPError
from projects.alphahunter.broker.broker_redaction import redact

from .etrade_config import base_url, credentials_from_env
from .etrade_oauth import build_authorization_header
from .etrade_types import ETradeResponse, OAuthToken

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
IDEMPOTENT_METHODS = {"GET", "HEAD"}


class ETradeHttpClient:
    def __init__(
        self,
        config: dict[str, Any],
        token: OAuthToken | None = None,
        opener: Any | None = None,
        *,
        sleeper: Any | None = None,
        rng: random.Random | None = None,
    ):
        self.config = config
        self.token = token
        self.opener = opener
        self.sleeper = sleeper or time.sleep
        self.rng = rng or random.Random()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | str | bytes | None = None,
        token: OAuthToken | None = None,
        extra_oauth_params: dict[str, Any] | None = None,
        retry: bool | None = None,
    ) -> ETradeResponse:
        verb = method.upper()
        allow_retry = bool(retry) if retry is not None else verb in IDEMPOTENT_METHODS
        attempts = int(self.config.get("http_max_attempts", 4) or 4) if allow_retry else 1
        last_error: Exception | None = None
        for attempt in range(1, max(1, attempts) + 1):
            try:
                return self._send(verb, path, params=params, body=body, token=token, extra_oauth_params=extra_oauth_params)
            except BrokerHTTPError as exc:
                last_error = exc
                if not allow_retry or not _retryable(exc) or attempt >= attempts:
                    raise
                self.sleeper(_backoff_seconds(attempt, self.config, self.rng, retry_after=_retry_after(exc)))
            except (URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if not allow_retry or attempt >= attempts:
                    raise BrokerHTTPError(f"E*TRADE transport error: {exc}") from exc
                self.sleeper(_backoff_seconds(attempt, self.config, self.rng))
        raise BrokerHTTPError(f"E*TRADE request failed after retries: {last_error}")

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None,
        body: dict[str, Any] | str | bytes | None,
        token: OAuthToken | None,
        extra_oauth_params: dict[str, Any] | None,
    ) -> ETradeResponse:
        creds = credentials_from_env(str(self.config.get("environment") or "sandbox"))
        consumer_key = creds.get("consumer_key")
        consumer_secret = creds.get("consumer_secret")
        if not consumer_key or not consumer_secret:
            raise BrokerAuthError("E*TRADE consumer key/secret are not configured.")
        active_token = token or self.token
        url = self._url(path, params)
        request_params = params or {}
        auth = build_authorization_header(
            method,
            url,
            consumer_key=consumer_key,
            consumer_secret=consumer_secret,
            token=active_token.token if active_token else None,
            token_secret=active_token.token_secret if active_token else "",
            request_params=request_params,
            extra_oauth_params=extra_oauth_params,
        )
        headers = {"Authorization": auth, "Accept": "application/json"}
        data = None
        if body is not None:
            if isinstance(body, bytes):
                data = body
            elif isinstance(body, str):
                data = body.encode("utf-8")
            else:
                data = json.dumps(body).encode("utf-8")
                headers["Content-Type"] = "application/json"
        request = Request(url, data=data, method=method.upper(), headers=headers)
        try:
            response = self.opener(request) if self.opener else urlopen(request, timeout=20)
            text = response.read().decode("utf-8", errors="replace")
            return ETradeResponse(status_code=getattr(response, "status", 200), data=_parse_body(text), text=text, headers=dict(getattr(response, "headers", {})), url=url)
        except HTTPError as exc:
            text = exc.read().decode("utf-8", errors="replace")
            error = BrokerHTTPError(f"E*TRADE HTTP {exc.code}: {redact(text)}")
            error.status_code = int(exc.code)
            error.headers = dict(getattr(exc, "headers", {}) or {})
            raise error from exc

    def _url(self, path: str, params: dict[str, Any] | None = None) -> str:
        url = f"{base_url(self.config)}{path if path.startswith('/') else '/' + path}"
        clean = {key: value for key, value in (params or {}).items() if value is not None}
        if clean:
            url += f"?{urlencode(clean)}"
        return url


def _parse_body(text: str) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _retryable(error: BrokerHTTPError) -> bool:
    status = getattr(error, "status_code", None)
    if status in RETRYABLE_STATUS:
        return True
    message = str(error)
    return any(f"HTTP {code}" in message for code in RETRYABLE_STATUS)


def _retry_after(error: BrokerHTTPError) -> float | None:
    headers = getattr(error, "headers", {}) or {}
    value = headers.get("Retry-After") or headers.get("retry-after")
    try:
        return float(value) if value not in {None, ""} else None
    except (TypeError, ValueError):
        return None


def _backoff_seconds(attempt: int, config: dict[str, Any], rng: random.Random, retry_after: float | None = None) -> float:
    if retry_after is not None:
        return max(0.0, float(retry_after))
    base = float(config.get("http_backoff_base_seconds", 0.25) or 0.25)
    cap = float(config.get("http_backoff_max_seconds", 4.0) or 4.0)
    delay = min(cap, base * (2 ** (attempt - 1)))
    jitter = rng.uniform(0, delay * 0.25)
    return delay + jitter
