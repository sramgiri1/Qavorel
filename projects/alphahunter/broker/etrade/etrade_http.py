"""Signed HTTP transport for native E*TRADE calls."""

from __future__ import annotations

import json
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from projects.alphahunter.broker.broker_errors import BrokerAuthError, BrokerHTTPError
from projects.alphahunter.broker.broker_redaction import redact

from .etrade_config import base_url, credentials_from_env
from .etrade_oauth import build_authorization_header
from .etrade_types import ETradeResponse, OAuthToken


class ETradeHttpClient:
    def __init__(self, config: dict[str, Any], token: OAuthToken | None = None, opener: Any | None = None):
        self.config = config
        self.token = token
        self.opener = opener

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | str | bytes | None = None,
        token: OAuthToken | None = None,
        extra_oauth_params: dict[str, Any] | None = None,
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
            raise BrokerHTTPError(f"E*TRADE HTTP {exc.code}: {redact(text)}") from exc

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
