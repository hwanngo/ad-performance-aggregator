"""Streaming aggregation of the ad performance CSV with DuckDB.

DuckDB reads the file in parallel chunks and keeps only one running total per
campaign, so memory use does not grow with the file size. Only the per-campaign
totals (a few dozen rows) are returned to Python.
"""

import csv
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import duckdb

from ad_aggregator.metrics import CampaignStats

DEFAULT_THREADS = os.cpu_count() or 1
DEFAULT_MEMORY_LIMIT = "1GB"

# Spend is parsed as a fixed-point decimal so that summing ~27M values is exact.
COLUMN_TYPES = {
    "campaign_id": "VARCHAR",
    "date": "DATE",
    "impressions": "BIGINT",
    "clicks": "BIGINT",
    "spend": "DECIMAL(18, 6)",
    "conversions": "BIGINT",
}

_VALID_ROW = """
    campaign_id IS NOT NULL AND campaign_id <> ''
    AND date IS NOT NULL
    AND impressions >= 0 AND clicks >= 0 AND spend >= 0 AND conversions >= 0
    AND clicks <= impressions
"""

_AGGREGATE_QUERY = f"""
    SELECT
        CASE WHEN is_valid THEN campaign_id END AS campaign_id,
        count(*) AS row_count,
        sum(impressions) AS impressions,
        sum(clicks) AS clicks,
        sum(spend) AS spend,
        sum(conversions) AS conversions
    FROM (
        SELECT *, coalesce({_VALID_ROW}, false) AS is_valid
        FROM (
            SELECT * REPLACE (trim(campaign_id) AS campaign_id)
            FROM read_csv(
                $path,
                header = true,
                auto_detect = false,
                columns = $columns,
                ignore_errors = true,
                store_rejects = true
            )
        )
    )
    GROUP BY ALL
"""

_REJECTED_ROWS_QUERY = "SELECT count(DISTINCT (file_id, line)) FROM reject_errors"


class InputFileError(Exception):
    """The input file is missing, unreadable, lacks the expected columns or has no valid rows."""


@dataclass(frozen=True, slots=True)
class AggregationResult:
    campaigns: list[CampaignStats]
    rows_aggregated: int
    rows_skipped: int


def connect_duckdb(
    *, threads: int, memory_limit: str, temp_directory: Path
) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB connection with bounded threads and memory.

    If the memory limit is reached, DuckDB spills to ``temp_directory`` instead of failing.
    """
    return duckdb.connect(
        config={
            "threads": threads,
            "memory_limit": memory_limit,
            "temp_directory": str(temp_directory),
            "preserve_insertion_order": False,
        }
    )


def aggregate_csv(
    path: Path, *, threads: int = DEFAULT_THREADS, memory_limit: str = DEFAULT_MEMORY_LIMIT
) -> AggregationResult:
    """Sum impressions, clicks, spend and conversions per campaign.

    Campaign ids are trimmed. Rows that cannot be parsed, or that hold empty ids,
    negative numbers or more clicks than impressions, are skipped and counted in
    ``rows_skipped``. A file with no valid rows is an error.
    """
    columns = _columns_in_file_order(path)

    with (
        tempfile.TemporaryDirectory(prefix="ad_aggregator_") as spill_directory,
        connect_duckdb(
            threads=threads, memory_limit=memory_limit, temp_directory=Path(spill_directory)
        ) as connection,
    ):
        groups = connection.execute(
            _AGGREGATE_QUERY, {"path": str(path), "columns": columns}
        ).fetchall()
        (rejected_rows,) = connection.execute(_REJECTED_ROWS_QUERY).fetchone()

    campaigns = []
    rows_aggregated = 0
    invalid_rows = 0
    for campaign_id, row_count, impressions, clicks, spend, conversions in groups:
        if campaign_id is None:
            invalid_rows += row_count
            continue
        rows_aggregated += row_count
        campaigns.append(CampaignStats(campaign_id, impressions, clicks, spend, conversions))

    rows_skipped = invalid_rows + rejected_rows
    if rows_aggregated == 0 and rows_skipped == 0:
        raise InputFileError(f"{path}: no data rows after the header")
    if rows_aggregated == 0:
        raise InputFileError(f"{path}: no valid rows, {rows_skipped} malformed")

    campaigns.sort(key=lambda campaign: campaign.campaign_id)
    return AggregationResult(campaigns, rows_aggregated, rows_skipped)


def _columns_in_file_order(path: Path) -> dict[str, str]:
    """Map the file's header to DuckDB column types, validating required columns.

    Unknown extra columns are read as text under placeholder names and ignored.
    """
    header = _read_header(path)
    normalized = [name.strip() for name in header]

    missing = [name for name in COLUMN_TYPES if name not in normalized]
    if missing:
        raise InputFileError(f"{path}: missing required column(s): {', '.join(missing)}")
    duplicates = sorted({name for name in normalized if normalized.count(name) > 1})
    if duplicates:
        raise InputFileError(f"{path}: duplicate column(s): {', '.join(duplicates)}")

    return {
        name if name in COLUMN_TYPES else f"_ignored_{index}": COLUMN_TYPES.get(name, "VARCHAR")
        for index, name in enumerate(normalized)
    }


def _read_header(path: Path) -> list[str]:
    if not path.exists():
        raise InputFileError(f"{path}: file not found")
    if not path.is_file():
        raise InputFileError(f"{path}: not a file")
    try:
        with path.open(newline="", encoding="utf-8-sig") as file:
            header = next(csv.reader(file), None)
    except (OSError, UnicodeDecodeError) as error:
        raise InputFileError(f"{path}: cannot read header ({error})") from error
    if not header:
        raise InputFileError(f"{path}: file is empty")
    return header
