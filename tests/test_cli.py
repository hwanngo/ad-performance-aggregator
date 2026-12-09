import subprocess
import sys
from pathlib import Path

import pytest

from ad_aggregator.cli import main

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HEADER = "campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA"

SAMPLE = """campaign_id,date,impressions,clicks,spend,conversions
CMP001,2025-01-01,12000,300,45.50,12
CMP002,2025-01-01,8000,120,28.00,4
CMP001,2025-01-02,14000,340,48.20,15
CMP003,2025-01-01,5000,60,15.00,3
CMP002,2025-01-02,8500,150,31.00,5
CMP004,2025-01-01,1000,90,12.00,0
CMP004,2025-01-02,oops,90,12.00,0
"""


def write_sample(tmp_path) -> Path:
    path = tmp_path / "ad_data.csv"
    path.write_text(SAMPLE)
    return path


def test_writes_both_reports(tmp_path):
    output = tmp_path / "results"

    exit_code = main(["--input", str(write_sample(tmp_path)), "--output", str(output)])

    assert exit_code == 0
    assert (output / "top10_ctr.csv").read_text().splitlines() == [
        HEADER,
        "CMP004,1000,90,12.00,0,0.0900,",
        "CMP001,26000,640,93.70,27,0.0246,3.47",
        "CMP002,16500,270,59.00,9,0.0164,6.56",
        "CMP003,5000,60,15.00,3,0.0120,5.00",
    ]
    assert (output / "top10_cpa.csv").read_text().splitlines() == [
        HEADER,
        "CMP001,26000,640,93.70,27,0.0246,3.47",
        "CMP003,5000,60,15.00,3,0.0120,5.00",
        "CMP002,16500,270,59.00,9,0.0164,6.56",
    ]


def test_top_option_limits_rows(tmp_path):
    output = tmp_path / "results"
    main(["--input", str(write_sample(tmp_path)), "--output", str(output), "--top", "1"])
    assert len((output / "top10_ctr.csv").read_text().splitlines()) == 2


def test_reports_skipped_rows(tmp_path, caplog):
    main(["--input", str(write_sample(tmp_path)), "--output", str(tmp_path / "out")])
    assert "1 malformed row(s) skipped" in caplog.text


def test_missing_input_returns_error_code(tmp_path, caplog):
    exit_code = main(["--input", str(tmp_path / "nope.csv"), "--output", str(tmp_path)])
    assert exit_code == 2
    assert "not found" in caplog.text


def test_header_only_input_returns_error_code(tmp_path, caplog):
    path = tmp_path / "header_only.csv"
    path.write_text(SAMPLE.splitlines()[0] + "\n")
    exit_code = main(["--input", str(path), "--output", str(tmp_path / "out")])
    assert exit_code == 2
    assert "no data rows" in caplog.text
    assert not (tmp_path / "out").exists()


def test_runs_as_script(tmp_path):
    output = tmp_path / "results"
    completed = subprocess.run(
        [
            sys.executable,
            "aggregator.py",
            "--input",
            str(write_sample(tmp_path)),
            "--output",
            str(output),
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert (output / "top10_cpa.csv").exists()


def test_invalid_memory_limit_is_an_argument_error(tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--input", str(write_sample(tmp_path)), "--memory-limit", "abc"])
    assert exit_info.value.code == 2
    assert "--memory-limit" in capsys.readouterr().err


def test_memory_limit_accepts_duckdb_units(tmp_path):
    output = tmp_path / "results"
    args = ["--input", str(write_sample(tmp_path)), "--output", str(output)]
    assert main([*args, "--memory-limit", "512MB"]) == 0
    assert main([*args, "--memory-limit", "1.5GiB"]) == 0
