"""Portable PDF report generation for ticker-analysis attachments.

The implementation intentionally avoids third-party dependencies. It writes a
small PDF directly and embeds PNG chart streams so reports open on phones and
other machines without local image paths.
"""

from __future__ import annotations

import json
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from projects.alphahunter.analysis.semantics.precision_policy import display_price


PAGE_W = 612.0
PAGE_H = 792.0
MARGIN = 44.0


@dataclass
class EmbeddedPng:
    name: str
    object_id: int
    width: int
    height: int


class SimplePdf:
    def __init__(self) -> None:
        self.objects: list[bytes | None] = []
        self.pages_id = self.reserve()
        self.font_id = self.reserve()
        self.bold_font_id = self.reserve()
        self.page_ids: list[int] = []

    def reserve(self) -> int:
        self.objects.append(None)
        return len(self.objects)

    def set_object(self, object_id: int, payload: bytes) -> None:
        self.objects[object_id - 1] = payload

    def add_object(self, payload: bytes) -> int:
        self.objects.append(payload)
        return len(self.objects)

    def add_png(self, path: Path, name: str) -> EmbeddedPng:
        info = _read_png_for_pdf(path)
        stream = info["stream"]
        colors = info["colors"]
        decode_params = (
            f"/DecodeParms << /Predictor 15 /Colors {colors} /BitsPerComponent {info['bit_depth']} /Columns {info['width']} >> "
            if info.get("png_predictor")
            else ""
        )
        object_id = self.add_object(
            _stream_object(
                (
                    f"<< /Type /XObject /Subtype /Image /Width {info['width']} /Height {info['height']} "
                    f"/ColorSpace {info['color_space']} /BitsPerComponent {info['bit_depth']} /Filter /FlateDecode "
                    f"{decode_params}"
                    f"/Length {len(stream)} >>"
                ).encode("ascii"),
                stream,
            )
        )
        return EmbeddedPng(name=name, object_id=object_id, width=int(info["width"]), height=int(info["height"]))

    def add_text_page(self, title: str, sections: list[tuple[str, list[tuple[str, str]]]], notes: list[str] | None = None, logo: EmbeddedPng | None = None) -> None:
        ops: list[str] = []
        y = PAGE_H - MARGIN
        page_images: list[EmbeddedPng] = []
        if logo:
            max_logo_w = 260.0
            logo_scale = min(max_logo_w / logo.width, 92.0 / logo.height)
            logo_w = logo.width * logo_scale
            logo_h = logo.height * logo_scale
            logo_x = (PAGE_W - logo_w) / 2
            logo_y = y - logo_h
            ops.append(f"q {logo_w:.2f} 0 0 {logo_h:.2f} {logo_x:.2f} {logo_y:.2f} cm /{logo.name} Do Q")
            page_images.append(logo)
            y = logo_y - 22
        y = _draw_text(ops, title, MARGIN, y, size=20, bold=True, max_chars=58)
        y -= 10
        for heading, rows in sections:
            if y < 120:
                self._add_page(ops, images=page_images)
                ops = []
                page_images = []
                y = PAGE_H - MARGIN
            y = _draw_text(ops, heading, MARGIN, y, size=13, bold=True, max_chars=72)
            y -= 3
            for key, value in rows:
                text = f"{key}: {value}"
                y = _draw_text(ops, text, MARGIN + 8, y, size=9.5, max_chars=98)
                y -= 2
            y -= 8
        if notes:
            y = _draw_text(ops, "Notes", MARGIN, y, size=13, bold=True, max_chars=72)
            for note in notes:
                y = _draw_text(ops, note, MARGIN + 8, y, size=9, max_chars=100)
                y -= 2
        self._add_page(ops, images=page_images)

    def add_image_page(self, title: str, image: EmbeddedPng) -> None:
        ops: list[str] = []
        y = PAGE_H - MARGIN
        y = _draw_text(ops, title, MARGIN, y, size=16, bold=True, max_chars=70)
        available_w = PAGE_W - (MARGIN * 2)
        available_h = y - MARGIN
        scale = min(available_w / image.width, available_h / image.height)
        draw_w = image.width * scale
        draw_h = image.height * scale
        x = (PAGE_W - draw_w) / 2
        y_img = MARGIN + max(0, (available_h - draw_h) / 2)
        ops.append(f"q {draw_w:.2f} 0 0 {draw_h:.2f} {x:.2f} {y_img:.2f} cm /{image.name} Do Q")
        self._add_page(ops, images=[image])

    def _add_page(self, ops: list[str], images: list[EmbeddedPng] | None = None) -> None:
        content = ("\n".join(ops) + "\n").encode("latin-1", errors="replace")
        content_id = self.add_object(_stream_object(f"<< /Length {len(content)} >>".encode("ascii"), content))
        xobjects = ""
        for image in images or []:
            xobjects += f" /{image.name} {image.object_id} 0 R"
        xobject_dict = f" /XObject <<{xobjects} >>" if xobjects else ""
        page_id = self.reserve()
        self.page_ids.append(page_id)
        self.set_object(
            page_id,
            (
                f"<< /Type /Page /Parent {self.pages_id} 0 R /MediaBox [0 0 {PAGE_W:.0f} {PAGE_H:.0f}] "
                f"/Resources << /Font << /F1 {self.font_id} 0 R /F2 {self.bold_font_id} 0 R >>{xobject_dict} >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii"),
        )

    def build(self) -> bytes:
        self.set_object(self.font_id, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        self.set_object(self.bold_font_id, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
        kids = " ".join(f"{page_id} 0 R" for page_id in self.page_ids)
        self.set_object(self.pages_id, f"<< /Type /Pages /Kids [ {kids} ] /Count {len(self.page_ids)} >>".encode("ascii"))
        catalog_id = self.add_object(f"<< /Type /Catalog /Pages {self.pages_id} 0 R >>".encode("ascii"))
        chunks = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
        offsets = [0]
        for idx, payload in enumerate(self.objects, start=1):
            if payload is None:
                payload = b"<<>>"
            offsets.append(sum(len(chunk) for chunk in chunks))
            chunks.append(f"{idx} 0 obj\n".encode("ascii") + payload + b"\nendobj\n")
        xref_offset = sum(len(chunk) for chunk in chunks)
        chunks.append(f"xref\n0 {len(self.objects) + 1}\n".encode("ascii"))
        chunks.append(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            chunks.append(f"{offset:010d} 00000 n \n".encode("ascii"))
        chunks.append(
            (
                f"trailer\n<< /Size {len(self.objects) + 1} /Root {catalog_id} 0 R >>\n"
                f"startxref\n{xref_offset}\n%%EOF\n"
            ).encode("ascii")
        )
        return b"".join(chunks)


def write_ticker_pdf_report(payload: dict[str, Any], output_dir: Path, filename: str) -> dict[str, Any]:
    pdf = SimplePdf()
    warnings: list[str] = []
    ticker = str(payload.get("ticker_resolution", {}).get("resolved_symbol") or payload.get("input") or "UNKNOWN").upper()
    company = str(payload.get("ticker_resolution", {}).get("company_name") or "")
    precision = payload.get("decision_semantics", {}).get("precision_policy") if isinstance(payload.get("decision_semantics"), dict) else None
    logo = None
    logo_path = Path("projects/alphahunter/branding/assets/report/qavorel_logo_horizontal_report.png")
    if logo_path.exists():
        try:
            logo = pdf.add_png(logo_path, "Logo")
        except Exception as exc:
            warnings.append(f"skipped_logo:{type(exc).__name__}")
    sections = _summary_sections(payload, precision)
    notes = [
        "Research only. No production orders, live orders, market orders, options, or short sales were placed.",
        "PDF embeds report images so it can be opened away from the Qavorel workstation.",
    ]
    pdf.add_text_page(f"Qavorel Ticker Analysis - {ticker}" + (f" - {company}" if company else ""), sections, notes, logo=logo)
    detail_sections = _detail_sections(payload, precision)
    if detail_sections:
        pdf.add_text_page(f"Qavorel Ticker Details - {ticker}", detail_sections)

    image_paths = _report_images(payload)
    image_count = 0
    for idx, (title, path) in enumerate(image_paths, start=1):
        try:
            image = pdf.add_png(path, f"Im{idx}")
        except Exception as exc:
            warnings.append(f"skipped_image:{path.name}:{type(exc).__name__}")
            continue
        pdf.add_image_page(title, image)
        image_count += 1

    dst = output_dir / "attachments" / filename
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(pdf.build())
    return {"path": str(dst), "warnings": warnings, "image_count": image_count, "page_count": 1 + (1 if detail_sections else 0) + image_count}


def _summary_sections(payload: dict[str, Any], precision: dict[str, Any] | None) -> list[tuple[str, list[tuple[str, str]]]]:
    quote = _dict(payload.get("quote"))
    setup = _dict(payload.get("setup_plan"))
    verdict = _dict(payload.get("verdict"))
    semantics = _dict(payload.get("decision_semantics"))
    stop = _dict(semantics.get("stop_framework"))
    rr = _dict(semantics.get("reward_risk_framework"))
    event = _dict(semantics.get("event_reaction"))
    vol = _dict(semantics.get("volatility_profile"))
    market = _dict(payload.get("market_sentiment"))
    sector = _dict(payload.get("sector_sentiment"))
    news = _dict(payload.get("news_catalyst"))
    source = _dict(payload.get("source_confidence"))
    quote_source = _dict(source.get("quote"))
    return [
        (
            "Decision",
            [
                ("Trend View", _first(semantics.get("trend_view"), verdict.get("trend_view"), verdict.get("overall_label"))),
                ("Trade Action", _first(semantics.get("trade_action"), verdict.get("setup_action"), setup.get("readiness_status"))),
                ("Execution Readiness", _first(semantics.get("execution_readiness"), verdict.get("execution_readiness"), "Research Only")),
                ("Current Price", display_price(_first(quote.get("current_price"), setup.get("current_price")), precision, "current_price")),
                ("Entry Zone", _entry(setup, precision)),
                ("Targets", _targets(setup, precision)),
            ],
        ),
        (
            "Risk",
            [
                ("Tactical Stop", _stop(stop, "tactical_stop", precision)),
                ("Structural Invalidation", _stop(stop, "structural_invalidation", precision)),
                ("R/R Basis", str(rr.get("displayed_rr_basis") or setup.get("reward_risk_basis") or "Unavailable")),
                ("Swing R/R", _number(_first(rr.get("rr_to_target_1_tactical"), rr.get("rr_to_target_1_swing"), setup.get("reward_risk_from_current")))),
                ("Structural R/R to T1", _number(rr.get("rr_to_target_1_structural"))),
                ("Volatility", str(vol.get("volatility_risk_label") or "Unavailable")),
            ],
        ),
        (
            "Context",
            [
                ("Market", str(market.get("market_regime_label") or "Unavailable")),
                ("Sector", str(sector.get("sector_regime_label") or "Unavailable")),
                ("News Gate", str(news.get("news_gate_status") or "Unavailable")),
                ("Event Reaction", str(event.get("event_reaction_state") or semantics.get("news_reaction_state") or "Unavailable")),
                ("Quote Provider", str(quote_source.get("provider") or quote.get("provider") or "Unavailable")),
                ("Generated", str(payload.get("generated_at") or "")),
            ],
        ),
    ]


def _detail_sections(payload: dict[str, Any], precision: dict[str, Any] | None) -> list[tuple[str, list[tuple[str, str]]]]:
    setup = _dict(payload.get("setup_plan"))
    technical = _dict(payload.get("technical_indicators"))
    volume = _dict(payload.get("volume_analysis"))
    momentum = _dict(payload.get("momentum_analysis"))
    relative = _dict(payload.get("relative_strength"))
    fundamentals = _dict(payload.get("fundamentals"))
    grades = _dict(payload.get("qavorel_grades"))
    verdict = _dict(payload.get("verdict"))
    source = _dict(payload.get("source_confidence"))
    safety = _dict(payload.get("safety_status"))
    news = _dict(payload.get("news_catalyst"))
    sections: list[tuple[str, list[tuple[str, str]]]] = []
    if grades:
        sections.append(("Qavorel Grades", [(key, str(value)) for key, value in sorted(grades.items()) if value not in (None, "")][:14]))
    sections.append(
        (
            "Setup Detail",
            [
                ("Status", str(setup.get("plan_status") or setup.get("readiness_status") or "Unavailable")),
                ("Setup Type", str(setup.get("setup_type") or "Unavailable")),
                ("Activation", str(setup.get("activation_trigger") or setup.get("activation") or "Unavailable")),
                ("Entry Zone", _entry(setup, precision)),
                ("Target 1", display_price(setup.get("target_1"), precision, "target_1")),
                ("Target 2", display_price(setup.get("target_2"), precision, "target_2")),
                ("Invalidation", display_price(setup.get("invalidation_level"), precision, "invalidation_level")),
                ("Risk Action", str(setup.get("risk_action_impact") or "Unavailable")),
            ],
        )
    )
    sections.append(
        (
            "Technical / Volume",
            [
                ("RSI 14", _number(technical.get("rsi_14"))),
                ("ATR %", _pct(technical.get("atr_percent_of_price"))),
                ("SMA 20 / 50 / 200", f"{display_price(technical.get('sma_20'), precision, 'sma_20')} / {display_price(technical.get('sma_50'), precision, 'sma_50')} / {display_price(technical.get('sma_200'), precision, 'sma_200')}"),
                ("MACD Histogram", _number(_first(momentum.get("macd_histogram"), technical.get("macd_histogram")))),
                ("Momentum", str(momentum.get("momentum_label") or "Unavailable")),
                ("Relative Volume", _number(volume.get("relative_volume"))),
                ("Volume Confirmation", str(volume.get("volume_confirmation_label") or "Unavailable")),
                ("Relative Strength", str(relative.get("relative_strength_label") or "Unavailable")),
            ],
        )
    )
    if fundamentals:
        sections.append(
            (
                "Fundamentals",
                [
                    ("Provider", str(fundamentals.get("provider") or "Unavailable")),
                    ("Market Cap", _money_abbrev(fundamentals.get("market_cap"))),
                    ("Revenue Growth", _pct_from_ratio(fundamentals.get("revenue_growth"))),
                    ("Gross Margin", _pct_from_ratio(fundamentals.get("gross_margin"))),
                    ("Operating Margin", _pct_from_ratio(fundamentals.get("operating_margin"))),
                    ("Forward P/E", _number(fundamentals.get("forward_pe"))),
                    ("Trailing P/E", _number(fundamentals.get("trailing_pe"))),
                    ("Price/Sales", _number(fundamentals.get("price_to_sales"))),
                ],
            )
        )
    sections.append(
        (
            "Bull / Bear / Change Triggers",
            [
                ("Bullish Case", _join_list(verdict.get("bullish_case"))),
                ("Bearish Case", _join_list(verdict.get("bearish_case"))),
                ("What Would Change View", _join_list(verdict.get("what_would_change_view"))),
            ],
        )
    )
    sections.append(
        (
            "Source Confidence / Safety",
            [
                ("Quote", _source_label(source.get("quote"))),
                ("OHLCV", _source_label(source.get("ohlcv"))),
                ("News", _source_label(source.get("news"))),
                ("News Gate", str(news.get("news_gate_status") or "Unavailable")),
                ("Research Only", str(safety.get("research_only"))),
                ("Broker Actions", str(safety.get("broker_actions") or "none")),
                ("Sandbox Orders", str(safety.get("sandbox_orders_placed", 0))),
                ("Production/Live Orders", str(safety.get("production_live_orders_placed", 0))),
            ],
        )
    )
    return sections


def _report_images(payload: dict[str, Any]) -> list[tuple[str, Path]]:
    images: list[tuple[str, Path]] = []
    tearsheet = _dict(payload.get("tearsheet"))
    tearsheet_path = Path(str(tearsheet.get("path") or ""))
    if tearsheet_path.exists():
        images.append(("Ticker Tear Sheet", tearsheet_path))
    charts = _dict(payload.get("charts")).get("charts", [])
    if isinstance(charts, list):
        for chart in charts:
            if not isinstance(chart, dict):
                continue
            path = Path(str(chart.get("path") or ""))
            if path.exists():
                images.append((str(chart.get("title") or chart.get("name") or path.stem), path))
    seen: set[str] = set()
    unique: list[tuple[str, Path]] = []
    for title, path in images:
        key = str(path.resolve())
        if key not in seen:
            seen.add(key)
            unique.append((title, path))
    return unique


def _read_png_for_pdf(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not_png")
    pos = 8
    width = height = bit_depth = color_type = None
    idat_parts: list[bytes] = []
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _compression, _filter, _interlace = struct.unpack(">IIBBBBB", chunk)
        elif ctype == b"IDAT":
            idat_parts.append(chunk)
        elif ctype == b"IEND":
            break
    if width is None or height is None or bit_depth is None or color_type is None:
        raise ValueError("png_ihdr_missing")
    if bit_depth != 8:
        raise ValueError("unsupported_png_bit_depth")
    if color_type == 2:
        color_space = "/DeviceRGB"
        colors = 3
    elif color_type == 0:
        color_space = "/DeviceGray"
        colors = 1
    elif color_type == 6:
        return _read_rgba_png_flattened(width, height, bit_depth, b"".join(idat_parts))
    else:
        raise ValueError("unsupported_png_color_type")
    if not idat_parts:
        raise ValueError("png_idat_missing")
    return {"width": width, "height": height, "bit_depth": bit_depth, "color_space": color_space, "colors": colors, "stream": b"".join(idat_parts), "png_predictor": True}


def _read_rgba_png_flattened(width: int, height: int, bit_depth: int, compressed: bytes) -> dict[str, Any]:
    if bit_depth != 8:
        raise ValueError("unsupported_png_bit_depth")
    raw = zlib.decompress(compressed)
    stride = width * 4
    rows: list[bytes] = []
    previous = bytes(stride)
    pos = 0
    for _row in range(height):
        filter_type = raw[pos]
        pos += 1
        scanline = raw[pos : pos + stride]
        pos += stride
        recon = _png_unfilter_scanline(filter_type, scanline, previous, 4)
        flattened = bytearray(width * 3)
        out = 0
        for px in range(0, len(recon), 4):
            r, g, b, a = recon[px], recon[px + 1], recon[px + 2], recon[px + 3]
            alpha = a / 255.0
            flattened[out] = round((r * alpha) + (255 * (1 - alpha)))
            flattened[out + 1] = round((g * alpha) + (255 * (1 - alpha)))
            flattened[out + 2] = round((b * alpha) + (255 * (1 - alpha)))
            out += 3
        rows.append(bytes(flattened))
        previous = recon
    return {
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_space": "/DeviceRGB",
        "colors": 3,
        "stream": zlib.compress(b"".join(rows), level=9),
        "png_predictor": False,
    }


def _png_unfilter_scanline(filter_type: int, scanline: bytes, previous: bytes, bytes_per_pixel: int) -> bytes:
    result = bytearray(len(scanline))
    if filter_type == 0:
        return bytes(scanline)
    for idx, value in enumerate(scanline):
        left = result[idx - bytes_per_pixel] if idx >= bytes_per_pixel else 0
        up = previous[idx] if idx < len(previous) else 0
        up_left = previous[idx - bytes_per_pixel] if idx >= bytes_per_pixel and idx - bytes_per_pixel < len(previous) else 0
        if filter_type == 1:
            predictor = left
        elif filter_type == 2:
            predictor = up
        elif filter_type == 3:
            predictor = (left + up) // 2
        elif filter_type == 4:
            predictor = _paeth(left, up, up_left)
        else:
            raise ValueError("unsupported_png_filter")
        result[idx] = (value + predictor) & 0xFF
    return bytes(result)


def _paeth(left: int, up: int, up_left: int) -> int:
    estimate = left + up - up_left
    pa = abs(estimate - left)
    pb = abs(estimate - up)
    pc = abs(estimate - up_left)
    if pa <= pb and pa <= pc:
        return left
    if pb <= pc:
        return up
    return up_left


def _draw_text(ops: list[str], text: str, x: float, y: float, *, size: float, bold: bool = False, max_chars: int = 90) -> float:
    font = "F2" if bold else "F1"
    line_height = size * 1.35
    for line in _wrap(_clean_text(text), max_chars):
        ops.append(f"BT /{font} {size:.2f} Tf {x:.2f} {y:.2f} Td ({_pdf_text(line)}) Tj ET")
        y -= line_height
    return y


def _wrap(text: str, max_chars: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        if len(current) + len(word) + 1 <= max_chars:
            current = f"{current} {word}".strip()
        else:
            if current:
                lines.append(current)
            current = word[:max_chars]
    if current:
        lines.append(current)
    return lines


def _pdf_text(text: str) -> str:
    return _clean_text(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _clean_text(value: Any) -> str:
    text = str(value if value is not None else "")
    text = text.replace("\u2014", "-").replace("\u2013", "-").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _stream_object(header: bytes, stream: bytes) -> bytes:
    return header + b"\nstream\n" + stream + b"\nendstream"


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _first(*values: Any) -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return None


def _entry(setup: dict[str, Any], precision: dict[str, Any] | None) -> str:
    low = setup.get("ideal_entry_low")
    high = setup.get("ideal_entry_high")
    breakout = setup.get("breakout_trigger")
    if low is None or high is None:
        return "Unavailable"
    label = f"{display_price(low, precision, 'ideal_entry_low')} - {display_price(high, precision, 'ideal_entry_high')}"
    if breakout is not None:
        label += f" or breakout above {display_price(breakout, precision, 'breakout_trigger')}"
    return label


def _targets(setup: dict[str, Any], precision: dict[str, Any] | None) -> str:
    t1 = setup.get("target_1")
    t2 = setup.get("target_2")
    if t1 is None:
        return "Unavailable"
    return f"{display_price(t1, precision, 'target_1')} / {display_price(t2, precision, 'target_2')}"


def _stop(stop: dict[str, Any], key: str, precision: dict[str, Any] | None = None) -> str:
    value = stop.get(key)
    if isinstance(value, dict):
        return str(value.get("display") or display_price(value.get("level") or value.get("price"), precision, key) or "Unavailable")
    return str(value or "Unavailable")


def _number(value: Any) -> str:
    try:
        return f"{float(value):.2f}"
    except Exception:
        return "Unavailable"


def _pct(value: Any) -> str:
    try:
        return f"{float(value):.1f}%"
    except Exception:
        return "Unavailable"


def _pct_from_ratio(value: Any) -> str:
    try:
        return f"{float(value) * 100:.1f}%"
    except Exception:
        return "Unavailable"


def _money_abbrev(value: Any) -> str:
    try:
        number = float(value)
    except Exception:
        return "Unavailable"
    for suffix, divisor in (("T", 1_000_000_000_000), ("B", 1_000_000_000), ("M", 1_000_000)):
        if abs(number) >= divisor:
            return f"${number / divisor:.1f}{suffix}"
    return f"${number:,.0f}"


def _join_list(value: Any) -> str:
    if isinstance(value, list):
        return "; ".join(str(item) for item in value[:5]) or "Unavailable"
    return str(value or "Unavailable")


def _source_label(value: Any) -> str:
    if not isinstance(value, dict):
        return "Unavailable"
    parts = [str(value.get("provider") or value.get("status") or "unknown")]
    if value.get("freshness"):
        parts.append(str(value.get("freshness")))
    if value.get("last_bar_date"):
        parts.append(f"last bar {value.get('last_bar_date')}")
    if value.get("timestamp"):
        parts.append(str(value.get("timestamp")))
    return " / ".join(parts)
