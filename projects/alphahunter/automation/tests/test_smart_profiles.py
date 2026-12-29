import os
from argparse import Namespace
from pathlib import Path

from projects.alphahunter.automation._runner_impl import main
from projects.alphahunter.automation.smart_profiles import profile_renderer
from projects.alphahunter.automation.smart_profiles import profile_preflight
from projects.alphahunter.automation.smart_profiles.profile_registry import get_profile, profile_names
from projects.alphahunter.automation.smart_profiles.profile_resolver import load_dotenv_for_smart_profile, resolve_smart_profile


def test_paper_5_research_scan_does_not_use_finnhub_as_universe_primary(tmp_path, monkeypatch):
    from projects.alphahunter.automation._runner_impl import _apply_market_data_provider_runtime

    args = _args("paper-5")
    resolve_smart_profile(args)
    config = {}
    monkeypatch.chdir(tmp_path)
    _apply_market_data_provider_runtime(args, config, "live")
    runtime = config.get("provider_config_file")
    assert runtime
    payload = __import__("json").loads(Path(runtime).read_text(encoding="utf-8"))
    assert payload["primary_provider"] == "yfinance"
    assert "finnhub" not in payload.get("fallback_providers", [])
    assert payload["enabled_providers"]["finnhub"]["enabled"] is False
    assert payload["etrade_market_data"]["enabled"] is False


def test_research_5_expands_core_flags():
    args = _args("research-5")
    resolution = resolve_smart_profile(args)

    assert resolution is not None
    assert resolution.execution_mode == "research_only"
    assert args.nightly_sp500 is True
    assert args.emerging_leaders is True
    assert args.provider_mode == "live"
    assert args.fill_mode == "research"
    assert args.continue_until_filled is True


def test_sandbox_preview_5_expands_preview_only_flow():
    args = _args("sandbox-preview-5")
    resolution = resolve_smart_profile(args)

    assert resolution is not None
    assert resolution.execution_mode == "sandbox_preview"
    assert args.sandbox_paper_ready_now is True
    assert getattr(args, "sandbox_paper_quantity", None) is None
    assert args.sandbox_paper_max_orders == 5
    assert args.sandbox_paper_preview_only is True
    assert args.send_sandbox_order_email is True


def test_sandbox_5_expands_place_flow_with_confirmation():
    args = _args("sandbox-5", confirm_sandbox_batch_place=True)
    resolution = resolve_smart_profile(args)

    assert resolution is not None
    assert resolution.execution_mode == "sandbox_place"
    assert not resolution.errors
    assert args.sandbox_paper_ready_now is True
    assert args.sandbox_paper_preview_only is False
    assert args.confirm_sandbox_batch_place is True


def test_sandbox_5_downgrades_without_confirmation():
    args = _args("sandbox-5")
    resolution = resolve_smart_profile(args)

    assert resolution is not None
    assert resolution.execution_mode == "sandbox_preview"
    assert resolution.downgraded_to_profile == "sandbox-preview-5"
    assert args.sandbox_paper_preview_only is True
    assert any("downgraded" in item for item in resolution.warnings)


def test_prod_preview_1_requires_confirmation_and_blocks_place():
    missing = resolve_smart_profile(_args("prod-preview-1"))
    confirmed = resolve_smart_profile(_args("prod-preview-1", confirm_production_preview=True))

    assert missing is not None
    assert "prod-preview-1 requires --confirm-production-preview." in missing.errors
    assert confirmed is not None
    assert confirmed.execution_mode == "production_preview"
    assert confirmed.order_plan["place_allowed"] is False
    assert confirmed.expanded_flags["production_preview_only"] is True
    assert confirmed.expanded_flags["prod_preview_source"] == "fresh-run-ready-now"
    assert confirmed.expanded_flags["prod_preview_quantity"] == 1
    assert confirmed.expanded_flags["prod_preview_max_candidates"] == 1
    assert confirmed.expanded_flags["sandbox_paper_ready_now"] is False


def test_prod_preview_explain_does_not_require_confirmation():
    assert main(["--smart-profile", "prod-preview-1", "--explain-profile"]) == 0


