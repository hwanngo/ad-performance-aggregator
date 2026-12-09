import random
from collections import defaultdict
from decimal import Decimal

import pytest

from ad_aggregator.aggregate import (
    DEFAULT_MEMORY_LIMIT,
    DEFAULT_THREADS,
    InputFileError,
    aggregate_csv,
    connect_duckdb,
)
from ad_aggregator.metrics import CampaignStats

HEADER = "campaign_id,date,impressions,clicks,spend,conversions"


def write_csv(tmp_path, lines: list[str], newline: str = "\n", name: str = "ads.csv"):
    path = tmp_path / name
    path.write_bytes((newline.join(lines) + newline).encode())
    return path


def by_id(result) -> dict[str, CampaignStats]:
    return {campaign.campaign_id: campaign for campaign in result.campaigns}


def test_sums_metrics_per_campaign(tmp_path):
    path = write_csv(
        tmp_path,
        [
            HEADER,
            "CMP001,2025-01-01,12000,300,45.50,12",
            "CMP002,2025-01-01,8000,120,28.00,4",
            "CMP001,2025-01-02,14000,340,48.20,15",
        ],
    )
    result = aggregate_csv(path)
    assert by_id(result) == {
        "CMP001": CampaignStats("CMP001", 26000, 640, Decimal("93.70"), 27),
        "CMP002": CampaignStats("CMP002", 8000, 120, Decimal("28.00"), 4),
    }
    assert result.rows_aggregated == 3
    assert result.rows_skipped == 0


def test_handles_crlf_line_endings(tmp_path):
    path = write_csv(tmp_path, [HEADER, "CMP001,2025-01-01,10,1,0.10,1"], newline="\r\n")
    assert by_id(aggregate_csv(path))["CMP001"].spend == Decimal("0.10")


def test_spend_sum_is_exact(tmp_path):
    lines = [HEADER] + ["CMP001,2025-01-01,1,1,0.10,1"] * 1000
    path = write_csv(tmp_path, lines)
    assert by_id(aggregate_csv(path))["CMP001"].spend == Decimal("100.00")


def test_accepts_columns_in_any_order(tmp_path):
    path = write_csv(
        tmp_path,
        ["spend,conversions,campaign_id,clicks,date,impressions", "5.25,2,CMP009,7,2025-01-01,70"],
    )
    assert by_id(aggregate_csv(path)) == {
        "CMP009": CampaignStats("CMP009", 70, 7, Decimal("5.25"), 2)
    }


def test_skips_malformed_rows_and_counts_them(tmp_path):
    path = write_csv(
        tmp_path,
        [
            HEADER,
            "CMP001,2025-01-01,100,10,5.00,1",
            "CMP001,2025-01-01,abc,10,5.00,1",  # non-numeric
            "CMP001,2025-01-01,100,10",  # missing columns
            "CMP001,2025-01-01,100,10,5.00,1,extra",  # too many columns
            "CMP001,not-a-date,100,10,5.00,1",  # bad date
            "CMP001,2025-01-01,-100,10,5.00,1",  # negative value
            ",2025-01-01,100,10,5.00,1",  # missing campaign id
            "CMP001,2025-01-01,100,,5.00,1",  # missing number
            "CMP001,2025-01-01,10,11,5.00,1",  # more clicks than impressions
        ],
    )
    result = aggregate_csv(path)
    assert by_id(result) == {"CMP001": CampaignStats("CMP001", 100, 10, Decimal("5.00"), 1)}
    assert result.rows_aggregated == 1
    assert result.rows_skipped == 8


def test_header_only_file_raises(tmp_path):
    with pytest.raises(InputFileError, match="no data rows"):
        aggregate_csv(write_csv(tmp_path, [HEADER]))


def test_file_without_valid_rows_raises(tmp_path):
    path = write_csv(tmp_path, [HEADER, "CMP001,2025-01-01,oops,1,1.00,1", ",,,,,"])
    with pytest.raises(InputFileError, match="no valid rows, 2 malformed"):
        aggregate_csv(path)


def test_missing_file_raises(tmp_path):
    with pytest.raises(InputFileError, match="not found"):
        aggregate_csv(tmp_path / "missing.csv")


def test_directory_raises(tmp_path):
    with pytest.raises(InputFileError, match="not a file"):
        aggregate_csv(tmp_path)


def test_empty_file_raises(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")
    with pytest.raises(InputFileError, match="empty"):
        aggregate_csv(path)


def test_missing_required_column_raises(tmp_path):
    path = write_csv(
        tmp_path, ["campaign_id,date,impressions,clicks,spend", "CMP1,2025-01-01,1,1,1"]
    )
    with pytest.raises(InputFileError, match="conversions"):
        aggregate_csv(path)


def test_matches_reference_implementation_on_random_data(tmp_path):
    rng = random.Random(42)
    lines = [HEADER]
    expected: dict[str, list] = defaultdict(lambda: [0, 0, Decimal(0), 0])
    for _ in range(5000):
        campaign_id = f"CMP{rng.randint(1, 30):03d}"
        impressions = rng.randint(0, 50000)
        clicks = rng.randint(0, impressions)
        spend = Decimal(rng.randint(0, 500000)) / 100
        conversions = rng.randint(0, 50)
        lines.append(f"{campaign_id},2025-03-01,{impressions},{clicks},{spend},{conversions}")
        totals = expected[campaign_id]
        totals[0] += impressions
        totals[1] += clicks
        totals[2] += spend
        totals[3] += conversions

    result = aggregate_csv(write_csv(tmp_path, lines, newline="\r\n"))

    assert by_id(result) == {
        campaign_id: CampaignStats(campaign_id, *totals) for campaign_id, totals in expected.items()
    }


def test_connection_applies_resource_settings(tmp_path):
    with connect_duckdb(threads=2, memory_limit="512MB", temp_directory=tmp_path) as connection:
        settings = dict(
            connection.execute(
                "SELECT name, value FROM duckdb_settings() "
                "WHERE name IN ('threads', 'memory_limit', 'temp_directory')"
            ).fetchall()
        )
    assert settings["threads"] == "2"
    assert settings["memory_limit"] in {"512.0 MiB", "488.2 MiB"}
    assert settings["temp_directory"] == str(tmp_path)


def test_default_resource_settings_are_explicit():
    assert DEFAULT_THREADS >= 1
    assert DEFAULT_MEMORY_LIMIT == "1GB"


def test_campaign_ids_are_trimmed(tmp_path):
    path = write_csv(
        tmp_path, [HEADER, "CMP001,2025-01-01,10,1,1.00,1", " CMP001 ,2025-01-01,10,1,1.00,1"]
    )
    assert by_id(aggregate_csv(path)) == {
        "CMP001": CampaignStats("CMP001", 20, 2, Decimal("2.00"), 2)
    }


def test_blank_campaign_id_is_malformed(tmp_path):
    path = write_csv(
        tmp_path, [HEADER, "CMP001,2025-01-01,10,1,1.00,1", "   ,2025-01-01,10,1,1.00,1"]
    )
    assert aggregate_csv(path).rows_skipped == 1
