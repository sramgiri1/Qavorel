"""Qavorel logo asset roles, paths, CIDs, and embedding helpers."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path

from .brand import BRAND_LOGO_ALT, ICON_ALT, SP500_BRIEF_ALT


LOGO_HORIZONTAL = "qavorel_logo_horizontal.png"
LOGO_SP500_BANNER = "qavorel_sp500_nightly_banner.png"
LOGO_ICON = "qavorel_icon_mark.png"

ASSET_ROOT = Path("projects/alphahunter/branding/assets")
SOURCE_DIR = ASSET_ROOT / "source"
OPTIMIZED_DIR = ASSET_ROOT / "optimized"
EMAIL_DIR = ASSET_ROOT / "email"
REPORT_DIR = ASSET_ROOT / "report"
FAVICON_DIR = ASSET_ROOT / "favicon"

SOURCE_ASSETS = {
    "horizontal_logo": LOGO_HORIZONTAL,
    "sp500_banner": LOGO_SP500_BANNER,
    "icon_mark": LOGO_ICON,
}

ASSET_ROLES = {
    "horizontal_logo": {
        "source": LOGO_HORIZONTAL,
        "cid": "qavorel-logo-horizontal",
        "alt": BRAND_LOGO_ALT,
        "email_default": "qavorel_logo_horizontal_480.png",
        "report_default": "qavorel_logo_horizontal_800.png",
    },
    "sp500_banner": {
        "source": LOGO_SP500_BANNER,
        "cid": "qavorel-sp500-banner",
        "alt": SP500_BRIEF_ALT,
        "email_default": "qavorel_sp500_nightly_banner_760.png",
        "report_default": "qavorel_sp500_nightly_banner_760.png",
    },
    "icon_mark": {
        "source": LOGO_ICON,
        "cid": "qavorel-icon-mark",
        "alt": ICON_ALT,
        "email_default": "qavorel_icon_128.png",
        "report_default": "qavorel_icon_128.png",
    },
}

MODE_EMAIL_LOGO = {
    "sp500-nightly": "sp500_banner",
    "sp500_top5": "sp500_banner",
    "sp500": "sp500_banner",
    "broker": "horizontal_logo",
    "tradeguard": "horizontal_logo",
    "standard": "horizontal_logo",
    "market": "horizontal_logo",
}

MODE_REPORT_LOGO = {
    "sp500-nightly": "sp500_banner",
    "sp500_top5": "sp500_banner",
    "sp500": "sp500_banner",
    "broker": "icon_mark",
    "tradeguard": "icon_mark",
    "evidence": "icon_mark",
    "standard": "horizontal_logo",
    "market": "horizontal_logo",
}


class MissingBrandAssetsError(FileNotFoundError):
    """Raised when required Qavorel logo source assets are missing."""


def missing_source_assets() -> list[Path]:
    return [resolve_path(SOURCE_DIR / filename) for filename in SOURCE_ASSETS.values() if not resolve_path(SOURCE_DIR / filename).exists()]


def require_source_assets() -> None:
    missing = missing_source_assets()
    if missing:
        raise MissingBrandAssetsError("Qavorel logo source assets are missing. Place the provided logo files in projects/alphahunter/branding/assets/source/.")


def source_asset_path(role: str) -> Path:
    return resolve_path(SOURCE_DIR / _role(role)["source"])


def optimized_asset_path(role: str, size: int | str | None = None, *, channel: str = "report") -> Path:
    info = _role(role)
    if size is None:
        filename = info["email_default"] if channel == "email" else info["report_default"]
        return resolve_path(OPTIMIZED_DIR / filename)
    return resolve_path(OPTIMIZED_DIR / _sized_filename(role, size))


def favicon_path(size: int = 32) -> Path:
    if size == 16:
        return resolve_path(FAVICON_DIR / "favicon-16.png")
    return resolve_path(FAVICON_DIR / "favicon-32.png")


def favicon_ico_path() -> Path:
    return resolve_path(FAVICON_DIR / "favicon.ico")


def asset_cid(role: str) -> str:
    return str(_role(role)["cid"])


def asset_alt(role: str) -> str:
    return str(_role(role)["alt"])


def asset_data_uri(role: str, size: int | str | None = None, *, channel: str = "report") -> str:
    path = optimized_asset_path(role, size, channel=channel)
    if not path.exists():
        path = source_asset_path(role)
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def favicon_data_uri() -> str:
    path = favicon_path(32)
    if not path.exists():
        path = optimized_asset_path("icon_mark", 32)
    if not path.exists():
        path = source_asset_path("icon_mark")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def email_logo_role(run_mode: str | None) -> str:
    return MODE_EMAIL_LOGO.get(str(run_mode or "standard"), "horizontal_logo")


def report_logo_role(run_mode: str | None) -> str:
    return MODE_REPORT_LOGO.get(str(run_mode or "standard"), "horizontal_logo")


def inline_image_records(run_mode: str | None, *, include_icon: bool = True) -> list[dict[str, Any]]:
    roles = [email_logo_role(run_mode)]
    if include_icon and "icon_mark" not in roles:
        roles.append("icon_mark")
    records = []
    for role in roles:
        path = optimized_asset_path(role, channel="email")
        if not path.exists():
            path = source_asset_path(role)
        records.append(
            {
                "role": role,
                "display_name": _display_name(role),
                "content_id": asset_cid(role),
                "source_path": str(path),
                "filename": path.name,
                "mime_type": mimetypes.guess_type(path.name)[0] or "image/png",
                "size_bytes": path.stat().st_size if path.exists() else 0,
                "embedded": path.exists(),
                "attached_inline": path.exists(),
                "skipped_reason": None if path.exists() else "missing_file",
            }
        )
    return records


def cid_img_tag(role: str, *, width: int, style: str = "", class_name: str = "") -> str:
    class_attr = f' class="{class_name}"' if class_name else ""
    style_attr = f' style="{style}"' if style else ""
    return f'<img src="cid:{asset_cid(role)}" alt="{asset_alt(role)}" width="{int(width)}"{class_attr}{style_attr}>'


def data_uri_img_tag(role: str, *, width: int, size: int | str | None = None, style: str = "", class_name: str = "") -> str:
    class_attr = f' class="{class_name}"' if class_name else ""
    style_attr = f' style="{style}"' if style else ""
    return f'<img src="{asset_data_uri(role, size=size)}" alt="{asset_alt(role)}" width="{int(width)}"{class_attr}{style_attr}>'


def _role(role: str) -> dict[str, str]:
    if role not in ASSET_ROLES:
        raise KeyError(f"unknown Qavorel asset role: {role}")
    return ASSET_ROLES[role]


def _sized_filename(role: str, size: int | str) -> str:
    value = str(size)
    if role == "horizontal_logo":
        return f"qavorel_logo_horizontal_{value}.png"
    if role == "sp500_banner":
        return f"qavorel_sp500_nightly_banner_{value}.png"
    if role == "icon_mark":
        return f"qavorel_icon_{value}.png"
    raise KeyError(f"unknown Qavorel asset role: {role}")


def _display_name(role: str) -> str:
    if role == "horizontal_logo":
        return "Qavorel Horizontal Logo"
    if role == "sp500_banner":
        return "Qavorel S&P 500 Nightly Brief Banner"
    if role == "icon_mark":
        return "Qavorel Icon Mark"
    return role
