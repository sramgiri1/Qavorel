"""Deduplicate recent news stories without heavyweight dependencies."""

from __future__ import annotations

import hashlib
import re
from typing import Iterable

from .news_types import NormalizedNewsItem


def deduplicate_news(items: Iterable[NormalizedNewsItem]) -> list[NormalizedNewsItem]:
    seen: dict[str, str] = {}
    unique: list[NormalizedNewsItem] = []
    for item in items:
        keys = _dedup_keys(item)
        group = next((seen[key] for key in keys if key in seen), None)
        if group:
            item.duplicate_group_id = group
            item.warnings.append("duplicate_story")
            continue
        group = _group_id(keys[0] if keys else item.news_id)
        item.duplicate_group_id = group
        for key in keys:
            seen[key] = group
        unique.append(item)
    return unique


def normalized_title(title: str) -> str:
    text = re.sub(r"[^a-z0-9 ]+", " ", str(title).lower())
    return re.sub(r"\s+", " ", text).strip()


def _dedup_keys(item: NormalizedNewsItem) -> list[str]:
    keys = []
    if item.url:
        keys.append(f"url:{item.url.lower().strip()}")
    title = normalized_title(item.title)
    if title:
        keys.append(f"title:{title}")
        keys.append(f"title80:{title[:80]}")
        if item.published_at:
            keys.append(f"ticker-date-title:{item.ticker}:{item.published_at[:10]}:{title}")
    return keys or [f"id:{item.news_id}"]


def _group_id(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]

