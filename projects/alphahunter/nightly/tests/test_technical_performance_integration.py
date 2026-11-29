import json
from pathlib import Path

from projects.alphahunter.nightly.technical_performance.technical_performance_integration import run_technical_performance

from technical_performance_test_helpers import make_config, write_config_file


def test_technical_performance_integration_writes_outputs(tmp_path):
    config = make_config(tmp_path)
    config_path = write_config_file(tmp_path, config)
    result = run_technical_performance(config_path)

    assert result["provider_calls_made"] == 0
    assert result["fmp_calls_made"] == 0
    assert result["local_only_mode"] is True
    assert result["summary"]["events_total"] == 1
    assert result["summary"]["outcome_windows_total"] == 2
    for path in result["output_paths"].values():
        assert Path(path).exists()


def test_technical_performance_integration_deduplicates_second_run(tmp_path):
    config = make_config(tmp_path)
    config_path = write_config_file(tmp_path, config)
    first = run_technical_performance(config_path)
    second = run_technical_performance(config_path)

    assert first["summary"]["events_added_this_run"] == 1
    assert second["summary"]["events_added_this_run"] == 0
    assert second["summary"]["events_total"] == 1
