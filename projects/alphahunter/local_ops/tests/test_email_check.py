from projects.alphahunter.local_ops.email_check import EMAIL_ENV_KEYS, check_email_setup


def test_email_check_detects_missing_env_vars(monkeypatch):
    for key in EMAIL_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    result = check_email_setup()
    assert result["env"]["ALPHAHUNTER_SMTP_PASSWORD"] == "missing"


def test_email_check_does_not_print_secrets(monkeypatch):
    monkeypatch.setenv("ALPHAHUNTER_SMTP_PASSWORD", "fake-secret-value")
    result = check_email_setup()
    assert "fake-secret-value" not in str(result)
