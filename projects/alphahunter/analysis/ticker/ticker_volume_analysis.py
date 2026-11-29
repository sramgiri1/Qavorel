"""Volume analysis for ticker reports."""

from __future__ import annotations

from typing import Any


def analyze_volume(rows: list[dict[str, Any]], technical: dict[str, Any]) -> dict[str, Any]:
    volumes = [float(row.get("volume") or 0) for row in rows if row.get("volume") is not None]
    closes = [float(row.get("close") or 0) for row in rows if row.get("close") is not None]
    if not volumes:
        return {"status": "unavailable", "volume_confirmation_label": "volume unavailable"}
    current = volumes[-1]
    avg20 = technical.get("volume_average_20")
    avg50 = technical.get("volume_average_50")
    rel = round(current / avg20, 2) if avg20 else None
    up_volume = 0.0
    down_volume = 0.0
    for idx in range(1, min(len(closes), len(volumes))):
        if closes[idx] >= closes[idx - 1]:
            up_volume += volumes[idx]
        else:
            down_volume += volumes[idx]
    label = "volume expansion" if rel and rel >= 1.4 else "normal volume" if rel and rel >= 0.8 else "volume dry-up"
    return {
        "status": "available",
        "latest_volume": int(current),
        "volume_average_20": avg20,
        "volume_average_50": avg50,
        "relative_volume": rel,
        "up_volume_down_volume_ratio": round(up_volume / down_volume, 2) if down_volume else None,
        "volume_confirmation_label": label,
    }