def test_locked_live_profiles_exist_and_fail_closed():
    canary = get_profile("live-canary-1")
    live_5 = get_profile("live-5")

    assert canary is not None and canary.locked is True
    assert live_5 is not None and live_5.locked is True
    assert main(["--smart-profile", "live-canary-1", "--confirm-live-canary"]) == 2
    assert main(["--smart-profile", "live-5", "--confirm-live-place"]) == 2


def test_unsafe_order_override_is_blocked():
    args = _args("sandbox-5", confirm_sandbox_batch_place=True, profile_override=["order_type=MARKET"])
    resolution = resolve_smart_profile(args)

    assert resolution is not None
    assert resolution.errors
    assert any("market/short order override blocked" in item["reason"] for item in resolution.blocked_overrides)


def test_env_autoload_reads_local_dotenv_without_overwriting(monkeypatch, tmp_path):
    monkeypatch.delenv("QAVOREL_FINNHUB_API_KEY", raising=False)
    (tmp_path / ".env").write_text("QAVOREL_FINNHUB_API_KEY=local-test-key\n", encoding="utf-8")

    loaded = load_dotenv_for_smart_profile(cwd=tmp_path)

    assert str(tmp_path / ".env") in loaded
    assert os.environ["QAVOREL_FINNHUB_API_KEY"] == "local-test-key"


def test_profile_reports_are_written(monkeypatch, tmp_path):
    monkeypatch.setattr(profile_renderer, "OUT", tmp_path)
    resolution = resolve_smart_profile(_args("sandbox-5", confirm_sandbox_batch_place=True))

    assert resolution is not None
    profile_renderer.write_profile_resolution(resolution)
    profile_renderer.write_profile_quality(resolution)

    assert (tmp_path / "latest_profile_resolution.json").exists()
    assert (tmp_path / "latest_profile_resolution.html").exists()
    assert (tmp_path / "latest_profile_quality.json").exists()
    assert (tmp_path / "latest_profile_quality.html").exists()


def test_list_smart_profiles_cli():
    assert "sandbox-5" in profile_names()
    assert "broker-setup-production" in profile_names()
    assert "broker-reauth-production" in profile_names()
    assert "live-readiness-check" in profile_names()
    assert "prod-preview-drill-1" in profile_names()
    assert "live-canary-dry-run" in profile_names()
    assert "live-promotion-check" in profile_names()
    assert "callback-status" in profile_names()
    assert "doctor" in profile_names()
    assert "reliability" in profile_names()
    assert main(["--list-smart-profiles"]) == 0


