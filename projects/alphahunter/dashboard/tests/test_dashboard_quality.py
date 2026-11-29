from __future__ import annotations

from pathlib import Path

from projects.alphahunter.dashboard.dashboard_quality import run_dashboard_quality
from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard_mockup


def test_dashboard_quality_passes_generated_mockup(tmp_path: Path) -> None:
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    quality = run_dashboard_quality(html_path=outputs["html"], js_path=outputs["js"], write=False)

    assert quality["status"] == "passed"
    failed = [item["name"] for item in quality["checks"] if item["status"] == "failed"]
    assert not failed


def test_dashboard_has_no_direct_broker_or_shell_execution_surface(tmp_path: Path) -> None:
    outputs = generate_dashboard_mockup(output_dir=tmp_path)
    combined = (
        Path(outputs["html"]).read_text(encoding="utf-8")
        + "\n"
        + Path(outputs["js"]).read_text(encoding="utf-8")
        + "\n"
        + Path(outputs["data"]).read_text(encoding="utf-8")
    )

    forbidden = [
        "/orders/place",
        "/orders/preview",
        "apisb.etrade.com",
        "api.etrade.com",
        "oauth/access_token",
        "oauth/request_token",
        "consumer_secret",
        "oauth_token",
        "accountIdKey",
        "AlphaHunter",
        "file://",
        "/Users/",
        "child_process",
        "eval(",
        "Function(",
    ]
    for token in forbidden:
        assert token not in combined
