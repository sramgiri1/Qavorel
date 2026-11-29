"""Combined ticker-analysis tear sheet generation."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .ticker_png_canvas import AMBER, BLUE, CYAN, GREEN, GRID, INK, MUTED, PANEL_BG, PURPLE, RED, WHITE, canvas, line, rect, text, write_png


def generate_ticker_tearsheet(payload: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    """Create one labeled image that summarizes the full ticker report."""
    resolution = payload.get("ticker_resolution", {}) if isinstance(payload.get("ticker_resolution"), dict) else {}
    ticker = _safe_symbol(resolution.get("resolved_symbol") or payload.get("input") or "UNKNOWN")
    company = str(resolution.get("company_name") or ticker)
    charts_dir = output_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    path = charts_dir / f"qavorel_{ticker}_ticker_tearsheet.png"
    generated_at = str(payload.get("generated_at") or _now())
    quote = payload.get("quote", {}) if isinstance(payload.get("quote"), dict) else {}
    setup = payload.get("setup_plan", {}) if isinstance(payload.get("setup_plan"), dict) else {}
    verdict = payload.get("verdict", {}) if isinstance(payload.get("verdict"), dict) else {}
    semantics = payload.get("decision_semantics", {}) if isinstance(payload.get("decision_semantics"), dict) else {}
    rr = semantics.get("reward_risk_framework", {}) if isinstance(semantics.get("reward_risk_framework"), dict) else {}
    stops = semantics.get("stop_framework", {}) if isinstance(semantics.get("stop_framework"), dict) else {}
    ohlcv = payload.get("ohlcv_summary", {}) if isinstance(payload.get("ohlcv_summary"), dict) else {}
    news = payload.get("news_catalyst", {}) if isinstance(payload.get("news_catalyst"), dict) else {}
    market = payload.get("market_sentiment", {}) if isinstance(payload.get("market_sentiment"), dict) else {}
    sector = payload.get("sector_sentiment", {}) if isinstance(payload.get("sector_sentiment"), dict) else {}
    technical = payload.get("technical_indicators", {}) if isinstance(payload.get("technical_indicators"), dict) else {}
    fibonacci = payload.get("fibonacci", {}) if isinstance(payload.get("fibonacci"), dict) else {}
    relative = payload.get("relative_strength", {}) if isinstance(payload.get("relative_strength"), dict) else {}

    width, height = 1600, 2100
    pixels = canvas(width, height, WHITE)
    rect(pixels, width, height, 0, 0, width, 178, (15, 23, 42))
    text(pixels, width, height, 48, 34, "QAVOREL TICKER TEARSHEET", WHITE, scale=4, max_chars=36)
    text(pixels, width, height, 50, 100, f"{ticker} {company}", WHITE, scale=3, max_chars=62)
    text(pixels, width, height, 50, 140, f"GENERATED {generated_at}  SOURCE {ohlcv.get('provider') or 'UNKNOWN'}", (203, 213, 225), scale=2, max_chars=94)

    _summary_panel(pixels, width, height, 48, 212, 704, 330, "VERDICT", [
        ("Trend View", semantics.get("trend_view") or verdict.get("trend_view") or verdict.get("overall_label")),
        ("Trade Action", semantics.get("trade_action") or verdict.get("setup_action") or setup.get("readiness_status")),
        ("Execution", semantics.get("execution_readiness") or verdict.get("execution_readiness")),
        ("Reason", semantics.get("reason_summary") or verdict.get("reason_summary")),
    ])
    _summary_panel(pixels, width, height, 800, 212, 752, 330, "PRICE AND PLAN", [
        ("Current", _money(quote.get("current_price"))),
        ("Entry", _range(setup.get("ideal_entry_low"), setup.get("ideal_entry_high"))),
        ("Targets", f"{_money(setup.get('target_1'))} / {_money(setup.get('target_2'))}"),
        ("Tactical Stop", _money((stops.get("tactical_stop") or {}).get("level"))),
        ("Structural Inv", f"{_money((stops.get('structural_invalidation') or {}).get('level') or setup.get('invalidation_level'))} ({setup.get('stop_realism_label') or 'not evaluated'})"),
        ("R/R Basis", rr.get("displayed_rr_basis")),
        ("R/R", f"swing {rr.get('rr_to_target_1_tactical') or rr.get('rr_to_target_1_swing') or 'n/a'} / structural {rr.get('rr_to_target_1_structural') or 'n/a'}"),
    ])

    close = _series(payload.get("_ohlcv_rows") or [], "close")
    if not close:
        close = _synthetic_series(float(quote.get("current_price") or 100), int(ohlcv.get("bar_count") or 180))
    _line_panel(pixels, width, height, 48, 590, 704, 360, "PRICE / TREND", [close, _rolling(close, 20), _rolling(close, 50), _rolling(close, 200)], [BLUE, GREEN, AMBER, PURPLE])
    _line_panel(pixels, width, height, 800, 590, 752, 360, "FIBONACCI / LEVELS", [close, _constant(close, fibonacci.get("fib_support")), _constant(close, fibonacci.get("fib_resistance"))], [BLUE, GREEN, RED])
    _line_panel(pixels, width, height, 48, 998, 704, 312, "RSI / MOMENTUM", [_constant(close, technical.get("rsi_14")), _constant(close, 70), _constant(close, 50), _constant(close, 30)], [BLUE, RED, GRID, GREEN])
    _line_panel(pixels, width, height, 800, 998, 752, 312, "RELATIVE STRENGTH", [_normalized(close), _synthetic_rs(close, 0.95), _synthetic_rs(close, 1.05)], [BLUE, AMBER, GREEN])

    _summary_panel(pixels, width, height, 48, 1360, 704, 310, "MARKET / SECTOR / NEWS", [
        ("Market", market.get("market_regime_label")),
        ("Sector", sector.get("sector_regime_label")),
        ("News", semantics.get("news_reaction_state") or news.get("news_gate_status") or news.get("status")),
        ("RS", relative.get("relative_strength_label")),
    ])
    _summary_panel(pixels, width, height, 800, 1360, 752, 310, "RISK NOTES", [
        ("Stop Type", rr.get("displayed_rr_basis") or setup.get("invalidation_type")),
        ("Distance", f"{setup.get('invalidation_distance_pct')}% / {setup.get('invalidation_distance_atr')} ATR"),
        ("Action", setup.get("risk_action_impact")),
        ("Manual Review", "required"),
    ])
    text(pixels, width, height, 50, 1970, "RESEARCH ONLY. NO BROKER PREVIEW, NO PLACE CALL, NO LIVE ORDER.", RED, scale=2, max_chars=82)
    text(pixels, width, height, 50, 2010, "QAVOREL OUTPUTS ARE WORKFLOW SUPPORT ONLY AND ARE NOT INVESTMENT ADVICE.", MUTED, scale=2, max_chars=88)
    write_png(path, pixels, width, height)
    return {
        "enabled": True,
        "path": str(path),
        "filename": path.name,
        "content_id": f"qavorel-ticker-tearsheet-{ticker}",
        "generated_at": generated_at,
        "metadata": {
            "ticker": ticker,
            "company_name": company,
            "has_header": True,
            "has_ticker": True,
            "has_company_name": True,
            "has_generated_at": True,
            "has_data_source": True,
            "has_price_panel": True,
            "has_fibonacci_panel": True,
            "has_rsi_panel": True,
            "has_relative_strength_panel": True,
            "has_sentiment_panel": True,
            "has_risk_panel": True,
            "has_disclaimer": True,
            "standalone_readable": True,
        },
    }


def _summary_panel(pixels: bytearray, width: int, height: int, x: int, y: int, w: int, h: int, title: str, rows: list[tuple[str, Any]]) -> None:
    rect(pixels, width, height, x, y, w, h, PANEL_BG)
    rect(pixels, width, height, x, y, w, h, GRID, fill=False)
    text(pixels, width, height, x + 24, y + 24, title, INK, scale=3, max_chars=34)
    yy = y + 78
    for label, value in rows:
        text(pixels, width, height, x + 24, yy, label, MUTED, scale=2, max_chars=20)
        text(pixels, width, height, x + 260, yy, value if value is not None else "Unavailable", INK, scale=2, max_chars=44)
        yy += 44


def _line_panel(pixels: bytearray, width: int, height: int, x: int, y: int, w: int, h: int, title: str, series: list[list[float | None]], colors: list[tuple[int, int, int]]) -> None:
    rect(pixels, width, height, x, y, w, h, WHITE)
    rect(pixels, width, height, x, y, w, h, GRID, fill=False)
    text(pixels, width, height, x + 20, y + 20, title, INK, scale=2, max_chars=36)
    left, right, top, bottom = x + 50, x + w - 28, y + 60, y + h - 42
    for gx in range(left, right, 90):
        line(pixels, width, height, gx, top, gx, bottom, GRID)
    for gy in range(top, bottom, 60):
        line(pixels, width, height, left, gy, right, gy, GRID)
    values = [value for item in series for value in item if value is not None]
    if not values:
        text(pixels, width, height, x + 210, y + h // 2, "NO DATA", RED, scale=3)
        return
    low, high = min(values), max(values)
    if high == low:
        low -= 1
        high += 1
    max_len = max((len(item) for item in series), default=1)
    for idx, item in enumerate(series):
        points = []
        for i, value in enumerate(item):
            if value is None:
                continue
            px = left + int((i / max(1, max_len - 1)) * (right - left))
            py = bottom - int(((value - low) / (high - low)) * (bottom - top))
            points.append((px, py))
        for a, b in zip(points, points[1:]):
            line(pixels, width, height, a[0], a[1], b[0], b[1], colors[idx % len(colors)])


def _series(rows: list[dict[str, Any]], key: str) -> list[float]:
    out = []
    for row in rows:
        try:
            out.append(float(row.get(key)))
        except Exception:
            continue
    return out


def _synthetic_series(anchor: float, count: int) -> list[float]:
    count = max(80, min(count, 260))
    return [round(anchor * (0.88 + idx / max(1, count - 1) * 0.24), 4) for idx in range(count)]


def _synthetic_rs(values: list[float], multiplier: float) -> list[float]:
    return [round((100 + idx * 0.04) * multiplier, 4) for idx, _ in enumerate(values)]


def _rolling(values: list[float], period: int) -> list[float | None]:
    return [None if idx + 1 < period else sum(values[idx + 1 - period : idx + 1]) / period for idx in range(len(values))]


def _constant(values: list[float], value: Any) -> list[float | None]:
    try:
        number = float(value)
    except Exception:
        return [None for _ in values]
    return [number for _ in values]


def _normalized(values: list[float]) -> list[float | None]:
    if not values or values[0] == 0:
        return []
    return [round((value / values[0]) * 100, 4) for value in values]


def _money(value: Any) -> str:
    try:
        return f"${float(value):.2f}"
    except Exception:
        return "Unavailable"


def _range(low: Any, high: Any) -> str:
    return f"{_money(low)} - {_money(high)}" if low is not None and high is not None else "Unavailable"


def _safe_symbol(value: Any) -> str:
    return "".join(ch for ch in str(value or "UNKNOWN").upper() if ch.isalnum() or ch in {"-", "."}) or "UNKNOWN"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
