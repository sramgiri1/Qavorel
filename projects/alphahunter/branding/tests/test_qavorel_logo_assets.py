from __future__ import annotations

from pathlib import Path

from projects.alphahunter.branding.brand_assets import (
    asset_cid,
    asset_data_uri,
    cid_img_tag,
    data_uri_img_tag,
    inline_image_records,
    missing_source_assets,
)
from projects.alphahunter.branding.logo_asset_pipeline import generate_logo_assets
from projects.alphahunter.branding.logo_quality import check_logo_quality


def test_required_logo_sources_exist() -> None:
    assert missing_source_assets() == []


def test_logo_asset_pipeline_generates_optimized_assets() -> None:
    payload = generate_logo_assets(write_report=False)
    assert payload["status"] in {"passed", "passed_with_warnings"}
    filenames = {item["filename"] for item in payload["generated_assets"]}
    assert "qavorel_logo_horizontal_480.png" in filenames
    assert "qavorel_sp500_nightly_banner_480.png" in filenames
    assert "qavorel_icon_32.png" in filenames
    assert "favicon-16.png" in filenames


def test_asset_helpers_select_cid_and_data_uri() -> None:
    assert asset_cid("sp500_banner") == "qavorel-sp500-banner"
    banner_tag = cid_img_tag("sp500_banner", width=680)
    assert 'src="cid:qavorel-sp500-banner"' in banner_tag
    assert 'alt="Qavorel S&P 500 Nightly Brief' in banner_tag
    assert asset_data_uri("horizontal_logo").startswith("data:image/png;base64,")
    assert 'src="data:image/png;base64,' in data_uri_img_tag("icon_mark", width=48)


def test_inline_image_records_for_sp500_include_banner_and_icon() -> None:
    records = inline_image_records("sp500-nightly")
    cids = {item["content_id"] for item in records}
    assert "qavorel-sp500-banner" in cids
    assert "qavorel-icon-mark" in cids
    assert all(item["embedded"] for item in records)


def test_logo_quality_checker_passes_for_cid_email_and_data_uri_report(tmp_path) -> None:
    digest_dir = tmp_path / "digests"
    digest_dir.mkdir()
    (digest_dir / "latest_email_digest.html").write_text(
        '<html><body><img src="cid:qavorel-sp500-banner" alt="Qavorel S&P 500 Nightly Brief — Top Movers, Top Setups, Emerging Leaders, Risk, Research Plans">'
        "<p>Qavorel S&P 500 Nightly Brief</p></body></html>",
        encoding="utf-8",
    )
    attached = digest_dir / "attachments" / "Qavorel_SP500_Nightly_Brief_2026-06-01.html"
    attached.parent.mkdir()
    attached.write_text(
        '<html><head><link rel="icon" href="data:image/png;base64,abc"></head><body>'
        '<img src="data:image/png;base64,abc" alt="Qavorel"></body></html>',
        encoding="utf-8",
    )
    manifest = digest_dir / "email_attachment_manifest.json"
    manifest.write_text(
        """{
          "sp500_nightly_mode_enabled": true,
          "inline_images": [
            {"content_id": "qavorel-sp500-banner", "source_path": "projects/alphahunter/branding/assets/email/qavorel_sp500_nightly_banner_email.png", "filename": "qavorel_sp500_nightly_banner_email.png", "embedded": true},
            {"content_id": "qavorel-icon-mark", "source_path": "projects/alphahunter/branding/assets/email/qavorel_icon_mark_email.png", "filename": "qavorel_icon_mark_email.png", "embedded": true}
          ],
          "report_attachments": [
            {"attached": true, "packaged_path": "%s"}
          ]
        }"""
        % attached,
        encoding="utf-8",
    )

    payload = check_logo_quality(digest_dir=digest_dir, output_dir=tmp_path / "branding", write_outputs=False)

    assert payload["status"] == "passed"


def test_logo_quality_checker_catches_local_image_paths(tmp_path) -> None:
    digest_dir = tmp_path / "digests"
    digest_dir.mkdir()
    (digest_dir / "latest_email_digest.html").write_text(
        '<html><body><img src="projects/alphahunter/branding/assets/source/qavorel_icon_mark.png" alt="Qavorel"></body></html>',
        encoding="utf-8",
    )
    payload = check_logo_quality(digest_dir=digest_dir, output_dir=tmp_path / "branding", write_outputs=False)
    assert payload["status"] == "failed"
    assert any("local" in error.lower() for error in payload["errors"])
