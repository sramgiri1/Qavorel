"""Research context assembly for AlphaHunter agents."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent_exceptions import ResearchContextError
from agent_io import read_json, resolve_path


POLICY_FILES = {
    "risk_policy": "projects/alphahunter/risk_policy.md",
    "compliance_policy": "projects/alphahunter/compliance_policy.md",
    "human_approval_policy": "projects/alphahunter/human_approval_policy.md",
}


def _read_text(path: str) -> str:
    return resolve_path(path).read_text(encoding="utf-8")


def _signals_for_ticker(signals: list[dict[str, Any]], ticker: str) -> list[dict[str, Any]]:
    return [signal for signal in signals if signal.get("ticker") == ticker]


def _score_for_ticker(scores: list[dict[str, Any]], ticker: str) -> dict[str, Any] | None:
    return next((score for score in scores if score.get("ticker") == ticker), None)


def _evidence_path_from_index(index: dict[str, Any], ticker: str, package_dir: str | Path) -> Path | None:
    for package in index.get("packages", []):
        if package.get("ticker") == ticker:
            return Path(package.get("json_path") or resolve_path(package_dir) / f"{ticker}_evidence.json")
    candidate = resolve_path(package_dir) / f"{ticker}_evidence.json"
    return candidate if candidate.exists() else None


class ResearchContextBuilder:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.scores = read_json(config["score_file"])
        self.top_scores = read_json(config["top_score_file"])
        self.signals = read_json(config["signal_file"])
        self.evidence_index = read_json(config["evidence_index_file"])
        self.backtest_summary = read_json(config["backtest_summary_file"])
        self.backtest_result = read_json(config["backtest_result_file"])
        self.policies = {name: _read_text(path) for name, path in POLICY_FILES.items()}

    def build_global_context(self) -> dict[str, Any]:
        return {
            "scores": self.scores,
            "top_scores": self.top_scores,
            "signals": self.signals,
            "evidence_index": self.evidence_index,
            "backtest_summary": self.backtest_summary,
            "backtest_result": self.backtest_result,
            "policies": self.policies,
            "config": self.config,
        }

    def build_ticker_context(self, ticker: str) -> dict[str, Any]:
        score = _score_for_ticker(self.scores, ticker)
        if not score:
            raise ResearchContextError(f"Missing score for ticker {ticker}")
        evidence_path = _evidence_path_from_index(self.evidence_index, ticker, self.config["evidence_package_dir"])
        if not evidence_path or not evidence_path.exists():
            raise ResearchContextError(f"Missing evidence package for ticker {ticker}")
        evidence_package = read_json(evidence_path)
        ticker_signals = _signals_for_ticker(self.signals, ticker)
        risk_penalty = _risk_penalty(score)
        return {
            "ticker": ticker,
            "company_id": score.get("company_id"),
            "company_name": _company_name_from_evidence(evidence_package, ticker),
            "score": score,
            "signals": ticker_signals,
            "signals_by_name": {signal["signal_name"]: signal for signal in ticker_signals},
            "evidence_package": evidence_package,
            "evidence_package_path": str(evidence_path),
            "source_references": evidence_package.get("source_references", []),
            "missing_data": evidence_package.get("missing_data", []),
            "backtest_summary": self.backtest_summary,
            "backtest_result": self.backtest_result,
            "risk_penalty": risk_penalty,
            "policies": self.policies,
            "limitations": [] if self.backtest_summary else ["Backtest context unavailable."],
        }


def _risk_penalty(score: dict[str, Any]) -> float:
    for note in score.get("notes", []):
        if note.startswith("risk_penalty="):
            try:
                return float(note.split("=", 1)[1])
            except ValueError:
                return 0.0
    for component in score.get("component_scores", []):
        if component.get("component_name") == "risk_penalty":
            return float(component.get("score", 0))
    return 0.0


def _company_name_from_evidence(evidence_package: dict[str, Any], ticker: str) -> str:
    for source in evidence_package.get("source_references", []):
        title = source.get("title", "")
        if ticker in title:
            return title
    return f"{ticker} research candidate"
