from projects.alphahunter.nightly.core_watchlist.quality_scoring import score_quality


def test_quality_scoring_handles_missing_fundamentals():
    score = score_quality({}, {})
    assert score.score >= 0
    assert "missing optional fundamentals" in score.warnings
