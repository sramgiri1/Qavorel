"""Load and summarize Qavorel artifacts for the local dashboard."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dashboard_config import ARTIFACT_ROOT, MOCK_DATA_PATH


SECRET_KEY_RE = re.compile(r"(token|secret|consumer|oauth|accountidkey|account_id_key|authorization)", re.IGNORECASE)
SECRET_VALUE_RE = re.compile(r"(?i)(oauth[_-]?token|consumer[_-]?secret|accountIdKey|-----BEGIN [A-Z ]+PRIVATE KEY-----)")


@dataclass
class ArtifactRecord:
    key: str
    path: str
    exists: bool
    status: str
    modified_at: str | None = None
    age_minutes: float | None = None
    data: Any = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


KEY_ARTIFACTS: dict[str, str] = {
    "automation_log": "automation/latest_automation_log.json",
    "email_digest": "automation/digests/latest_email_digest.html",
    "email_quality": "automation/email_quality/latest_email_quality.json",
    "execution_fill": "trading/execution_fill/latest_execution_fill.json",
    "execution_rejections": "trading/execution_fill/latest_execution_rejections.json",
    "execution_evidence": "trading/execution_fill/latest_execution_evidence.json",
    "execution_quality": "trading/execution_fill/latest_execution_fill_quality.json",
    "sandbox_orders": "trading/sandbox_paper/latest_sandbox_paper_orders.json",
    "sandbox_sell_preview": "trading/sandbox_paper/latest_sandbox_sell_preview.json",
    "sandbox_sell_orders": "trading/sandbox_paper/latest_sandbox_sell_orders.json",
    "portfolio_snapshot": "trading/sandbox_paper/latest_portfolio_performance_snapshot.json",
    "finnhub_paper_snapshot": "trading/finnhub_paper/latest_portfolio_performance_snapshot.json",
    "finnhub_paper_performance": "trading/finnhub_paper/latest_finnhub_paper_performance.json",
    "portfolio_attribution": "trading/sandbox_paper/latest_portfolio_attribution.json",
    "portfolio_learning_html": "trading/sandbox_paper/latest_portfolio_learning_report.html",
    "portfolio_sentiment": "trading/sandbox_paper/latest_portfolio_sentiment_attribution.json",
    "earnings_summary": "data/earnings_calendar/latest_earnings_summary.json",
    "earnings_candidates": "data/earnings_calendar/latest_earnings_candidates.json",
    "earnings_email_quality": "data/earnings_calendar/latest_earnings_email_quality.json",
    "earnings_setup_diagnostics": "data/earnings_calendar/latest_earnings_setup_diagnostics.json",
    "earnings_dashboard_state": "dashboard/earnings/latest_earnings_dashboard_state.json",
    "earnings_action_audit": "dashboard/earnings/latest_earnings_action_audit.json",
    "market_sentiment": "nightly/sentiment/latest_market_sentiment.json",
    "sector_sentiment": "nightly/sentiment/latest_sector_sentiment.json",
    "sentiment_gate": "nightly/sentiment/latest_sentiment_gate.json",
    "sentiment_diagnostics": "nightly/sentiment/latest_sentiment_diagnostics.json",
    "spy_live": "nightly/market_pulse/latest_spy_live.json",
    "index_snapshot": "nightly/market_pulse/latest_index_snapshot.json",
    "market_movers": "nightly/market_pulse/latest_market_movers.json",
    "market_losers": "nightly/market_pulse/latest_market_losers.json",
    "market_news": "nightly/market_pulse/latest_market_news.json",
    "sp500_news": "nightly/market_pulse/latest_sp500_news.json",
    "sector_news": "nightly/market_pulse/latest_sector_news.json",
    "market_pulse": "nightly/market_pulse/latest_market_pulse.json",
    "market_pulse_quality": "nightly/market_pulse/latest_market_pulse_quality.json",
    "home_refresh_status": "dashboard/home_refresh/latest_home_refresh_status.json",
    "profile_doctor": "automation/smart_profiles/latest_profile_doctor.json",
    "profile_resolution": "automation/smart_profiles/latest_profile_resolution.json",
    "profile_quality": "automation/smart_profiles/latest_profile_quality.json",
    "reliability_dashboard": "reliability/latest_reliability_dashboard.json",
    "dashboard_mockup_quality": "dashboard/mockups/qavorel_dashboard_mockup_quality.json",
    "dashboard_action_audit": "dashboard/actions/latest_dashboard_action_audit.json",
    "dashboard_action_status": "dashboard/actions/latest_dashboard_action_status.json",
    "dashboard_action_manifest": "dashboard/actions/latest_dashboard_action_manifest.json",
}


def load_json(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Dashboard JSON must be an object: {source}")
    return payload


def load_mock_data(path: str | Path = MOCK_DATA_PATH) -> dict[str, Any]:
    return load_json(path)


def load_dashboard_artifacts(
    *,
    artifact_root: str | Path = ARTIFACT_ROOT,
    stale_after_minutes: int = 240,
) -> dict[str, ArtifactRecord]:
    """Read supported dashboard artifacts.

    Missing and invalid files are returned as records, not raised, so the
    dashboard remains usable even when a workflow has never been run.
    """

    root = Path(artifact_root)
    records: dict[str, ArtifactRecord] = {}
    for key, relative in KEY_ARTIFACTS.items():
        records[key] = load_artifact_record(key, root / relative, root=root, stale_after_minutes=stale_after_minutes)
    records.update(load_ticker_analysis_records(root=root, stale_after_minutes=stale_after_minutes))
    return records


def load_artifact_record(
    key: str,
    path: str | Path,
    *,
    root: str | Path = ARTIFACT_ROOT,
    stale_after_minutes: int = 240,
) -> ArtifactRecord:
    source = Path(path)
    root_path = Path(root)
    display_path = relative_artifact_path(source, root=root_path)
    if not source.exists():
        return ArtifactRecord(key=key, path=display_path, exists=False, status="missing")
    modified_at, age_minutes = _file_age(source)
    status = "stale" if age_minutes is not None and age_minutes > stale_after_minutes else "fresh"
    if source.suffix.lower() != ".json":
        return ArtifactRecord(key=key, path=display_path, exists=True, status=status, modified_at=modified_at, age_minutes=age_minutes)
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except Exception as exc:
        return ArtifactRecord(key=key, path=display_path, exists=True, status="error", modified_at=modified_at, age_minutes=age_minutes, error=f"{type(exc).__name__}: {exc}")
    return ArtifactRecord(key=key, path=display_path, exists=True, status=status, modified_at=modified_at, age_minutes=age_minutes, data=redact_secrets(data))


def load_ticker_analysis_records(*, root: Path, stale_after_minutes: int = 240) -> dict[str, ArtifactRecord]:
    records: dict[str, ArtifactRecord] = {}
    ticker_root = root / "analysis" / "ticker"
    if not ticker_root.exists():
        records["ticker_reports"] = ArtifactRecord(key="ticker_reports", path=relative_artifact_path(ticker_root, root=root), exists=False, status="missing", data=[])
        return records
    tickers: list[dict[str, Any]] = []
    for ticker_dir in sorted([p for p in ticker_root.iterdir() if p.is_dir()]):
        ticker = ticker_dir.name.upper()
        analysis = load_artifact_record(f"ticker:{ticker}:analysis", ticker_dir / "latest_ticker_analysis.json", root=root, stale_after_minutes=stale_after_minutes)
        quality = load_artifact_record(f"ticker:{ticker}:quality", ticker_dir / "latest_ticker_analysis_quality.json", root=root, stale_after_minutes=stale_after_minutes)
        manifest = load_artifact_record(f"ticker:{ticker}:manifest", ticker_dir / "latest_ticker_attachment_manifest.json", root=root, stale_after_minutes=stale_after_minutes)
        report_html = ticker_dir / "latest_ticker_analysis.html"
        tear_sheet = next(iter(sorted((ticker_dir / "charts").glob("qavorel_*_ticker_tearsheet.png"))), None)
        payload = analysis.data if isinstance(analysis.data, dict) else {}
        tickers.append(
            {
                "ticker": ticker,
                "company": _first_nested_value(payload, [["company"], ["company_name"], ["name"], ["ticker_resolution", "company_name"]], default=ticker),
                "generated_at": _first_value(payload, ["generated_at", "as_of"], default=analysis.modified_at),
                "trend_view": _first_nested_value(payload, [["trend_view"], ["trendView"], ["trend_label"], ["verdict", "trend_view"]], default="Latest report available" if analysis.exists else "Missing"),
                "trade_action": _first_nested_value(payload, [["trade_action"], ["final_action_display"], ["final_action"], ["verdict", "setup_action"]], default="Review report"),
                "execution_readiness": _first_nested_value(payload, [["execution_readiness"], ["readiness"], ["readiness_status"], ["verdict", "execution_readiness"]], default="Analysis"),
                "current_price": _first_nested_value(payload, [["current_price"], ["price"], ["last_price"], ["quote", "current_price"], ["setup_plan", "current_price"]], default="--"),
                "setup_status": _first_nested_value(payload, [["setup_status"], ["setup_plan_status"], ["plan_status"], ["setup_plan", "plan_status"], ["setup_plan", "readiness_status"]], default="Unknown"),
                "news_gate": _first_nested_value(payload, [["news_gate_status"], ["news_gate"], ["latest_news_status"], ["news_catalyst", "news_gate_status"], ["news_catalyst", "status"]], default="Unknown"),
                "market_sentiment": _first_nested_value(payload, [["market_regime_label"], ["market_sentiment"], ["market_sentiment", "market_regime_label"]], default="Unknown"),
                "sector_sentiment": _first_nested_value(payload, [["sector_regime_label"], ["sector_sentiment"], ["sector_sentiment", "sector_regime_label"]], default="Unknown"),
                "quality_status": _status_from_quality(quality.data),
                "packaging_status": _status_from_quality(manifest.data),
                "report_href": relative_artifact_path(report_html, root=root) if report_html.exists() else "",
                "tearsheet_href": relative_artifact_path(tear_sheet, root=root) if tear_sheet else "",
                "status": analysis.status,
                "source_paths": [p for p in [analysis.path, quality.path, manifest.path] if p],
            }
        )
    records["ticker_reports"] = ArtifactRecord(
        key="ticker_reports",
        path=relative_artifact_path(ticker_root, root=root),
        exists=True,
        status="fresh" if tickers else "missing",
        data=tickers,
    )
    return records


def relative_artifact_path(path: str | Path | None, *, root: str | Path = ARTIFACT_ROOT) -> str:
    if path is None:
        return ""
    source = Path(path)
    try:
        return source.relative_to(Path(root)).as_posix()
    except ValueError:
        try:
            return source.relative_to(Path.cwd()).as_posix()
        except ValueError:
            return source.name


def redact_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if SECRET_KEY_RE.search(str(key)):
                redacted[key] = "***"
            else:
                redacted[key] = redact_secrets(item)
        return redacted
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    if isinstance(value, str):
        text = value.replace("AlphaHunter", "Qavorel")
        if SECRET_VALUE_RE.search(text):
            return "***"
        return text
    return value


def _file_age(path: Path) -> tuple[str, float]:
    modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    now = datetime.now(timezone.utc)
    return modified.replace(microsecond=0).isoformat().replace("+00:00", "Z"), round((now - modified).total_seconds() / 60, 2)


def _first_value(payload: dict[str, Any], keys: list[str], *, default: Any = None) -> Any:
    for key in keys:
        if key in payload and payload[key] not in (None, ""):
            return payload[key]
    return default


def _first_nested_value(payload: dict[str, Any], paths: list[list[str]], *, default: Any = None) -> Any:
    for path in paths:
        current: Any = payload
        for key in path:
            if not isinstance(current, dict):
                current = None
                break
            current = current.get(key)
        if current not in (None, ""):
            return current
    return default


def _status_from_quality(payload: Any) -> str:
    if not isinstance(payload, dict):
        return "unknown"
    if payload.get("status"):
        return str(payload.get("status"))
    errors = payload.get("errors") or payload.get("failures") or []
    warnings = payload.get("warnings") or []
    if errors:
        return "failed"
    if warnings:
        return "warning"
    return "ok"
