from projects.alphahunter.local_ops.provider_check import check_provider_setup


def test_provider_check_detects_fmp_missing_status(monkeypatch):
    monkeypatch.delenv("ALPHAHUNTER_FMP_API_KEY", raising=False)
    result = check_provider_setup()
    assert result["env"]["ALPHAHUNTER_FMP_API_KEY"] == "missing"


def test_provider_check_does_not_print_api_key(monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_FMP_API_KEY", "fake-secret-value")
    result = check_provider_setup()
    assert "fake-secret-value" not in str(result)
