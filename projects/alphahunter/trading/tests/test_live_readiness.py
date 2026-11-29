from projects.alphahunter.trading import live_readiness


def test_live_readiness_writes_certificate(monkeypatch, tmp_path):
    monkeypatch.setattr(live_readiness, "OUT", tmp_path)
    monkeypatch.setattr(live_readiness, "run_profile_doctor", lambda: {"warnings": []})
    monkeypatch.setattr(
        live_readiness,
        "run_profile_preflight",
        lambda **kwargs: {
            "status": "passed",
            "production_token_status": {"present": True, "expired_after_midnight": False},
            "production_account_id_key_status": {"present": True},
            "errors": [],
        },
    )

    result = live_readiness.run_live_readiness_check()

    assert result["status"] == "completed"
    assert result["ready_for_live_canary"] is True
    assert result["live_profiles_remain_locked"] is True
    assert (tmp_path / "latest_live_readiness.json").exists()
    assert (tmp_path / "latest_live_readiness.html").exists()


def test_live_promotion_check_outputs_status(monkeypatch, tmp_path):
    monkeypatch.setattr(live_readiness, "OUT", tmp_path)
    monkeypatch.setattr(live_readiness, "PROMOTION_JSON", tmp_path / "latest_live_promotion_check.json")
    monkeypatch.setattr(live_readiness, "PROMOTION_HTML", tmp_path / "latest_live_promotion_check.html")
    monkeypatch.setattr(live_readiness, "_exists", lambda path: True)
    monkeypatch.setattr(live_readiness, "_preview_drill_passed", lambda: True)
    monkeypatch.setattr(live_readiness, "_no_place_passed", lambda: True)

    result = live_readiness.run_live_promotion_check()

    assert result["status"] == "completed"
    assert result["result"] == "ready_for_m27b_implementation"
    assert result["live_trading_locked"] is True
    assert (tmp_path / "latest_live_promotion_check.json").exists()
    assert (tmp_path / "latest_live_promotion_check.html").exists()
