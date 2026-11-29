from projects.alphahunter.nightly.directional_signals.signal_safety import SIGNAL_DISCLAIMER, run_signal_safety_checks


def _safe_payload():
    return {
        "summary": {"enabled": True},
        "signals": [
            {
                "ticker": "TEST",
                "signal": "BUY",
                "manual_confirmation_required": True,
                "no_trade_execution": True,
                "no_broker_integration": True,
                "disclaimer": SIGNAL_DISCLAIMER,
            }
        ],
        "disclaimer": SIGNAL_DISCLAIMER,
    }


def test_signal_safety_allows_signal_names():
    result = run_signal_safety_checks(_safe_payload())
    assert result["passed"] is True


def test_signal_safety_blocks_execution_language():
    payload = _safe_payload()
    payload["signals"][0]["signal_reason"] = "execute buy immediately"
    result = run_signal_safety_checks(payload)
    assert result["passed"] is False


def test_signal_safety_blocks_broker_order_fields():
    payload = _safe_payload()
    payload["signals"][0]["order_id"] = "abc"
    result = run_signal_safety_checks(payload)
    assert result["passed"] is False


def test_signal_safety_blocks_guaranteed_return_language():
    payload = _safe_payload()
    payload["signals"][0]["signal_reason"] = "guaranteed return"
    result = run_signal_safety_checks(payload)
    assert result["passed"] is False


def test_signal_safety_requires_manual_confirmation():
    payload = _safe_payload()
    payload["signals"][0]["manual_confirmation_required"] = False
    result = run_signal_safety_checks(payload)
    assert result["passed"] is False
