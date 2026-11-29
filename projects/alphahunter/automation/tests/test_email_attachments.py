import re
from html.parser import HTMLParser
from pathlib import Path

from projects.alphahunter.automation.digest.email_attachments import (
    attachment_paths_from_manifest,
    build_attachment_manifest,
    inline_image_paths_from_manifest,
)


def _write(path: Path, content: str = "report") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class _VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag.lower() in {"script", "style"}:
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        text = data.strip()
        if text:
            self.parts.append(text)


def _visible_text(html: str) -> str:
    parser = _VisibleTextParser()
    parser.feed(html)
    return " ".join(parser.parts)


def test_sp500_attachment_manifest_packages_reports_with_safe_filenames(tmp_path):
    digest_dir = tmp_path / "digests"
    interactive = digest_dir / "latest_interactive_report.html"
    top5 = tmp_path / "nightly" / "latest_sp500_top5.html"
    plans = tmp_path / "nightly" / "latest_research_plans.html"
    core = tmp_path / "nightly" / "latest_core_watchlist.html"
    quality = tmp_path / "nightly" / "research_setup_quality.html"
    for path in (interactive, top5, plans, core):
        _write(path)
    _write(quality)
    config = {
        "output": {"digest_dir": str(digest_dir), "latest_interactive_report": str(interactive)},
        "input_files": {
            "sp500_top5_html": str(top5),
            "research_plans_html": str(plans),
            "core_watchlist_html": str(core),
            "research_setup_quality_html": str(quality),
        },
        "email_attachments": {"enabled": True, "max_total_attachment_mb": 15, "max_single_attachment_mb": 8},
    }

    manifest = build_attachment_manifest(config, sp500_mode=True, attach_reports=True, run_date="2026-06-01")

    assert manifest["attachments_enabled"] is True
    assert manifest["sp500_mode"] is True
    assert {item["content_id"] for item in manifest["inline_images"]} >= {"qavorel-sp500-banner", "qavorel-icon-mark"}
    assert len(inline_image_paths_from_manifest(manifest)) == 2
    assert len(attachment_paths_from_manifest(manifest)) == 5
    filenames = [item["filename"] for item in manifest["attachments"]]
    assert "Qavorel_Research_Console_2026-06-01.html" in filenames
    assert "Qavorel_SP500_Top_Setups_2026-06-01.html" in filenames
    assert not any(name.endswith(".md") for name in filenames)
    assert all("/" not in name and " " not in name for name in filenames)
    assert all(item["actual_mime_type"] == item["expected_mime_type"] for item in manifest["attachments"])
    assert all(item["valid_mime_type"] for item in manifest["attachments"])
    assert Path(manifest["manifest_path"]).exists()
    assert Path(manifest["manifest_html_path"]).exists()


def test_attachment_manifest_respects_size_limits(tmp_path):
    digest_dir = tmp_path / "digests"
    interactive = digest_dir / "latest_interactive_report.html"
    top5 = tmp_path / "nightly" / "latest_sp500_top5.html"
    _write(interactive, "x" * 20)
    _write(top5, "small")
    config = {
        "output": {"digest_dir": str(digest_dir), "latest_interactive_report": str(interactive)},
        "input_files": {"sp500_top5_html": str(top5)},
        "email_attachments": {
            "enabled": True,
            "max_total_attachment_mb": 1,
            "max_single_attachment_mb": 0.00001,
            "attach_interactive_report": True,
            "attach_html_reports": True,
            "attach_markdown_reports": False,
        },
    }

    manifest = build_attachment_manifest(config, sp500_mode=True, attach_reports=True, run_date="2026-06-01")

    skipped = {item["display_name"]: item["skipped_reason"] for item in manifest["attachments"] if not item["attached"]}
    assert skipped["Qavorel Research Console"] == "single_attachment_size_limit"
    assert any("skipped oversized attachment" in warning for warning in manifest["warnings"])


