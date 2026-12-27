from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace

from projects.alphahunter.automation.digest.digest_builder import build_digest_subject
from projects.alphahunter.automation.digest.email_attachments import build_attachment_manifest
from projects.alphahunter.branding.brand import PRODUCT_BRAND, PRODUCT_LEGACY_NAME, brand_text
from projects.alphahunter.branding.brand_migration import get_env
from projects.alphahunter.branding.brand_quality import check_brand_quality
from projects.alphahunter.broker.etrade.etrade_config import credentials_from_env


def test_brand_constants_and_text_preserve_internal_namespace() -> None:
    assert PRODUCT_BRAND == "Qavorel"
    assert PRODUCT_LEGACY_NAME == "AlphaHunter"
    text = brand_text("AlphaHunter report at projects.alphahunter.output from saved AlphaHunter data")
    assert "Qavorel report" in text
    assert "saved Qavorel data" in text
    assert "projects.alphahunter" in text


def test_qavorel_env_overrides_legacy(monkeypatch) -> None:
    monkeypatch.setenv("ALPHAHUNTER_EMAIL_TO", "legacy@example.com")
    monkeypatch.setenv("QAVOREL_EMAIL_TO", "qavorel@example.com")
    warnings: list[str] = []
    assert get_env("ALPHAHUNTER_EMAIL_TO", warnings=warnings) == "qavorel@example.com"
    assert warnings and "QAVOREL_EMAIL_TO" in warnings[0]


def test_legacy_env_fallback_still_works(monkeypatch) -> None:
    monkeypatch.delenv("QAVOREL_EMAIL_TO", raising=False)
    monkeypatch.setenv("ALPHAHUNTER_EMAIL_TO", "legacy@example.com")
    assert get_env("ALPHAHUNTER_EMAIL_TO") == "legacy@example.com"


def test_etrade_credentials_use_qavorel_alias(monkeypatch) -> None:
    monkeypatch.delenv("ALPHAHUNTER_ETRADE_CONSUMER_KEY", raising=False)
    monkeypatch.setenv("QAVOREL_ETRADE_CONSUMER_KEY", "key")
    monkeypatch.setenv("QAVOREL_ETRADE_CONSUMER_SECRET", "secret")
    creds = credentials_from_env()
    assert creds["consumer_key"] == "key"
    assert creds["consumer_secret"] == "secret"


def test_digest_subject_uses_qavorel_setups() -> None:
    bundle = SimpleNamespace(
        generated_at="2026-06-01T12:00:00Z",
        raw={
            "sp500_top_picks_summary_json": {"complete_setup_count": 5},
            "sp500_movers_summary_json": {"movers_selected": 5},
        },
        status=SimpleNamespace(important_alert_count=0, critical_alert_count=0),
    )
    subject = build_digest_subject(bundle, {"_sp500_nightly_enabled": True}, test_subject=False)
    assert subject == "Qavorel S&P 500 Nightly Brief - 5 Movers + 5 Setups - 2026-06-01"


def test_attachment_manifest_uses_qavorel_filenames(tmp_path) -> None:
    digest_dir = tmp_path / "digests"
    digest_dir.mkdir()
    report_paths = {}
    for name in ["interactive", "digest", "movers", "setups", "diagnostics", "research", "core", "quality"]:
        path = tmp_path / f"{name}.html"
        path.write_text("<html><body>Qavorel</body></html>", encoding="utf-8")
        report_paths[name] = str(path)
    config = {
        "output": {"digest_dir": str(digest_dir), "latest_interactive_report": report_paths["interactive"], "latest_digest_html": report_paths["digest"]},
        "input_files": {
            "sp500_movers_html": report_paths["movers"],
            "sp500_top_picks_html": report_paths["setups"],
            "sp500_pick_gate_diagnostics_html": report_paths["diagnostics"],
            "research_plans_html": report_paths["research"],
            "core_watchlist_html": report_paths["core"],
            "research_setup_quality_html": report_paths["quality"],
        },
        "email_attachments": {"enabled": True, "attach_html_reports": True, "attach_markdown_reports": False},
    }
    manifest = build_attachment_manifest(config, sp500_mode=True, sp500_nightly_mode=True, attach_reports=True, run_date="2026-06-01")
    filenames = [item["filename"] for item in manifest["attachments"] if item["attached"]]
    assert "Qavorel_Research_Console_Static_2026-06-01.html" in filenames or "Qavorel_Research_Console_2026-06-01.html" in filenames
    assert "Qavorel_SP500_Top_Setups_2026-06-01.html" in filenames
    assert all(not name.startswith("AlphaHunter_") for name in filenames)


def test_brand_quality_detects_legacy_leak(tmp_path) -> None:
    digest_dir = tmp_path / "digests"
    digest_dir.mkdir()
    (digest_dir / "latest_email_digest.html").write_text("<html><body>AlphaHunter Market Intelligence Brief</body></html>", encoding="utf-8")
    payload = check_brand_quality(digest_dir=digest_dir, output_dir=tmp_path / "branding", write_outputs=False)
    assert payload["status"] == "failed"
    assert payload["errors"]


def test_projects_alphahunter_and_qavorel_alias_imports_still_work() -> None:
    assert importlib.import_module("projects.alphahunter.automation.run_premarket")
    assert importlib.import_module("projects.qavorel.automation.run_premarket")

