from __future__ import annotations

from pathlib import Path

from projects.alphahunter.dashboard.tests.ui.conftest import CommandCenter


def _visual_tickers(center: CommandCenter, grid_id: str, selector: str) -> list[str]:
    return center.page.evaluate(
        """({gridId, selector}) => {
          const rows = Array.from(document.querySelectorAll(`#${gridId} .ag-pinned-left-cols-container .ag-row`));
          rows.sort((a, b) => Number(a.getAttribute('row-index')) - Number(b.getAttribute('row-index')));
          return rows.map((row) => {
            const node = row.querySelector(selector);
            return ((node && node.textContent) || row.textContent || '').trim().split('\\n')[0];
          });
        }""",
        {"gridId": grid_id, "selector": selector},
    )


def _research_tickers(center: CommandCenter) -> list[str]:
    return _visual_tickers(center, "researchGrid", ".tick-cell strong")


def test_research_ag_grid_initializes_with_rows_and_columns(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("research")
    page.wait_for_selector("#researchGrid .ag-root")
    assert page.locator("#researchGrid").evaluate("el => getComputedStyle(el).display") != "none"
    assert page.locator("#researchGridFallback").evaluate("el => getComputedStyle(el).display") == "none"
    headers = [text.lower() for text in page.locator("#researchGrid .ag-header-cell-text").all_inner_texts()]
    assert "ticker" in headers
    assert "research action" in headers
    assert "execution readiness" in headers
    tickers = _research_tickers(command_center)
    assert "GPN" in tickers
    assert len(tickers) >= 6
    command_center.diagnostics.assert_clean(page)


def test_research_quick_filter_sort_and_clear(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("research")
    page.wait_for_selector("#researchGrid .ag-root")
    page.fill("#researchQuickFilter", "GPN")
    page.wait_for_function("() => document.querySelectorAll('#researchGrid .ag-center-cols-container .ag-row').length === 1")
    assert _research_tickers(command_center) == ["GPN"]

    page.click("#researchClearFilters")
    page.wait_for_function("() => document.querySelectorAll('#researchGrid .ag-center-cols-container .ag-row').length >= 6")
    page.click('#researchGrid .ag-header-cell[col-id="ticker"]')
    page.wait_for_function(
        """() => document.querySelector('#researchGrid .ag-header-cell[col-id="ticker"]')?.getAttribute('aria-sort') === 'ascending'"""
    )
    sorted_tickers = _research_tickers(command_center)
    assert sorted_tickers == sorted(sorted_tickers)

    page.click("#researchAdvancedFilters")
    page.wait_for_selector("#researchGrid .ag-floating-filter")
    assert page.locator("#researchGrid .ag-floating-filter").count() >= 1
    command_center.diagnostics.assert_clean(page)


def test_research_row_click_opens_evidence_drawer(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("research")
    page.wait_for_selector("#researchGrid .ag-center-cols-container .ag-row")
    page.locator("#researchGrid .ag-center-cols-container .ag-row").first.click()
    drawer = page.locator("#researchEvidenceDrawer")
    drawer.wait_for(state="visible")
    assert "Evidence" in drawer.inner_text()
    page.click("#closeResearchDrawer")
    assert drawer.evaluate("el => getComputedStyle(el).display") == "none"


def test_research_csv_export_uses_real_newlines(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("research")
    with page.expect_download() as download_info:
        page.click("#researchExportCsv")
    download = download_info.value
    content = Path(download.path()).read_text(encoding="utf-8")
    lines = content.splitlines()
    assert len(lines) >= 2
    assert lines[0].startswith('"Ticker"')
    assert "GPN" in content


def test_portfolio_ag_grid_filter_and_sort(command_center: CommandCenter) -> None:
    page = command_center.page
    command_center.goto_screen("portfolio")
    page.wait_for_selector("#portfolioGrid .ag-root")
    tickers = _visual_tickers(command_center, "portfolioGrid", ".tick")
    assert "GOOGL" in tickers
    assert "NVDA" in tickers
    page.fill("#portfolioQuickFilter", "NVDA")
    page.wait_for_function("() => document.querySelectorAll('#portfolioGrid .ag-center-cols-container .ag-row').length === 1")
    assert page.locator("#portfolioPositionsCount").inner_text().startswith("1 of")
    page.click("#portfolioClearFilters")
    page.wait_for_function("() => document.querySelectorAll('#portfolioGrid .ag-center-cols-container .ag-row').length >= 3")
    page.click('#portfolioGrid .ag-header-cell[col-id="ticker"]')
    page.wait_for_function(
        """() => document.querySelector('#portfolioGrid .ag-header-cell[col-id="ticker"]')?.getAttribute('aria-sort') === 'ascending'"""
    )
    sorted_tickers = _visual_tickers(command_center, "portfolioGrid", ".tick")
    assert sorted_tickers == sorted(sorted_tickers)
    command_center.diagnostics.assert_clean(page)
