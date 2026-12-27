"""Generate optimized Qavorel logo assets from provided source PNGs."""

from __future__ import annotations

import argparse
import json
import shutil
import struct
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .brand import PRODUCT_BRAND, brand_metadata
from .brand_assets import (
    FAVICON_DIR,
    OPTIMIZED_DIR,
    REPORT_DIR,
    EMAIL_DIR,
    MissingBrandAssetsError,
    favicon_ico_path,
    favicon_path,
    require_source_assets,
    source_asset_path,
)


OUTPUT_DIR = Path("projects/alphahunter/output/branding")

OPTIMIZED_TARGETS = {
    "horizontal_logo": [1200, 800, 480],
    "sp500_banner": [1200, 760, 480],
    "icon_mark": [512, 256, 128, 64, 32],
}


def generate_logo_assets(*, write_report: bool = True) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    generated: list[dict[str, Any]] = []
    try:
        require_source_assets()
    except MissingBrandAssetsError as exc:
        errors.append(str(exc))
        payload = _payload(generated, warnings, errors)
        if write_report:
            _write_outputs(payload)
        return payload

    for directory in [resolve_path(OPTIMIZED_DIR), resolve_path(EMAIL_DIR), resolve_path(REPORT_DIR), resolve_path(FAVICON_DIR)]:
        directory.mkdir(parents=True, exist_ok=True)

    for role, sizes in OPTIMIZED_TARGETS.items():
        source = source_asset_path(role)
        _clear_xattrs(source)
        width, _height = _png_dimensions(source)
        for size in sizes:
            target = resolve_path(OPTIMIZED_DIR / _target_filename(role, size))
            try:
                if width and size < width:
                    _resize_png(source, target, size)
                else:
                    shutil.copyfile(source, target)
                    if width and size > width:
                        warnings.append(f"{target.name}: source is {width}px wide; copied without upscaling.")
                generated.append(_record(role, source, target, requested_size=size))
            except Exception as exc:
                errors.append(f"{target.name}: {type(exc).__name__}: {exc}")

    # Convenience copies for channels that may be inspected directly.
    _copy_if_exists(resolve_path(OPTIMIZED_DIR / "qavorel_logo_horizontal_480.png"), resolve_path(EMAIL_DIR / "qavorel_logo_horizontal_email.png"), generated, "horizontal_logo")
    _copy_if_exists(resolve_path(OPTIMIZED_DIR / "qavorel_sp500_nightly_banner_760.png"), resolve_path(EMAIL_DIR / "qavorel_sp500_nightly_banner_email.png"), generated, "sp500_banner")
    _copy_if_exists(resolve_path(OPTIMIZED_DIR / "qavorel_icon_128.png"), resolve_path(EMAIL_DIR / "qavorel_icon_mark_email.png"), generated, "icon_mark")
    _copy_if_exists(resolve_path(OPTIMIZED_DIR / "qavorel_logo_horizontal_800.png"), resolve_path(REPORT_DIR / "qavorel_logo_horizontal_report.png"), generated, "horizontal_logo")
    _copy_if_exists(resolve_path(OPTIMIZED_DIR / "qavorel_sp500_nightly_banner_760.png"), resolve_path(REPORT_DIR / "qavorel_sp500_nightly_banner_report.png"), generated, "sp500_banner")
    _copy_if_exists(resolve_path(OPTIMIZED_DIR / "qavorel_icon_128.png"), resolve_path(REPORT_DIR / "qavorel_icon_mark_report.png"), generated, "icon_mark")

    try:
        _copy_if_exists(resolve_path(OPTIMIZED_DIR / "qavorel_icon_32.png"), favicon_path(32), generated, "icon_mark")
        _resize_png(resolve_path(OPTIMIZED_DIR / "qavorel_icon_32.png"), favicon_path(16), 16)
        generated.append(_record("icon_mark", resolve_path(OPTIMIZED_DIR / "qavorel_icon_32.png"), favicon_path(16), requested_size=16))
        _write_ico_with_png(resolve_path(OPTIMIZED_DIR / "qavorel_icon_32.png"), favicon_ico_path())
        generated.append(_record("icon_mark", resolve_path(OPTIMIZED_DIR / "qavorel_icon_32.png"), favicon_ico_path(), requested_size="ico"))
    except Exception as exc:
        errors.append(f"favicon.ico: {type(exc).__name__}: {exc}")

    payload = _payload(generated, warnings, errors)
    if write_report:
        _write_outputs(payload)
    return payload


