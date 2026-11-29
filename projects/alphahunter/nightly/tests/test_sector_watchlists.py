import json
import tempfile
from pathlib import Path

from projects.alphahunter.nightly.sector_watchlists.sector_mapper import load_sector_overrides, map_sector_group
from projects.alphahunter.nightly.sector_watchlists.sector_watchlist_builder import build_sector_watchlists
from projects.alphahunter.nightly.sector_watchlists.sector_watchlist_renderer import write_sector_watchlist_outputs


def test_sector_mapper_maps_known_context():
    assert map_sector_group({"industry": "Semiconductors"}) == "Semiconductors"
    assert map_sector_group({"industry": "Endpoint cybersecurity software"}) == "Cybersecurity"


def test_sector_overrides_are_applied():
    overrides = load_sector_overrides("projects/alphahunter/nightly/config/sector_overrides.csv")
    assert map_sector_group({"ticker": "HEI", "industry": ""}, overrides=overrides) == "Defense / Aerospace"
    assert map_sector_group({"ticker": "OKTA", "industry": ""}, overrides=overrides) == "Cybersecurity"


def test_sector_watchlist_builder_groups_and_links_catalysts():
    with tempfile.TemporaryDirectory() as tempdir:
        root = Path(tempdir)
        brain = root / "brain.json"
        signals = root / "signals.json"
        catalysts = root / "catalysts.json"
        out_json = root / "sector.json"
        out_md = root / "sector.md"
        out_summary = root / "sector_summary.json"
        _write(brain, [{"ticker": "NVDA", "company_name": "Nvidia", "score": 90, "confidence": 0.8, "sector": "Technology", "industry": "Semiconductors"}])
        _write(signals, {"signals": [{"ticker": "NVDA", "signal": "WATCH", "brain_v2_score": 90, "confidence": 0.8}]})
        _write(catalysts, {"catalysts": [{"ticker": "NVDA", "category": "ai_datacenter", "title": "AI data center demand update", "materiality_score": 0.8}]})
        config = {
            "input_files": {
                "brain_v2_top_25_json": str(brain),
                "directional_signals_json": str(signals),
                "news_catalysts_json": str(catalysts),
            },
            "output": {
                "sector_watchlists_json": str(out_json),
                "sector_watchlists_md": str(out_md),
                "sector_watchlist_summary_json": str(out_summary),
            },
        }
        payload = build_sector_watchlists(config)
        paths = write_sector_watchlist_outputs(payload, config)
        assert payload["summary"]["candidate_count"] == 1
        assert payload["items"][0]["sector_group"] in {"Semiconductors", "AI / Datacenter"}
        assert payload["items"][0]["catalyst_count"] == 1
        assert Path(paths["sector_watchlists_json"]).exists()
        assert Path(paths["sector_watchlists_md"]).exists()


def test_sector_watchlist_overrides_reduce_other_unknown():
    with tempfile.TemporaryDirectory() as tempdir:
        root = Path(tempdir)
        brain = root / "brain.json"
        signals = root / "signals.json"
        overrides = root / "overrides.csv"
        _write(brain, [{"ticker": "HEI", "company_name": "HEICO", "score": 80}, {"ticker": "OKTA", "company_name": "Okta", "score": 78}])
        _write(signals, {"signals": [{"ticker": "HEI", "signal": "WATCH"}, {"ticker": "OKTA", "signal": "WATCH"}]})
        overrides.write_text("ticker,sector_group,notes\nHEI,Defense / Aerospace,aerospace\nOKTA,Cybersecurity,identity\n", encoding="utf-8")
        config = {
            "input_files": {
                "brain_v2_top_25_json": str(brain),
                "directional_signals_json": str(signals),
                "sector_overrides_csv": str(overrides),
            }
        }
        payload = build_sector_watchlists(config)
        assert payload["summary"]["other_unknown_count"] == 0
        assert payload["summary"]["sector_overrides_applied"] == 2


def _write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")
