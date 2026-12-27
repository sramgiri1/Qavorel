"""Playwright fixtures for the Qavorel Command Center UI suite.

These tests skip cleanly when Playwright or Chromium is not installed so the
repo-wide pytest runner still passes in environments without browser deps.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard
from projects.alphahunter.dashboard.dashboard_server import QavorelDashboardServer, create_dashboard_server
from projects.alphahunter.dashboard.tests.ui.helpers import SESSION_TOKEN


DESKTOP_VIEWPORT = {"width": 1440, "height": 1000}


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "ui: Command Center headless browser tests")


def _playwright_skip_reason() -> str | None:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover - exercised when extra is absent
        return f"Playwright is not installed: {exc}"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            browser.close()
    except Exception as exc:  # pragma: no cover - exercised when Chromium is absent
        return f"Playwright Chromium is not available: {exc}"
    return None


@pytest.fixture(scope="session")
def playwright_browser() -> Iterator[Any]:
    reason = _playwright_skip_reason()
    if reason:
        pytest.skip(reason)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            yield browser
        finally:
            browser.close()


@dataclass
class PageDiagnostics:
    page_errors: list[str] = field(default_factory=list)
    console_errors: list[str] = field(default_factory=list)
    failed_requests: list[str] = field(default_factory=list)
    http_errors: list[str] = field(default_factory=list)

    def attach(self, page: Any, origin: str) -> None:
        page.add_init_script(
            """
            window.__qavorelCspViolations = [];
            document.addEventListener('securitypolicyviolation', (event) => {
              window.__qavorelCspViolations.push({
                blockedURI: event.blockedURI,
                violatedDirective: event.violatedDirective,
                sourceFile: event.sourceFile,
              });
            });
            """
        )
        page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        page.on(
            "console",
            lambda message: self.console_errors.append(f"{message.type}: {message.text}")
            if message.type == "error"
            else None,
        )
        page.on(
            "requestfailed",
            lambda request: self.failed_requests.append(f"{request.url} ({request.failure})")
            if request.url.startswith(origin)
            else None,
        )
        page.on(
            "response",
            lambda response: self.http_errors.append(f"HTTP {response.status} {response.url}")
            if response.status >= 400 and response.url.startswith(origin) and "/api/" not in response.url
            else None,
        )

    def csp_violations(self, page: Any) -> list[dict[str, Any]]:
        return list(page.evaluate("() => window.__qavorelCspViolations || []"))

    def assert_clean(self, page: Any) -> None:
        violations = self.csp_violations(page)
        assert self.page_errors == [], f"Uncaught page errors: {self.page_errors}"
        assert self.console_errors == [], f"console.error output: {self.console_errors}"
        assert self.failed_requests == [], f"Failed local asset requests: {self.failed_requests}"
        assert self.http_errors == [], f"Failed local HTTP responses: {self.http_errors}"
        assert violations == [], f"CSP violations: {violations}"


@dataclass
class CommandCenter:
    url: str
    origin: str
    token: str
    root: Path
    html_path: Path
    data_path: Path
    data: dict[str, Any]
    server: QavorelDashboardServer
    actions_enabled: bool
    diagnostics: PageDiagnostics
    page: Any

    def goto_screen(self, name: str) -> None:
        self.page.evaluate("(screen) => window.route(screen)", name)
        self.page.wait_for_selector(f'.screen.active[data-screen-label="{name}"]')

    def workspace_text(self) -> str:
        return self.page.locator("#workspace").inner_text()


def write_realistic_artifacts(root: Path) -> None:
    """Write a compact but realistic artifact tree for real-artifact UI coverage."""

    target = (date.today() + timedelta(days=1)).isoformat()
    _write_json(
        root / "trading/execution_fill/latest_execution_evidence.json",
        {
            "evidence": [
                {
                    "ticker": "MSFT",
                    "company_name": "Microsoft",
                    "sector": "Technology",
                    "source_pool": "fresh_quote_refreshed_setup",
                    "execution_eligibility": "eligible",
                    "quote_status": "fresh",
                    "news_gate_status": "passed",
                    "ohlcv_status": "fresh",
                    "trend_view": "Bullish",
                    "current_price": 420.5,
                },
                {
                    "ticker": "AAPL",
                    "company_name": "Apple Inc.",
                    "sector": "Technology",
                    "source_pool": "core_watchlist",
                    "execution_eligibility": "rejected",
                    "rejection_reason": "news_gate_stale",
                    "quote_status": "fresh",
                    "news_gate_status": "stale",
                    "ohlcv_status": "fresh",
                    "trend_view": "Neutral",
                    "current_price": 190.1,
                },
            ]
        },
    )
    _write_json(
        root / "trading/sandbox_paper/latest_portfolio_performance_snapshot.json",
        {
            "portfolio": {
                "total_cost_basis": 10000,
                "total_current_value": 10420,
                "total_unrealized_pnl": 420,
                "total_return_pct": 4.2,
                "winners": 1,
                "losers": 0,
            },
            "positions": [
                {
                    "ticker": "MSFT",
                    "quantity": 10,
                    "entry_price": 400,
                    "last_price": 420.5,
                    "current_value": 4205,
                    "unrealized_pnl": 205,
                    "return_pct": 5.12,
                    "sector_regime_label": "Supportive",
                }
            ],
        },
    )
    _write_json(
        root / "data/earnings_calendar/latest_earnings_summary.json",
        {
            "target_date": target,
            "summary_counts": {
                "events_found": 2,
                "candidates_considered": 2,
                "liquidity_passed": 1,
                "full_setup_plans_generated": 0,
                "news_checked": 1,
                "production_live_orders_placed": 0,
            },
        },
    )
    _write_json(
        root / "data/earnings_calendar/latest_earnings_candidates.json",
        {
            "target_date": target,
            "source": "nasdaq",
            "session": "all",
            "candidates": [
                {
                    "ticker": "AAPL",
                    "company_name": "Apple Inc.",
                    "report_date": target,
                    "report_time": "afterhours",
                    "liquidity_status": "passed",
                    "bucket": "setup_not_available",
                    "news_gate_status": "pending",
                    "current_price": 200,
                },
                {
                    "ticker": "LOWP",
                    "company_name": "Low Price Co",
                    "report_date": target,
                    "report_time": "unknown",
                    "liquidity_status": "failed",
                    "bucket": "blocked_low_price",
                    "current_price": 2,
                },
            ],
        },
    )
    _write_json(
        root / "data/earnings_calendar/latest_earnings_setup_diagnostics.json",
        {"attempts": [{"ticker": "AAPL", "setup_status": "failed", "missing_fields": ["entry zone"], "reason": "missing entry zone"}]},
    )
    _write_json(root / "nightly/sentiment/latest_market_sentiment.json", {"market_regime_label": "Constructive", "spy_return_1d": 0.4, "vix_level": 15})
    _write_json(root / "nightly/sentiment/latest_sector_sentiment.json", {"sectors": [{"sector_name": "Technology", "sector_sentiment_score": 22, "trend": "up"}]})
    _write_json(root / "nightly/market_pulse/latest_spy_live.json", {"symbol": "SPY", "price": 512.3, "change_pct": 0.35, "freshness_status": "fresh", "provider": "fixture"})
    _write_json(
        root / "nightly/market_pulse/latest_market_movers.json",
        {"movers": [{"rank": 1, "ticker": "NVDA", "company_name": "NVIDIA", "price": 130.2, "change_pct": 3.1, "freshness_status": "fresh", "catalyst_summary": "Fixture mover"}]},
    )


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def command_center_factory(tmp_path: Path, playwright_browser: Any) -> Iterator[Callable[..., CommandCenter]]:
    launched: list[tuple[QavorelDashboardServer, Any]] = []

    def _launch(
        *,
        actions_enabled: bool = True,
        data_mode: str = "mock_data",
        artifacts: str = "mock",
        action_dry_run: bool = True,
        token: str = SESSION_TOKEN,
    ) -> CommandCenter:
        root = tmp_path / f"output-{len(launched)}"
        dashboard_dir = root / "dashboard"
        dashboard_dir.mkdir(parents=True)
        artifact_root = root
        if artifacts == "realistic":
            write_realistic_artifacts(root)
            data_mode = "real_artifacts"
        elif artifacts == "empty":
            data_mode = "real_artifacts"
        outputs = generate_dashboard(
            output_dir=dashboard_dir,
            data_mode=data_mode,
            artifact_root=artifact_root,
            dashboard_actions_enabled=actions_enabled,
            dashboard_action_token=token if actions_enabled else "",
        )
        server = create_dashboard_server(
            port=0,
            output_root=root,
            actions_enabled=actions_enabled,
            session_token=token,
            action_dry_run=action_dry_run,
            auto_refresh_after_action=False,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        _, port = server.server_address
        origin = f"http://127.0.0.1:{port}"
        context = playwright_browser.new_context(viewport=DESKTOP_VIEWPORT)
        page = context.new_page()
        diagnostics = PageDiagnostics()
        diagnostics.attach(page, origin)
        url = f"{origin}/dashboard/latest_dashboard.html"
        page.goto(url, wait_until="networkidle")
        page.wait_for_selector("#workspace .screen.active")
        data = json.loads(Path(outputs["data"]).read_text(encoding="utf-8"))
        center = CommandCenter(
            url=url,
            origin=origin,
            token=token,
            root=root,
            html_path=Path(outputs["html"]),
            data_path=Path(outputs["data"]),
            data=data,
            server=server,
            actions_enabled=actions_enabled,
            diagnostics=diagnostics,
            page=page,
        )
        launched.append((server, context))
        return center

    try:
        yield _launch
    finally:
        for server, context in launched:
            try:
                context.close()
            except Exception:
                pass
            server.shutdown()
            server.server_close()


@pytest.fixture
def command_center(command_center_factory: Callable[..., CommandCenter]) -> CommandCenter:
    return command_center_factory()


@pytest.fixture
def monitor_center(command_center_factory: Callable[..., CommandCenter]) -> CommandCenter:
    return command_center_factory(actions_enabled=False)
