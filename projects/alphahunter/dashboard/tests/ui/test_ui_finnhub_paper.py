from __future__ import annotations

import json
from pathlib import Path


def test_command_center_shows_finnhub_paper_positions(command_center_factory) -> None:
    center = command_center_factory(artifacts="realistic")
    paper = Path(center.root) / "trading/finnhub_paper/latest_portfolio_performance_snapshot.json"
    paper.parent.mkdir(parents=True, exist_ok=True)
    paper.write_text(
        json.dumps(
            {
                "environment": "finnhub_paper",
                "portfolio": {
                    "total_cost_basis": 200,
                    "total_current_value": 212,
                    "total_unrealized_pnl": 12,
                    "total_return_pct": 6,
                    "winners": 1,
                    "losers": 0,
                    "fill_assumption_note": "Finnhub paper fills are simulated from last price plus slippage.",
                },
                "positions": [
                    {
                        "ticker": "NVDA",
                        "quantity": 2,
                        "entry_price": 100,
                        "last_price": 106,
                        "current_value": 212,
                        "unrealized_pnl": 12,
                        "return_pct": 6,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    # Rebuild dashboard state from the artifact root used by the factory.
    from projects.alphahunter.dashboard.dashboard_renderer import generate_dashboard

    generate_dashboard(output_dir=center.html_path.parent, data_mode="real_artifacts", artifact_root=center.root)
    center.page.reload()
    center.goto_screen("portfolio")
    text = center.workspace_text()
    assert "NVDA" in text
    assert "Finnhub paper holdings" in text
    assert "Sandbox positions" in text
    assert "MSFT" in text
    center.diagnostics.assert_clean(center.page)
