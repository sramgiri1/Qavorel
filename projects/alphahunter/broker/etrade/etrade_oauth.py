"""Native OAuth 1.0a signing for E*TRADE."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

OAUTH_VERSION = "1.0"
SIGNATURE_METHOD = "HMAC-SHA1"


def percent_encode(value: Any) -> str:
    return quote(str(value), safe="~-._")


def _base_url(url: str) -> str:
    parsed = urlsplit(url)
    scheme = parsed.scheme.lower()
    host = parsed.netloc.lower()
    return urlunsplit((scheme, host, parsed.path or "/", "", ""))


def normalize_params(params: dict[str, Any] | list[tuple[str, Any]]) -> str:
    items = params.items() if isinstance(params, dict) else params
    encoded: list[tuple[str, str]] = []
    for key, value in items:
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            for part in value:
                encoded.append((percent_encode(key), percent_encode(part)))
        else:
            encoded.append((percent_encode(key), percent_encode(value)))
    encoded.sort()
    return "&".join(f"{key}={value}" for key, value in encoded)


def signature_base_string(method: str, url: str, params: dict[str, Any] | list[tuple[str, Any]]) -> str:
    return "&".join(
        [
            percent_encode(method.upper()),
            percent_encode(_base_url(url)),
            percent_encode(normalize_params(params)),
        ]
    )


def signing_key(consumer_secret: str, token_secret: str = "") -> str:
    return f"{percent_encode(consumer_secret)}&{percent_encode(token_secret or '')}"


def sign_hmac_sha1(base_string: str, consumer_secret: str, token_secret: str = "") -> str:
    digest = hmac.new(signing_key(consumer_secret, token_secret).encode("utf-8"), base_string.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def build_oauth_params(
    consumer_key: str,
    *,
    token: str | None = None,
    nonce: str | None = None,
    timestamp: int | str | None = None,
    callback: str | None = None,
    verifier: str | None = None,
) -> dict[str, str]:
    params = {
        "oauth_consumer_key": consumer_key,
        "oauth_nonce": nonce or secrets.token_urlsafe(18),
        "oauth_signature_method": SIGNATURE_METHOD,
        "oauth_timestamp": str(timestamp or int(time.time())),
        "oauth_version": OAUTH_VERSION,
    }
    if token:
        params["oauth_token"] = token
    if callback:
        params["oauth_callback"] = callback
    if verifier:
        params["oauth_verifier"] = verifier
    return params


def build_authorization_header(
    method: str,
    url: str,
    *,
    consumer_key: str,
    consumer_secret: str,
    token: str | None = None,
    token_secret: str = "",
    request_params: dict[str, Any] | None = None,
    extra_oauth_params: dict[str, Any] | None = None,
    nonce: str | None = None,
    timestamp: int | str | None = None,
) -> str:
    oauth_params = build_oauth_params(consumer_key, token=token, nonce=nonce, timestamp=timestamp)
    if extra_oauth_params:
        oauth_params.update({str(k): str(v) for k, v in extra_oauth_params.items() if v is not None})
    parsed_query = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))
    signing_params = {**parsed_query, **(request_params or {}), **oauth_params}
    base = signature_base_string(method, url, signing_params)
    oauth_params["oauth_signature"] = sign_hmac_sha1(base, consumer_secret, token_secret)
    header_values = ", ".join(f'{percent_encode(key)}="{percent_encode(value)}"' for key, value in sorted(oauth_params.items()))
    return f"OAuth {header_values}"


def signed_query_string(params: dict[str, Any]) -> str:
    return urlencode({key: value for key, value in params.items() if value is not None})

