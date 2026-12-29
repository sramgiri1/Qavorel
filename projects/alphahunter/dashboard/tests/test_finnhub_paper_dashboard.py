from __future__ import annotations

import json
from pathlib import Path

from projects.alphahunter.dashboard.dashboard_state_builder import build_dashboard_state


def test_dashboard_prefers_finnhub_paper_positions(tmp_path: Path) -> None:
    root = tmp_path / "output"
    paper = root / "trading/finnhub_paper/latest_portfolio_performance_snapshot.json"
    paper.parent.mkdir(parents=True)
    paper.write_text(
        json.dumps(
            {
                "environment": "finnhub_paper",
                "source": "finnhub_paper",
                "portfolio": {"total_unrealized_pnl": 12.5, "total_return_pct": 1.1, "total_cost_basis": 1000, "total_current_value": 1012.5, "winners": 1, "losers": 0},
                "positions": [{"ticker": "NVDA", "quantity": 2, "entry_price": 100, "last_price": 106.25, "current_value": 212.5, "unrealized_pnl": 12.5, "return_pct": 6.25}],
            }
        ),
        encoding="utf-8",
    )
    sandbox = root / "trading/sandbox_paper/latest_portfolio_performance_snapshot.json"
    sandbox.parent.mkdir(parents=True)
    sandbox.write_text(json.dumps({"portfolio": {"total_unrealized_pnl": 1}, "positions": [{"ticker": "ABC", "quantity": 1}]}), encoding="utf-8")

    state = build_dashboard_state(data_mode="real_artifacts", artifact_root=root)
    payload = state.to_dict()
    tickers = [item["ticker"] for item in payload["portfolio"]["positions"]]
    sandbox_tickers = [item["ticker"] for item in payload["portfolio"]["sandboxPositions"]]
    assert "NVDA" in tickers
    assert "ABC" in sandbox_tickers
    assert payload["portfolio"]["source"] == "finnhub_paper"
    assert payload["portfolio"]["sandboxAvailable"] is True
    assert payload["home"]["open_positions"] == 1