def test_sp500_nightly_attachment_manifest_includes_emerging_html_by_default(tmp_path):
    digest_dir = tmp_path / "digests"
    interactive = digest_dir / "latest_interactive_report.html"
    latest_digest = digest_dir / "latest_email_digest.html"
    movers = tmp_path / "nightly" / "latest_sp500_movers.html"
    picks = tmp_path / "nightly" / "latest_sp500_top_picks.html"
    emerging = tmp_path / "nightly" / "latest_emerging_leaders.html"
    diagnostics = tmp_path / "nightly" / "sp500_pick_gate_diagnostics.html"
    plans = tmp_path / "nightly" / "latest_research_plans.html"
    for path in (interactive, movers, picks, emerging, diagnostics, plans):
        _write(path)
    _write(
        latest_digest,
        '<html><body><div class="hero"><img src="cid:qavorel-sp500-banner" alt="Qavorel S&amp;P 500 Nightly Brief">'
        "<div>Generated June 1, 2026, 8:30 AM ET</div></div><main>Digest body</main></body></html>",
    )
    config = {
        "_emerging_leaders_enabled": True,
        "output": {"digest_dir": str(digest_dir), "latest_interactive_report": str(interactive), "latest_digest_html": str(latest_digest)},
        "input_files": {
            "sp500_movers_html": str(movers),
            "sp500_top_picks_html": str(picks),
            "emerging_leaders_html": str(emerging),
            "sp500_pick_gate_diagnostics_html": str(diagnostics),
            "research_plans_html": str(plans),
        },
        "email_attachments": {"enabled": True, "max_total_attachment_mb": 15, "max_single_attachment_mb": 8},
    }

    manifest = build_attachment_manifest(config, sp500_mode=True, sp500_nightly_mode=True, attach_reports=True, run_date="2026-06-01")

    filenames = [item["filename"] for item in manifest["attachments"] if item["attached"]]
    assert "Qavorel_Research_Console_Static_2026-06-01.html" in filenames
    assert "Qavorel_Emerging_Leaders_2026-06-01.html" in filenames
    static_console = next(item for item in manifest["attachments"] if item["filename"] == "Qavorel_Research_Console_Static_2026-06-01.html")
    assert static_console["actual_mime_type"] == "text/html"
    assert "<script" not in Path(static_console["packaged_path"]).read_text(encoding="utf-8").lower()
    nightly_report = next(item for item in manifest["attachments"] if item["filename"] == "Qavorel_SP500_Nightly_Brief_2026-06-01.html")
    nightly_html = Path(nightly_report["packaged_path"]).read_text(encoding="utf-8")
    hero = re.search(r'<div[^>]*class="[^"]*hero[^"]*"[^>]*>(.*?)</div>', nightly_html, flags=re.IGNORECASE | re.DOTALL)
    assert hero is not None
    hero_visible = _visible_text(hero.group(1))
    assert hero_visible == "Generated June 1, 2026, 8:30 AM ET"
    assert "Qavorel S&P 500 Nightly Brief" not in hero_visible
    assert "Top Movers" not in hero_visible


def test_sp500_nightly_attachment_manifest_skips_emerging_when_disabled(tmp_path):
    digest_dir = tmp_path / "digests"
    interactive = digest_dir / "latest_interactive_report.html"
    latest_digest = digest_dir / "latest_email_digest.html"
    movers = tmp_path / "nightly" / "latest_sp500_movers.html"
    picks = tmp_path / "nightly" / "latest_sp500_top_picks.html"
    emerging = tmp_path / "nightly" / "latest_emerging_leaders.html"
    for path in (interactive, latest_digest, movers, picks, emerging):
        _write(path)
    config = {
        "_emerging_leaders_enabled": False,
        "output": {"digest_dir": str(digest_dir), "latest_interactive_report": str(interactive), "latest_digest_html": str(latest_digest)},
        "input_files": {"sp500_movers_html": str(movers), "sp500_top_picks_html": str(picks), "emerging_leaders_html": str(emerging)},
        "email_attachments": {"enabled": True, "max_total_attachment_mb": 15, "max_single_attachment_mb": 8},
    }

    manifest = build_attachment_manifest(config, sp500_mode=True, sp500_nightly_mode=True, attach_reports=True, run_date="2026-06-01")

    filenames = [item["filename"] for item in manifest["attachments"] if item["attached"]]
    assert "Qavorel_Emerging_Leaders_2026-06-01.html" not in filenames
