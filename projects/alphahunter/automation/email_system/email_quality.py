"""Quality checks for global Qavorel email contracts and latest email outputs."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any

from projects.alphahunter.branding.brand import PRODUCT_BRAND, brand_text
from projects.alphahunter.branding.brand_assets import favicon_data_uri

from .email_labels import raw_machine_labels
from .email_types import QavorelEmailContract

OUT = Path("projects/alphahunter/output/automation/email_quality")
LATEST_EMAIL_PATHS = [
    Path("projects/alphahunter/output/automation/digests/latest_email_digest.html"),
    Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_paper_email.html"),
    Path("projects/alphahunter/output/trading/sandbox_paper/latest_sandbox_sell_email.html"),
    Path("projects/alphahunter/output/trading/production_preview/latest_production_preview_email.html"),
    Path("projects/alphahunter/output/analysis/ticker/CRDO/latest_ticker_analysis_email.html"),
]


def check_contract(contract: QavorelEmailContract) -> dict[str, Any]:
    return check_email_html(
        contract.html_body,
        subject=contract.subject,
        email_kind=contract.email_kind,
        test_mode=contract.test_mode,
        inline_images=contract.inline_images,
    )


def check_email_html(
    html_body: str,
    *,
    subject: str = "",
    email_kind: str = "",
    test_mode: bool = False,
    inline_images: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    lower = (html_body or "").lower()
    if "<img" not in lower or "qavorel" not in lower:
        errors.append("Qavorel logo image is missing from HTML email.")
    if "cid:qavorel" not in lower:
        errors.append("CID inline Qavorel logo reference is missing.")
    if inline_images is not None and not [item for item in inline_images if item.get("embedded")]:
        errors.append("CID inline image records are missing or not embedded.")
    if "file://" in lower:
        errors.append("file:// path appears in email.")
    if "projects/alphahunter/branding/assets" in lower or "/users/" in lower and "src=" in lower:
        errors.append("Local image path appears in email.")
    if "source confidence" not in lower:
        errors.append("Source Confidence section is missing.")
    if "safety status" not in lower:
        errors.append("Safety Status section is missing.")
    if "generated" not in lower:
        errors.append("Generated timestamp is missing.")
    if test_mode and not subject.startswith("TEST - "):
        errors.append("Test email subject is missing TEST prefix.")
    leak_check = lower.replace("projects.alphahunter", "").replace("projects/alphahunter", "")
    if "alphahunter" in leak_check:
        errors.append("AlphaHunter appears in polished Qavorel email.")
    raw = [item for item in raw_machine_labels(html_body) if item not in _allowed_raw_tokens()]
    if raw:
        errors.append(f"Raw machine labels appear in polished email: {raw[:8]}")
    if "reports attached" in lower or "skipped attachment" in lower:
        errors.append("Attachment-disabled copy is inconsistent.")
    if "event data unavailable" in lower and "impact" not in lower:
        errors.append("Event data unavailable appears without action impact.")
    if email_kind in {"sandbox_order_buy", "sandbox_order_sell"}:
        if "production endpoint used" not in lower or "false" not in lower:
            errors.append("Sandbox broker email lacks production endpoint false.")
        if "live orders placed" not in lower or "0" not in lower:
            errors.append("Sandbox broker email lacks live orders placed 0.")
    if email_kind == "production_preview" and "no production order was placed" not in lower and "production place called" not in lower:
        errors.append("Production preview email lacks no-place statement.")
    if len(html_body.encode("utf-8")) > 350_000:
        warnings.append("Email body is large.")
    return {"status": "failed" if errors else "warnings" if warnings else "passed", "email_kind": email_kind, "errors": errors, "warnings": warnings}


def check_latest(*, all_latest: bool = False) -> dict[str, Any]:
    paths = LATEST_EMAIL_PATHS if all_latest else [LATEST_EMAIL_PATHS[0]]
    results = []
    errors: list[str] = []
    warnings: list[str] = []
    for path in paths:
        if not path.exists():
            warnings.append(f"Latest email output missing: {path}")
            results.append({"path": str(path), "status": "missing"})
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        kind = _kind_for_path(path)
        result = check_email_html(text, subject=_subject_for_latest(path), email_kind=kind, test_mode=_subject_for_latest(path).startswith("TEST -"))
        result["path"] = str(path)
        results.append(result)
        errors.extend(f"{path}: {item}" for item in result.get("errors", []))
        warnings.extend(f"{path}: {item}" for item in result.get("warnings", []))
    payload = {
        "generated_at": _now(),
        "status": "failed" if errors else "warnings" if warnings else "passed",
        "results": results,
        "errors": errors,
        "warnings": warnings,
    }
    write_quality(payload)
    return payload


def check_kind(kind: str) -> dict[str, Any]:
    normalized = str(kind or "").replace("-", "_")
    if normalized == "ticker_analysis":
        paths = [
            Path("projects/alphahunter/output/automation/email_fixtures/sample_ticker_analysis_email.html"),
            Path("projects/alphahunter/output/analysis/ticker/CRDO/latest_ticker_analysis_email.html"),
        ]
        email_kind = "ticker_analysis"
    else:
        paths = [path for path in LATEST_EMAIL_PATHS if _kind_for_path(path) == normalized]
        email_kind = normalized
    results = []
    errors: list[str] = []
    warnings: list[str] = []
    for path in paths:
        if not path.exists():
            warnings.append(f"Email output missing for {kind}: {path}")
            results.append({"path": str(path), "status": "missing"})
            continue
        result = check_email_html(path.read_text(encoding="utf-8", errors="ignore"), subject=_subject_for_latest(path), email_kind=email_kind, test_mode=_subject_for_latest(path).startswith("TEST -"))
        result["path"] = str(path)
        results.append(result)
        errors.extend(f"{path}: {item}" for item in result.get("errors", []))
        warnings.extend(f"{path}: {item}" for item in result.get("warnings", []))
    payload = {"generated_at": _now(), "status": "failed" if errors else "warnings" if warnings else "passed", "results": results, "errors": errors, "warnings": warnings}
    write_quality(payload)
    return payload


def write_quality(payload: dict[str, Any]) -> dict[str, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "latest_email_quality.json"
    html_path = OUT / "latest_email_quality.html"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    html_path.write_text(_render_quality_html(payload), encoding="utf-8")
    return {"json": str(json_path), "html": str(html_path)}


def _render_quality_html(payload: dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(str(item.get('path')))}</td><td>{html.escape(str(item.get('status')))}</td><td>{html.escape('; '.join(item.get('errors') or []))}</td></tr>"
        for item in payload.get("results", [])
    )
    return brand_text(
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{PRODUCT_BRAND} Email Quality</title><link rel='icon' href='{favicon_data_uri()}'>"
        "<style>body{font-family:Arial,sans-serif;margin:28px;color:#111827}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e5e7eb;padding:8px;text-align:left;vertical-align:top}</style></head><body>"
        f"<h1>{PRODUCT_BRAND} Email Quality</h1><p>Status: <strong>{html.escape(str(payload.get('status')))}</strong></p>"
        f"<table><thead><tr><th>Path</th><th>Status</th><th>Errors</th></tr></thead><tbody>{rows}</tbody></table></body></html>"
    )


def _kind_for_path(path: Path) -> str:
    text = str(path)
    if "ticker_analysis" in text:
        return "ticker_analysis"
    if "sandbox_paper_email" in text:
        return "sandbox_order_buy"
    if "sandbox_sell_email" in text:
        return "sandbox_order_sell"
    if "production_preview" in text:
        return "production_preview"
    if "profile_failure" in text:
        return "failure_alert"
    if "reliability" in text:
        return "reliability_report"
    return "earnings_calendar"


def _subject_for_latest(path: Path) -> str:
    json_path = path.with_suffix(".json")
    if json_path.exists():
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            return str(data.get("subject") or "")
        except Exception:
            return ""
    if path.name == "latest_email_digest.html":
        digest_json = Path("projects/alphahunter/output/automation/digests/latest_email_digest.json")
        if digest_json.exists():
            try:
                return str(json.loads(digest_json.read_text(encoding="utf-8")).get("subject") or "")
            except Exception:
                return ""
    return ""


def _allowed_raw_tokens() -> set[str]:
    return {"qavorel_logo_horizontal", "qavorel_sp500_nightly", "qavorel_icon_mark"}


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Qavorel global email quality.")
    parser.add_argument("--check-latest", action="store_true")
    parser.add_argument("--check-all-latest", action="store_true")
    parser.add_argument("--check-kind")
    args = parser.parse_args(argv)
    payload = check_kind(args.check_kind) if args.check_kind else check_latest(all_latest=bool(args.check_all_latest))
    print(f"{PRODUCT_BRAND} email quality: {payload.get('status')}")
    print("Report: projects/alphahunter/output/automation/email_quality/latest_email_quality.html")
    return 0 if payload.get("status") in {"passed", "warnings"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