def test_profile_doctor_writes_reports(monkeypatch, tmp_path):
    monkeypatch.setattr(profile_preflight, "OUT", tmp_path)
    monkeypatch.setattr(profile_preflight, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(profile_preflight, "load_token", lambda *args, **kwargs: None)

    result = profile_preflight.run_profile_doctor()

    assert result["status"] == "completed"
    assert (tmp_path / "latest_profile_doctor.json").exists()
    assert (tmp_path / "latest_profile_doctor.html").exists()


def test_profile_preflight_detects_missing_production_token(monkeypatch, tmp_path):
    monkeypatch.setattr(profile_preflight, "OUT", tmp_path)
    monkeypatch.setattr(profile_preflight, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(profile_preflight, "load_token", lambda *args, **kwargs: None)
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_KEY", "key")
    monkeypatch.setenv("QAVOREL_ETRADE_PRODUCTION_CONSUMER_SECRET", "secret")

    result = profile_preflight.run_profile_preflight(profile_name="prod-preview-1", execution_mode="production_preview", auto_recover=False)

    assert result["status"] == "failed"
    assert any("Production OAuth access token is missing" in item for item in result["errors"])
    assert "broker-setup-production" in result["next_command"]


def test_profile_doctor_detects_marketaux_fallback_only(monkeypatch, tmp_path):
    monkeypatch.setattr(profile_preflight, "OUT", tmp_path / "smart")
    capability_dir = tmp_path / "projects/alphahunter/output/nightly/news_catalysts/marketaux"
    capability_dir.mkdir(parents=True)
    (capability_dir / "latest_marketaux_capabilities.json").write_text('{"recommended_mode":"fallback_only","last_probe_status":"endpoint_access_restricted"}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(profile_preflight, "load_dotenv_for_smart_profile", lambda: [])
    monkeypatch.setattr(profile_preflight, "load_token", lambda *args, **kwargs: None)

    result = profile_preflight.run_profile_doctor()

    assert result["marketaux_capability"]["status"] == "fallback_only"
    assert any("fallback_only" in item for item in result["warnings"])


def test_broker_setup_and_reauth_profiles_expand():
    setup = resolve_smart_profile(_args("broker-setup-production"))
    reauth = resolve_smart_profile(_args("broker-reauth-production"))
    readiness = resolve_smart_profile(_args("live-readiness-check"))
    reliability = resolve_smart_profile(_args("reliability"))

    assert setup is not None and setup.expanded_flags["broker_setup_production"] is True
    assert reauth is not None and reauth.expanded_flags["broker_reauth_production"] is True
    assert readiness is not None and readiness.expanded_flags["live_readiness_check"] is True
    assert reliability is not None and reliability.expanded_flags["reliability_check"] is True
    assert reliability.execution_mode == "research_only"


def test_explicit_cli_flag_overrides_profile_default():
    args = _args("earnings-tomorrow", earnings_date="2026-06-08")
    resolution = resolve_smart_profile(args, raw_argv=["--smart-profile", "earnings-tomorrow", "--earnings-date", "2026-06-08"])

    assert resolution is not None
    assert args.earnings_date == "2026-06-08"
    assert resolution.expanded_flags["earnings_date"] == "2026-06-08"
    assert resolution.user_overrides["earnings_date"] == "2026-06-08"


def test_m27a_profiles_expand_and_require_preview_confirmation():
    drill_missing = resolve_smart_profile(_args("prod-preview-drill-1"))
    drill = resolve_smart_profile(_args("prod-preview-drill-1", confirm_production_preview=True))
    dry_run = resolve_smart_profile(_args("live-canary-dry-run", confirm_production_preview=True))
    promotion = resolve_smart_profile(_args("live-promotion-check"))
    callback = resolve_smart_profile(_args("callback-status"))

    assert drill_missing is not None
    assert "prod-preview-drill-1 requires --confirm-production-preview." in drill_missing.errors
    assert drill is not None and drill.expanded_flags["production_preview_profile"] == "prod-preview-drill-1"
    assert dry_run is not None and dry_run.expanded_flags["production_preview_profile"] == "live-canary-dry-run"
    assert dry_run.expanded_flags["live_canary_dry_run"] is True
    assert promotion is not None and promotion.expanded_flags["live_promotion_check"] is True
    assert callback is not None and callback.expanded_flags["callback_status"] is True


def test_prod_preview_preflight_failure_happens_before_scanner(monkeypatch):
    calls = []

    def fake_preflight(**kwargs):
        return {"status": "failed", "errors": ["Production OAuth access token is missing."], "broker_call_occurred": False}

    monkeypatch.setattr("projects.alphahunter.automation._runner_impl.run_profile_preflight", fake_preflight)
    monkeypatch.setattr("projects.alphahunter.automation._runner_impl.run_command", lambda *args, **kwargs: calls.append(args) or (_ for _ in ()).throw(AssertionError("scanner should not run")))
    result = main(["--smart-profile", "prod-preview-1", "--confirm-production-preview"])

    assert result == 2
    assert calls == []


def _args(profile: str, **kwargs):
    base = {
        "smart_profile": profile,
        "profile_override": [],
        "profile_config": None,
        "confirm_sandbox_batch_place": False,
        "confirm_sandbox_sell": False,
        "confirm_production_preview": False,
        "confirm_live_canary": False,
        "confirm_live_place": False,
        "etrade_quote_env": "production",
    }
    base.update(kwargs)
    return Namespace(**base)
