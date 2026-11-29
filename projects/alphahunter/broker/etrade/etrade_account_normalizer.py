"""Normalize E*TRADE account-list responses without redaction."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

ACCOUNT_ID_KEY_NAMES = {
    "accountidkey",
    "account_id_key",
    "account_idkey",
    "accountkey",
}

ACCOUNT_ID_NAMES = {
    "accountid",
    "account_id",
    "accountnumber",
    "account_number",
}

FIELD_ALIASES = {
    "account_mode": ("accountMode", "account_mode", "accountmode"),
    "account_type": ("accountType", "account_type", "accounttype"),
    "account_name": ("accountName", "account_name", "accountname"),
    "account_desc": ("accountDesc", "account_desc", "accountdesc", "accountDescription"),
    "institution_type": ("institutionType", "institution_type", "institutiontype"),
    "account_status": ("accountStatus", "account_status", "accountstatus", "status"),
}


def normalize_accounts_response(
    response: Any,
    *,
    environment: str = "sandbox",
    source_endpoint: str = "/v1/accounts/list",
    response_format: str | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Return a secure normalized account payload with real accountIdKey values."""

    fmt, parsed = parse_accounts_payload(response, response_format=response_format)
    account_objects = find_account_objects(parsed)
    accounts = [_normalize_account(account, index) for index, account in enumerate(account_objects)]
    warnings: list[str] = []
    if not accounts:
        warnings.append("No account objects were found in the E*TRADE account-list response.")
    key_count = sum(1 for account in accounts if account.get("account_id_key"))
    if key_count == 0 and accounts:
        warnings.append("Account objects were found, but no accountIdKey field was present.")
    return {
        "generated_at": generated_at or _utc_now(),
        "broker": "etrade",
        "environment": environment,
        "source_endpoint": source_endpoint,
        "response_format": fmt,
        "accounts": accounts,
        "account_id_key_count": key_count,
        "errors": [],
        "warnings": warnings,
    }


def parse_accounts_payload(response: Any, *, response_format: str | None = None) -> tuple[str, Any]:
    if isinstance(response, (dict, list)):
        return "json", response
    text = "" if response is None else str(response).strip()
    fmt = (response_format or "").lower()
    if fmt == "xml" or text.startswith("<"):
        try:
            return "xml", ET.fromstring(text)
        except ET.ParseError:
            return "text", text
    try:
        return "json", json.loads(text)
    except json.JSONDecodeError:
        return "text", text


def find_account_objects(parsed: Any) -> list[dict[str, Any]]:
    if isinstance(parsed, ET.Element):
        return _xml_account_objects(parsed)
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    if not isinstance(parsed, dict):
        return []

    candidates: list[Any] = []
    for path in (
        ("AccountListResponse", "Accounts", "Account"),
        ("AccountListResponse", "Accounts", 0, "Account"),
        ("Accounts", "Account"),
        ("accounts", "account"),
        ("accounts", "Account"),
        ("Account",),
        ("account",),
    ):
        value = _get_path(parsed, path)
        if value is not None:
            candidates.extend(_as_account_list(value))

    if not candidates:
        candidates.extend(_recursive_account_dicts(parsed))

    seen: set[int] = set()
    accounts: list[dict[str, Any]] = []
    for item in candidates:
        if isinstance(item, dict) and id(item) not in seen:
            seen.add(id(item))
            accounts.append(item)
    return accounts


def _normalize_account(account: dict[str, Any], index: int) -> dict[str, Any]:
    return {
        "account_index": index,
        "account_id": _first_by_alias(account, ACCOUNT_ID_NAMES),
        "account_id_key": _first_by_alias(account, ACCOUNT_ID_KEY_NAMES),
        "account_mode": _first(account, FIELD_ALIASES["account_mode"]),
        "account_type": _first(account, FIELD_ALIASES["account_type"]),
        "account_name": _first(account, FIELD_ALIASES["account_name"]),
        "account_desc": _first(account, FIELD_ALIASES["account_desc"]),
        "institution_type": _first(account, FIELD_ALIASES["institution_type"]),
        "account_status": _first(account, FIELD_ALIASES["account_status"]),
    }


def _xml_account_objects(root: ET.Element) -> list[dict[str, Any]]:
    account_elements = [element for element in root.iter() if _local_name(element.tag).lower() == "account"]
    if not account_elements and _element_has_account_fields(root):
        account_elements = [root]
    return [_xml_element_to_dict(element) for element in account_elements]


def _xml_element_to_dict(element: ET.Element) -> dict[str, Any]:
    payload: dict[str, Any] = dict(element.attrib)
    for child in list(element):
        key = _local_name(child.tag)
        if list(child):
            payload[key] = _xml_element_to_dict(child)
        else:
            payload[key] = (child.text or "").strip()
    return payload


def _element_has_account_fields(element: ET.Element) -> bool:
    names = {_local_name(child.tag).lower() for child in element.iter()}
    return bool(names & ACCOUNT_ID_KEY_NAMES)


def _recursive_account_dicts(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        normalized_keys = {_normalize_key(key) for key in value}
        if normalized_keys & ACCOUNT_ID_KEY_NAMES or normalized_keys & ACCOUNT_ID_NAMES:
            found.append(value)
        for child in value.values():
            found.extend(_recursive_account_dicts(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_recursive_account_dicts(child))
    return found


def _get_path(payload: Any, path: tuple[Any, ...]) -> Any:
    current = payload
    for part in path:
        if isinstance(part, int):
            if isinstance(current, list) and len(current) > part:
                current = current[part]
            else:
                return None
        elif isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _as_account_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return [value]


def _first_by_alias(payload: dict[str, Any], normalized_aliases: set[str]) -> str | None:
    for key, value in payload.items():
        if _normalize_key(key) in normalized_aliases and value not in {None, ""}:
            return str(value)
    return None


def _first(payload: dict[str, Any], aliases: tuple[str, ...]) -> str | None:
    normalized = {_normalize_key(alias) for alias in aliases}
    return _first_by_alias(payload, normalized)


def _normalize_key(key: Any) -> str:
    return str(key).replace("-", "_").replace(" ", "_").lower()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
