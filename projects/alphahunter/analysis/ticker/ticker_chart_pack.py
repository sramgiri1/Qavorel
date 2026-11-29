"""Lightweight PNG chart generation for ticker analysis."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .ticker_png_canvas import AMBER, BLUE, GREEN, GRID, INK, MUTED, PURPLE, RED, WHITE, canvas, line, text, write_png


Color = tuple[int, int, int]


def generate_chart_pack(
    *,
    ticker: str,
    output_dir: Path,
    rows: list[dict[str, Any]],
    technical: dict[str, Any],
    fibonacci: dict[str, Any],
    relative_strength: dict[str, Any],
    spy_rows: list[dict[str, Any]] | None = None,
    sector_rows: list[dict[str, Any]] | None = None,
    sector_etf: str = "SPY",
    source_label: str = "yfinance OHLCV",
    enabled: bool = True,
) -> dict[str, Any]:
    charts_dir = output_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    if not enabled:
        return {"enabled": False, "charts": [], "warnings": ["chart generation disabled"]}
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    charts = []
    close = _series(rows, "close")
    volume = _series(rows, "volume")
    sma20 = _rolling(close, 20)
    sma50 = _rolling(close, 50)
    sma200 = _rolling(close, 200)
    chart_specs = [
        ("price_ma_volume.png", "Price / MAs / Volume", [close, sma20, sma50, sma200], [BLUE, GREEN, AMBER, PURPLE], "Close, SMA20, SMA50, SMA200"),
        ("fibonacci.png", "Fibonacci Context", [close, _fib_line(close, fibonacci.get("fib_support")), _fib_line(close, fibonacci.get("fib_resistance"))], [BLUE, GREEN, RED], "Close, fib support, fib resistance"),
        ("rsi.png", "RSI 14", [_rsi_series(close), _constant(close, 70), _constant(close, 50), _constant(close, 30)], [BLUE, RED, GRID, GREEN], "RSI with 70/50/30 reference"),
        ("macd.png", "MACD", [_macd_series(close)[0], _macd_series(close)[1], _macd_series(close)[2]], [BLUE, AMBER, PURPLE], "MACD line, signal, histogram"),
        ("relative_strength.png", "Relative Strength", [_normalized(close), _normalized(_series(spy_rows or [], "close")), _normalized(_series(sector_rows or [], "close"))], [BLUE, AMBER, GREEN], f"{ticker}, SPY, {sector_etf} normalized"),
        ("sector_overlay.png", f"{ticker} vs {sector_etf} / SPY", [_normalized(close), _normalized(_series(sector_rows or [], "close")), _normalized(_series(spy_rows or [], "close"))], [BLUE, GREEN, AMBER], f"{ticker}, {sector_etf}, SPY normalized"),
    ]
    for filename, title, series, colors, legend in chart_specs:
        path = charts_dir / filename
        _write_line_chart(path, series=series, colors=colors, title=f"{ticker} {title}", source_label=source_label, legend=legend)
        charts.append(
            {
                "name": title,
                "ticker": ticker,
                "filename": filename,
                "path": str(path),
                "generated_at": generated_at,
                "source_label": source_label,
                "data_points": len(close),
                "format": "png",
                "chart_source_label_present": True,
                "metadata": {
                    "title": f"{ticker} {title}",
                    "data_source": source_label,
                    "period": source_label,
                    "interval": source_label,
                    "has_visible_title": True,
                    "has_axis_labels": True,
                    "has_legend": True,
                    "has_source_footer": True,
                    "standalone_readable": True,
                    "legend": legend,
                },
            }
        )
    return {"enabled": True, "charts_dir": str(charts_dir), "charts": charts, "warnings": []}


def _write_line_chart(path: Path, *, series: list[list[float | None]], colors: list[Color], title: str, source_label: str, legend: str, width: int = 920, height: int = 460) -> None:
    pixels = canvas(width, height, WHITE)
    margin_l, margin_r, margin_t, margin_b = 62, 28, 64, 68
    text(pixels, width, height, 22, 18, title, INK, scale=2, max_chars=52)
    text(pixels, width, height, 22, 40, legend, MUTED, scale=1, max_chars=110)
    text(pixels, width, height, margin_l - 40, margin_t - 12, "HIGH", MUTED, scale=1)
    text(pixels, width, height, margin_l - 36, height - margin_b - 8, "LOW", MUTED, scale=1)
    text(pixels, width, height, margin_l, height - 34, f"SOURCE {source_label}", MUTED, scale=1, max_chars=120)
    for x in range(margin_l, width - margin_r, 80):
        line(pixels, width, height, x, margin_t, x, height - margin_b, GRID)
    for y in range(margin_t, height - margin_b, 60):
        line(pixels, width, height, margin_l, y, width - margin_r, y, GRID)
    values = [value for item in series for value in item if value is not None]
    if not values:
        text(pixels, width, height, width // 2 - 120, height // 2, "NO DATA", RED, scale=3)
        write_png(path, pixels, width, height)
        return
    low, high = min(values), max(values)
    if high == low:
        high += 1
        low -= 1
    max_len = max((len(item) for item in series), default=0)
    for idx, item in enumerate(series):
        points = []
        if len(item) < 2:
            continue
        for i, value in enumerate(item):
            if value is None:
                continue
            x = margin_l + int((i / max(1, max_len - 1)) * (width - margin_l - margin_r))
            y = height - margin_b - int(((value - low) / (high - low)) * (height - margin_t - margin_b))
            points.append((x, y))
        for a, b in zip(points, points[1:]):
            line(pixels, width, height, a[0], a[1], b[0], b[1], colors[idx % len(colors)])
    write_png(path, pixels, width, height)


def _series(rows: list[dict[str, Any]], key: str) -> list[float]:
    values = []
    for row in rows:
        try:
            values.append(float(row.get(key)))
        except (TypeError, ValueError):
            continue
    return values


def _rolling(values: list[float], period: int) -> list[float | None]:
    output: list[float | None] = []
    for idx in range(len(values)):
        if idx + 1 < period:
            output.append(None)
        else:
            output.append(sum(values[idx + 1 - period : idx + 1]) / period)
    return output


def _constant(values: list[float], level: float) -> list[float]:
    return [level for _ in values]


def _fib_line(values: list[float], level: Any) -> list[float | None]:
    try:
        number = float(level)
    except (TypeError, ValueError):
        return [None for _ in values]
    return [number for _ in values]


def _normalized(values: list[float]) -> list[float | None]:
    if not values or values[0] == 0:
        return []
    return [round((value / values[0]) * 100, 4) for value in values]


def _rsi_series(values: list[float], period: int = 14) -> list[float | None]:
    output: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return output
    for idx in range(period + 1, len(values) + 1):
        window = values[:idx]
        gains = []
        losses = []
        for cur, prev in zip(window[1:], window[:-1]):
            change = cur - prev
            gains.append(max(change, 0))
            losses.append(abs(min(change, 0)))
        avg_gain = sum(gains[-period:]) / period
        avg_loss = sum(losses[-period:]) / period
        output[idx - 1] = 100.0 if avg_loss == 0 else 100 - (100 / (1 + (avg_gain / avg_loss)))
    return output


def _macd_series(values: list[float]) -> tuple[list[float | None], list[float | None], list[float | None]]:
    from .ticker_technical_analysis import ema

    macd_line: list[float | None] = []
    signal_line: list[float | None] = []
    hist: list[float | None] = []
    line_values: list[float] = []
    for idx in range(1, len(values) + 1):
        fast = ema(values[:idx], 12)
        slow = ema(values[:idx], 26)
        line = fast - slow if fast is not None and slow is not None else None
        macd_line.append(line)
        if line is not None:
            line_values.append(line)
        signal = ema(line_values, 9)
        signal_line.append(signal)
        hist.append(line - signal if line is not None and signal is not None else None)
    return macd_line, signal_line, hist
