"""Build and persist Qavorel polished email digest outputs."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from projects.alphahunter.automation.automation_config import resolve_path
from projects.alphahunter.branding.brand import (
    MARKET_BRIEF_NAME,
    PRODUCT_BRAND,
    SP500_BRIEF_NAME,
    brand_metadata,
    brand_text,
)

from .digest_config import digest_output_paths, load_digest_config
from .digest_data_loader import load_digest_data
from .digest_safety import run_digest_safety_checks
from .digest_types import DigestBuildResult
from .html_renderer import render_html_digest
from .interactive_report_renderer import render_interactive_report
from .digest_price_refresher import refresh_digest_prices
from .section_builders import build_sections
from .text_renderer import render_text_digest
from projects.alphahunter.nightly.ready_to_enter.ready_gate import write_actionability_count_status
from projects.alphahunter.nightly.requested_count_fill import apply_requested_count_fill


class DigestBuilder:
    def __init__(self, config_path: str | Path | None = None) -> None:
        self.config = load_digest_config(config_path)

    def build(
        self,
        *,
        preview: bool = False,
        test_subject: bool = False,
        scanner_failed: bool = False,
        interactive_report: bool = True,
    ) -> DigestBuildResult:
        warnings: list[str] = []
        errors: list[str] = []
        try:
            bundle = load_digest_data(self.config)
            warnings.extend(bundle.warnings)
            errors.extend(bundle.errors)
            sections = build_sections(bundle, self.config)
            fill_result = apply_requested_count_fill(self.config, bundle, sections, run_id=str(self.config.get("_run_id") or ""))
            if fill_result.get("enabled"):
                self.config["_requested_count_fill_result"] = fill_result
            _attach_ready_counts_to_config(self.config, sections)
            ready_validation = _validate_investment_ready_counts(sections, self.config)
            if ready_validation:
                self.config["_investment_ready_count_status"] = ready_validation
                if ready_validation.get("blocked") and not self.config.get("_allow_partial_ready_email"):
                    subject = _blocked_subject(bundle)
                    html = _blocked_html(bundle, ready_validation, self.config)
                    text = _blocked_text(bundle, ready_validation)
                    paths = self._write_outputs(bundle, sections, subject, html, text, "", preview=preview)
                    _write_blocked_email_html(html, self.config)
                    return DigestBuildResult(
                        success=False,
                        subject=subject,
                        html_path=str(paths.get("latest_digest_html")) if paths.get("latest_digest_html") else None,
                        text_path=str(paths.get("latest_digest_text")) if paths.get("latest_digest_text") else None,
                        json_path=str(paths.get("latest_digest_json")) if paths.get("latest_digest_json") else None,
                        interactive_report_path=None,
                        preview_path=str(paths.get("preview_html")) if paths.get("preview_html") else None,
                        safety_status="requested_count_not_filled",
                        warnings=warnings,
                        errors=ready_validation.get("errors", []),
                        html=html,
                        text=text,
                    )
            price_refresh = refresh_digest_prices(sections, self.config)
            if price_refresh.get("enabled"):
                self.config["_digest_price_refresh"] = price_refresh
                warnings.extend(str(item) for item in price_refresh.get("warnings", []))
            subject = brand_text(build_digest_subject(bundle, self.config, test_subject=test_subject, scanner_failed=scanner_failed))
            html = brand_text(render_html_digest(bundle, sections, self.config))
            text = brand_text(render_text_digest(bundle, sections, self.config))
            interactive_html = brand_text(render_interactive_report(bundle, sections, self.config)) if interactive_report else ""
            safety = run_digest_safety_checks(html, text, subject)
            warnings.extend(safety.warnings)
            errors.extend(safety.errors)
            paths = self._write_outputs(bundle, sections, subject, html, text, interactive_html, preview=preview)
            return DigestBuildResult(
                success=safety.passed,
                subject=subject,
                html_path=str(paths.get("latest_digest_html")) if paths.get("latest_digest_html") else None,
                text_path=str(paths.get("latest_digest_text")) if paths.get("latest_digest_text") else None,
                json_path=str(paths.get("latest_digest_json")) if paths.get("latest_digest_json") else None,
                interactive_report_path=str(paths.get("latest_interactive_report")) if paths.get("latest_interactive_report") else None,
                preview_path=str(paths.get("preview_html")) if paths.get("preview_html") else None,
                safety_status=safety.status,
                warnings=warnings,
                errors=errors,
                html=html,
                text=text,
            )
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
            failure_text = _failure_text(errors)
            paths = self._write_failure_outputs(failure_text, preview=preview)
            return DigestBuildResult(
                success=False,
                subject=f"{PRODUCT_BRAND} Analysis Issue",
                html_path=str(paths.get("latest_digest_html")) if paths.get("latest_digest_html") else None,
                text_path=str(paths.get("latest_digest_text")) if paths.get("latest_digest_text") else None,
                json_path=str(paths.get("latest_digest_json")) if paths.get("latest_digest_json") else None,
                interactive_report_path=str(paths.get("latest_interactive_report")) if paths.get("latest_interactive_report") else None,
                preview_path=str(paths.get("preview_html")) if paths.get("preview_html") else None,
                safety_status="failed",
                warnings=warnings,
                errors=errors,
                html=f"<html><body><pre>{brand_text(failure_text)}</pre></body></html>",
                text=brand_text(failure_text),
            )

    def _write_outputs(
        self,
        bundle: Any,
        sections: Any,
        subject: str,
        html: str,
        text: str,
        interactive_html: str,
        *,
        preview: bool,
    ) -> dict[str, Path]:
        paths = digest_output_paths(self.config)
        for path in paths.values():
            path.parent.mkdir(parents=True, exist_ok=True)
        html_path = paths.get("latest_digest_html")
        text_path = paths.get("latest_digest_text")
        json_path = paths.get("latest_digest_json")
        interactive_path = paths.get("latest_interactive_report")
        preview_path = paths.get("preview_html")
        if html_path:
            html_path.write_text(html, encoding="utf-8")
        if text_path:
            text_path.write_text(text, encoding="utf-8")
        if interactive_path and interactive_html:
            interactive_path.write_text(interactive_html, encoding="utf-8")
        payload = {
            "generated_at": _utc_now(),
            **brand_metadata(),
            "digest_name": self.config.get("digest_name"),
            "subject": subject,
            "email_mode": "summary",
            "interactive_report_enabled": bool(interactive_html),
            "interactive_report_path": _configured_output_path(self.config, "latest_interactive_report")
            if interactive_path and interactive_html
            else None,
            "status": bundle.status.to_dict(),
            "sections": [section.to_dict() for section in sections],
            "report_paths": bundle.report_paths,
            "warnings": bundle.warnings,
            "errors": bundle.errors,
            "requested_count_fill": self.config.get("_requested_count_fill_result"),
            "price_refresh": self.config.get("_digest_price_refresh"),
        }
        if json_path:
            json_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if preview_path:
            preview_path.write_text(html, encoding="utf-8")
        return {
            key: path
            for key, path in paths.items()
            if key in {"latest_digest_html", "latest_digest_text", "latest_digest_json", "latest_interactive_report", "preview_html"}
        }

    def _write_failure_outputs(self, text: str, *, preview: bool) -> dict[str, Path]:
        paths = digest_output_paths(self.config)
        for path in paths.values():
            path.parent.mkdir(parents=True, exist_ok=True)
        text = brand_text(text)
        html = f"<html><body><pre>{text}</pre></body></html>"
        if paths.get("latest_digest_html"):
            paths["latest_digest_html"].write_text(html, encoding="utf-8")
        if paths.get("latest_digest_text"):
            paths["latest_digest_text"].write_text(text, encoding="utf-8")
        if paths.get("latest_digest_json"):
            paths["latest_digest_json"].write_text(json.dumps({"success": False, **brand_metadata(), "errors": [text], "email_mode": "summary", "interactive_report_enabled": False}, indent=2) + "\n", encoding="utf-8")
        if paths.get("latest_interactive_report"):
            paths["latest_interactive_report"].write_text(html, encoding="utf-8")
        if paths.get("preview_html"):
            paths["preview_html"].write_text(html, encoding="utf-8")
        return paths


def build_digest(
    config_path: str | Path | None = None,
    *,
    preview: bool = False,
    test_subject: bool = False,
    scanner_failed: bool = False,
    interactive_report: bool = True,
) -> DigestBuildResult:
    return DigestBuilder(config_path).build(
        preview=preview,
        test_subject=test_subject,
        scanner_failed=scanner_failed,
        interactive_report=interactive_report,
    )


def build_digest_subject(bundle: Any, config: dict[str, Any], *, test_subject: bool = False, scanner_failed: bool = False) -> str:
    date = _local_date(bundle.generated_at)
    if scanner_failed:
        subject = f"{PRODUCT_BRAND} Analysis Issue - {date}"
    elif config.get("_sp500_nightly_enabled"):
        picks_summary = bundle.raw.get("sp500_top_picks_summary_json")
        if not isinstance(picks_summary, dict):
            picks_summary = bundle.raw.get("sp500_top5_summary_json") if hasattr(bundle, "raw") and isinstance(bundle.raw.get("sp500_top5_summary_json"), dict) else {}
        movers_summary = bundle.raw.get("sp500_movers_summary_json") if hasattr(bundle, "raw") and isinstance(bundle.raw.get("sp500_movers_summary_json"), dict) else {}
        emerging_summary = bundle.raw.get("emerging_leaders_summary_json") if hasattr(bundle, "raw") and isinstance(bundle.raw.get("emerging_leaders_summary_json"), dict) else {}
        ready_counts = config.get("_ready_counts") if isinstance(config.get("_ready_counts"), dict) else {}
        displayed_pick_count = int(
            ready_counts.get("sp500_displayed_setups")
            if ready_counts.get("sp500_displayed_setups") is not None
            else picks_summary.get("complete_setup_count", picks_summary.get("candidates_selected", 0))
            or 0
        )
        mover_count = int(movers_summary.get("movers_selected", config.get("_sp500_top_movers") or 5) or 0)
        displayed_emerging_count = int(
            ready_counts.get("emerging_displayed_entries")
            if ready_counts.get("emerging_displayed_entries") is not None
            else emerging_summary.get("emerging_complete_count", emerging_summary.get("complete_count", 0))
            or 0
        ) if config.get("_emerging_leaders_enabled") else 0
        setup_text = f"{displayed_pick_count} Setups"
        if config.get("_emerging_leaders_enabled"):
            if _investment_ready_subject(config):
                subject = f"{SP500_BRIEF_NAME} - {mover_count} Movers + {displayed_pick_count} Setups + {displayed_emerging_count} Emerging - {date}"
            else:
                subject = f"{SP500_BRIEF_NAME} - {mover_count} Movers + {setup_text} + {displayed_emerging_count} Emerging - {date}"
        else:
            if _investment_ready_subject(config):
                subject = f"{SP500_BRIEF_NAME} - {mover_count} Movers + {displayed_pick_count} Setups - {date}"
            else:
                subject = f"{SP500_BRIEF_NAME} - {mover_count} Movers + {setup_text} - {date}"
    elif config.get("_sp500_top5_enabled"):
        summary = bundle.raw.get("sp500_top5_summary_json") if hasattr(bundle, "raw") and isinstance(bundle.raw.get("sp500_top5_summary_json"), dict) else {}
        requested = int(config.get("_sp500_top_n") or summary.get("top_n_requested") or 5)
        complete_count = int(summary.get("complete_setup_count", summary.get("candidates_selected", 0)) or 0)
        if complete_count >= requested:
            subject = f"{PRODUCT_BRAND} S&P 500 Top {requested} Research Setups - {date}"
        elif complete_count == 1:
            subject = f"{PRODUCT_BRAND} S&P 500 Setup Brief - 1 Complete Setup - {date}"
        elif complete_count == 0:
            subject = f"{PRODUCT_BRAND} S&P 500 Watchlist Brief - No Complete Setups - {date}"
        else:
            subject = f"{PRODUCT_BRAND} S&P 500 Setup Brief - {complete_count} Complete Setups - {date}"
    elif bundle.status.important_alert_count <= 0 and bundle.status.critical_alert_count <= 0:
        subject = f"{MARKET_BRIEF_NAME} - {date} - No major alerts"
    else:
        count = bundle.status.important_alert_count + bundle.status.critical_alert_count
        subject = f"{MARKET_BRIEF_NAME} - {date} - {count} important alerts"
    return f"TEST - {subject}" if test_subject else subject


def _attach_ready_counts_to_config(config: dict[str, Any], sections: list[Any]) -> None:
    counts: dict[str, int] = {}
    for section in sections:
        section_id = getattr(section, "section_id", "")
        if section_id == "sp500_top5":
            items = getattr(section, "items", []) or []
            summary = getattr(section, "summary", {}) if isinstance(getattr(section, "summary", {}), dict) else {}
            counts["sp500_displayed_setups"] = len(items)
            counts["sp500_ready_setups"] = int(summary.get("ready_setup_count") or sum(1 for item in items if isinstance(item, dict) and item.get("ready_to_enter")))
        elif section_id == "emerging_leaders":
            items = getattr(section, "items", []) or []
            summary = getattr(section, "summary", {}) if isinstance(getattr(section, "summary", {}), dict) else {}
            counts["emerging_displayed_entries"] = len(items)
            counts["emerging_ready_entries"] = int(summary.get("emerging_ready_count") or sum(1 for item in items if isinstance(item, dict) and item.get("ready_to_enter")))
        elif section_id == "sp500_movers":
            counts["sp500_movers"] = len(getattr(section, "items", []) or [])
    config["_ready_counts"] = counts


def _investment_ready_subject(config: dict[str, Any]) -> bool:
    actionability = config.get("actionable_email") if isinstance(config.get("actionable_email"), dict) else {}
    investment = config.get("investment_ready_email") if isinstance(config.get("investment_ready_email"), dict) else {}
    gate = actionability if actionability else investment
    return bool(gate.get("enabled") and gate.get("strict_requested_count") and not config.get("_allow_partial_ready_email"))


def _validate_investment_ready_counts(sections: list[Any], config: dict[str, Any]) -> dict[str, Any]:
    actionability = config.get("actionable_email") if isinstance(config.get("actionable_email"), dict) else {}
    investment = config.get("investment_ready_email") if isinstance(config.get("investment_ready_email"), dict) else {}
    gate = actionability if actionability else investment
    if not gate.get("enabled"):
        return {}
    section_config = gate.get("sections") if isinstance(gate.get("sections"), dict) else {}
    by_id = {getattr(section, "section_id", ""): section for section in sections}
    status_sections: dict[str, dict[str, Any]] = {}

    def add_status(name: str, section_id: str, config_key: str, default_count: int) -> None:
        cfg = section_config.get(config_key) if isinstance(section_config.get(config_key), dict) else {}
        if cfg.get("enabled") is False:
            return
        section = by_id.get(section_id)
        requested = int(cfg.get("requested_count") or default_count or 5)
        required = bool(cfg.get("required", True))
        items = getattr(section, "items", []) if section else []
        if name == "sp500_movers":
            actionable_items = [item for item in items if isinstance(item, dict)]
        else:
            actionable_items = [item for item in items if isinstance(item, dict) and item.get("actionable_for_email")]
        summary = getattr(section, "summary", {}) if section and isinstance(getattr(section, "summary", {}), dict) else {}
        status_sections[name] = {
            "requested_count": requested,
            "found_count": len(actionable_items),
            "candidate_pool_size": summary.get("candidates_evaluated_for_readiness") or summary.get("display_candidate_count") or len(items),
            "required": required,
            "selected_tickers": [item.get("ticker") for item in actionable_items[:requested]],
            "rejection_reasons": summary.get("ready_gate_top_reasons", {}),
            "diagnostics_path": (summary.get("actionability_diagnostics_paths") or {}).get("html") if isinstance(summary.get("actionability_diagnostics_paths"), dict) else None,
        }

    if config.get("_sp500_nightly_enabled"):
        add_status("sp500_movers", "sp500_movers", "sp500_movers", int(config.get("_sp500_mover_count") or config.get("_sp500_top_movers") or 5))
    if config.get("_sp500_top5_enabled"):
        add_status("sp500_setups", "sp500_top5", "sp500_setups", int(config.get("_sp500_ready_count") or config.get("_sp500_top_picks") or 5))
    if config.get("_emerging_leaders_enabled"):
        add_status("emerging_leaders", "emerging_leaders", "emerging_leaders", int(config.get("_emerging_ready_count") or config.get("_emerging_top_n") or 5))
    paths = write_actionability_count_status(sections=status_sections)
    errors = []
    for name, payload in status_sections.items():
        if payload.get("required", True) and int(payload.get("found_count") or 0) < int(payload.get("requested_count") or 0):
            errors.append(f"{name} requested count not filled: found {payload.get('found_count', 0)}, requested {payload.get('requested_count', 0)}")
    return {
        "enabled": True,
        "blocked": bool(errors) and bool(gate.get("block_email_if_count_not_met", True)),
        "errors": errors,
        "sections": status_sections,
        "output_paths": paths,
    }


def _blocked_subject(bundle: Any) -> str:
    return f"{PRODUCT_BRAND} Nightly Brief Blocked - Requested Count Not Filled - {_local_date(bundle.generated_at)}"


def _blocked_text(bundle: Any, validation: dict[str, Any]) -> str:
    return brand_text(
        f"{PRODUCT_BRAND}\nNightly Brief Blocked\nGenerated: {_human_blocked_date(bundle.generated_at)}\n\n"
        "Qavorel did not render the normal nightly brief because one or more requested section counts were not filled.\n"
        "Diagnostics were written locally.\n"
    )


def _blocked_html(bundle: Any, validation: dict[str, Any], config: dict[str, Any]) -> str:
    paths = validation.get("output_paths", {}) if isinstance(validation.get("output_paths"), dict) else {}
    fill_result = config.get("_requested_count_fill_result") if isinstance(config.get("_requested_count_fill_result"), dict) else {}
    fill_paths = fill_result.get("output_paths") if isinstance(fill_result.get("output_paths"), dict) else {}
    fill_status_paths = fill_paths.get("status") if isinstance(fill_paths.get("status"), dict) else {}
    fill_status_html = fill_status_paths.get("html") or paths.get("html") or "projects/alphahunter/output/nightly/requested_count_fill/latest_fill_status.html"
    date = _human_blocked_date(bundle.generated_at)
    return brand_text(
        "<!doctype html><html><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{PRODUCT_BRAND} Nightly Brief Blocked</title></head>"
        "<body style=\"margin:0;background:#f6f8fb;color:#111827;font-family:Arial,Helvetica,sans-serif;\">"
        "<main data-requested-count-blocked=\"true\" data-actionable-email-blocked=\"true\" data-investment-ready-blocked=\"true\" style=\"max-width:760px;margin:0 auto;padding:28px 16px;\">"
        "<section style=\"background:#fff;border:1px solid #e5e7eb;border-radius:14px;padding:24px;\">"
        f"<h1 style=\"margin:0 0 8px;font-size:26px;\">{PRODUCT_BRAND} Nightly Brief Blocked</h1>"
        f"<p style=\"margin:0 0 12px;color:#64748b;\">Generated {date}</p>"
        "<p style=\"line-height:1.55;\">Qavorel did not render the normal nightly brief because one or more requested section counts were not filled. Diagnostics were written locally.</p>"
        f"<p style=\"font-size:13px;color:#64748b;\">Fill status: {fill_status_html}</p>"
        "</section></main></body></html>"
    )


def _failure_text(errors: list[str]) -> str:
    return f"{PRODUCT_BRAND} digest build failed.\n\n" + "\n".join(errors)


def _write_blocked_email_html(html: str, config: dict[str, Any]) -> None:
    path = resolve_path("projects/alphahunter/output/automation/digests/latest_email_blocked.html")
    configured = config.get("output", {}).get("latest_email_blocked_html") if isinstance(config.get("output"), dict) else None
    if configured:
        path = resolve_path(str(configured))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")


def _local_date(generated_at: str) -> str:
    if len(generated_at) >= 10:
        return generated_at[:10]
    return datetime.now(timezone.utc).date().isoformat()


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _human_blocked_date(generated_at: str) -> str:
    try:
        value = datetime.fromisoformat(str(generated_at).replace("Z", "+00:00"))
    except Exception:
        return _local_date(str(generated_at))
    return value.strftime("%B %-d, %Y") if hasattr(value, "strftime") else _local_date(str(generated_at))


def _configured_output_path(config: dict[str, Any], key: str) -> str | None:
    value = config.get("output", {}).get(key)
    return str(value) if value else None
