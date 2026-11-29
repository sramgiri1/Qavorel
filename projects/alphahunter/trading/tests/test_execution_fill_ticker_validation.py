from __future__ import annotations

from projects.alphahunter.trading.execution_fill.execution_fill_engine import run_execution_fill
from projects.alphahunter.trading.execution_fill.execution_candidate_producers import ListExecutionCandidateProducer
from projects.alphahunter.trading.execution_fill.execution_fill_types import ExecutionFillRequest, ExecutionMode


def test_execution_fill_rejects_validation_failed_candidate():
    called = {"ticket": False}

    def ticket_builder(*args, **kwargs):
        called["ticket"] = True
        return {"ticket": "bad"}

    request = ExecutionFillRequest(
        run_id="test-run",
        profile_name="sandbox-5",
        execution_mode=ExecutionMode.SANDBOX_PLACE,
        target_ticket_count=1,
        quantity=10,
        market_sentiment_enabled=False,
        sector_sentiment_enabled=False,
        sentiment_check_required=False,
        max_total_candidates=5,
    )
    result = run_execution_fill(
        request,
        [],
        ticket_builder=ticket_builder,
        write_outputs=False,
        producers=[
            ListExecutionCandidateProducer(
                name="fixture_validation",
                source_pool="fixture",
                source_type="fixture",
                source_section="fixture",
                rows=[
                    {
                        "ticker": "AXGN",
                        "ticker_validation_status": {
                            "validation_status": "failed",
                            "fatal_errors": ["reward_risk_mismatch"],
                            "first_failed_rule": "reward_risk_mismatch",
                        },
                        "validation_failed": True,
                    }
                ],
            )
        ],
    )
    assert called["ticket"] is False
    assert result.execution_built_count == 0
    assert result.rejections[0]["primary_reason"].startswith("ticker_validation_failed")
    assert result.evidence[0].ticker_validation_status == "failed"
