import json
from pathlib import Path

from projects.alphahunter.nightly.technical_performance.technical_performance_integration import run_technical_performance

from technical_performance_test_helpers import make_config, write_config_file


def test_technical_performance_records_zero_provider_calls(tmp_path):
    config = make_config(tmp_path)
    config_path = write_config_file(tmp_path, config)
    result = run_technical_performance(config_path)
    summary = json.loads(Path(config["output"]["latest_technical_performance_summary_json"]).read_text(encoding="utf-8"))
    event_store = json.loads(Path(config["output"]["technical_event_store_json"]).read_text(encoding="utf-8"))
    windows = json.loads(Path(config["output"]["technical_outcome_windows_json"]).read_text(encoding="utf-8"))

    assert result["provider_calls_made"] == 0
    assert result["fmp_calls_made"] == 0
    assert summary["provider_calls_made"] == 0
    assert summary["fmp_calls_made"] == 0
    assert event_store["provider_calls_made"] == 0
    assert windows["provider_calls_made"] == 0
    assert windows["fmp_calls_made"] == 0