def _resize_png(source: Path, target: Path, max_width: int) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        command = ["sips", "-Z", str(int(max_width)), str(source), "--out", str(target)]
        completed = subprocess.run(command, text=True, capture_output=True, check=False)
        if completed.returncode != 0:
            raise RuntimeError((completed.stderr or completed.stdout or "sips resize failed").strip())
    except FileNotFoundError:
        try:
            from PIL import Image
        except Exception as exc:
            raise RuntimeError("PNG resize requires macOS sips or Pillow.") from exc
        with Image.open(source) as image:
            image = image.convert("RGBA")
            ratio = int(max_width) / float(image.width or 1)
            size = (int(max_width), max(1, int(round(image.height * ratio))))
            image.resize(size, Image.Resampling.LANCZOS).save(target, format="PNG")
    _clear_xattrs(target)


def _png_dimensions(path: Path) -> tuple[int | None, int | None]:
    try:
        with path.open("rb") as fh:
            header = fh.read(24)
        if header[:8] != b"\x89PNG\r\n\x1a\n":
            return None, None
        return struct.unpack(">II", header[16:24])
    except Exception:
        return None, None


def _write_ico_with_png(png_path: Path, ico_path: Path) -> None:
    png = png_path.read_bytes()
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    width, height = _png_dimensions(png_path)
    width_byte = 0 if not width or width >= 256 else width
    height_byte = 0 if not height or height >= 256 else height
    header = struct.pack("<HHH", 0, 1, 1)
    directory = struct.pack("<BBBBHHII", width_byte, height_byte, 0, 0, 1, 32, len(png), 6 + 16)
    ico_path.write_bytes(header + directory + png)


def _copy_if_exists(source: Path, target: Path, generated: list[dict[str, Any]], role: str) -> None:
    if not source.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    generated.append(_record(role, source, target, requested_size="copy"))


def _target_filename(role: str, size: int) -> str:
    if role == "horizontal_logo":
        return f"qavorel_logo_horizontal_{size}.png"
    if role == "sp500_banner":
        return f"qavorel_sp500_nightly_banner_{size}.png"
    if role == "icon_mark":
        return f"qavorel_icon_{size}.png"
    raise KeyError(role)


def _record(role: str, source: Path, target: Path, *, requested_size: int | str) -> dict[str, Any]:
    width, height = _png_dimensions(target) if target.suffix.lower() == ".png" else (None, None)
    return {
        "role": role,
        "requested_size": requested_size,
        "source_path": str(source),
        "output_path": str(target),
        "filename": target.name,
        "size_bytes": target.stat().st_size if target.exists() else 0,
        "width": width,
        "height": height,
    }


def _clear_xattrs(path: Path) -> None:
    try:
        subprocess.run(["xattr", "-c", str(path)], text=True, capture_output=True, check=False)
    except FileNotFoundError:
        return


def _payload(generated: list[dict[str, Any]], warnings: list[str], errors: list[str]) -> dict[str, Any]:
    return {
        **brand_metadata(),
        "generated_at": _utc_now(),
        "status": "failed" if errors else ("passed_with_warnings" if warnings else "passed"),
        "generated_assets": generated,
        "generated_count": len(generated),
        "warnings": warnings,
        "errors": errors,
    }


def _write_outputs(payload: dict[str, Any]) -> None:
    out = resolve_path(OUTPUT_DIR)
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / "latest_logo_asset_pipeline.json"
    html_path = out / "latest_logo_asset_pipeline.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_html(payload), encoding="utf-8")


def _render_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{item.get('role')}</td><td>{item.get('filename')}</td><td>{item.get('width') or ''}x{item.get('height') or ''}</td>"
        f"<td>{item.get('size_bytes')}</td><td>{item.get('output_path')}</td>"
        "</tr>"
        for item in payload.get("generated_assets", [])
    )
    warnings = "".join(f"<li>{warning}</li>" for warning in payload.get("warnings", [])) or "<li>None.</li>"
    errors = "".join(f"<li>{error}</li>" for error in payload.get("errors", [])) or "<li>None.</li>"
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><title>Qavorel Logo Asset Pipeline</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f6f8fb;color:#111827;padding:24px}main{max-width:1100px;margin:auto;background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:18px}table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left}</style>"
        "</head><body><main>"
        f"<h1>{PRODUCT_BRAND} Logo Asset Pipeline - {payload.get('status')}</h1>"
        "<h2>Generated Assets</h2><table><thead><tr><th>Role</th><th>Filename</th><th>Dimensions</th><th>Bytes</th><th>Path</th></tr></thead>"
        f"<tbody>{rows}</tbody></table><h2>Warnings</h2><ul>{warnings}</ul><h2>Errors</h2><ul>{errors}</ul>"
        "</main></body></html>"
    )


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate optimized Qavorel logo assets.")
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args(argv)
    if not args.generate:
        parser.print_help()
        return 0
    payload = generate_logo_assets()
    print(f"Qavorel logo asset pipeline: {payload['status']}")
    return 0 if payload["status"] in {"passed", "passed_with_warnings"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
