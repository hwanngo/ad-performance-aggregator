"""Command-line entry point."""

import argparse
import logging
import re
import sys
import time
from pathlib import Path

import duckdb

from ad_aggregator.aggregate import (
    DEFAULT_MEMORY_LIMIT,
    DEFAULT_THREADS,
    InputFileError,
    aggregate_csv,
)
from ad_aggregator.ranking import top_by_cpa, top_by_ctr
from ad_aggregator.report import write_report

EXIT_OK = 0
EXIT_PROCESSING_ERROR = 1
EXIT_INPUT_ERROR = 2

CTR_REPORT = "top10_ctr.csv"
CPA_REPORT = "top10_cpa.csv"

logger = logging.getLogger("ad_aggregator")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aggregate ad performance by campaign and report the top campaigns "
        "by CTR (highest) and CPA (lowest)."
    )
    parser.add_argument("--input", required=True, type=Path, help="path to the input CSV file")
    parser.add_argument(
        "--output", default=Path("results"), type=Path, help="output directory (default: results)"
    )
    parser.add_argument(
        "--top", default=10, type=_positive_int, help="campaigns per report (default: 10)"
    )
    parser.add_argument(
        "--threads",
        default=DEFAULT_THREADS,
        type=_positive_int,
        help=f"worker threads (default: CPU cores, {DEFAULT_THREADS} here)",
    )
    parser.add_argument(
        "--memory-limit",
        default=DEFAULT_MEMORY_LIMIT,
        type=_memory_size,
        help=f"DuckDB memory cap before spilling to a temp dir (default: {DEFAULT_MEMORY_LIMIT})",
    )
    return parser.parse_args(argv)


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be a positive integer, got {value}")
    return number


_MEMORY_SIZE = re.compile(r"\d+(\.\d+)?\s*([KMGT]i?B|B)", re.IGNORECASE)


def _memory_size(value: str) -> str:
    if not _MEMORY_SIZE.fullmatch(value.strip()):
        raise argparse.ArgumentTypeError(f"expected a size such as 512MB or 2GB, got {value}")
    return value.strip()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    args = parse_args(argv)
    started = time.perf_counter()

    try:
        result = aggregate_csv(args.input, threads=args.threads, memory_limit=args.memory_limit)
    except InputFileError as error:
        logger.error("Error: %s", error)
        return EXIT_INPUT_ERROR
    except duckdb.Error as error:
        logger.error("Error while processing %s: %s", args.input, error)
        return EXIT_PROCESSING_ERROR

    try:
        args.output.mkdir(parents=True, exist_ok=True)
        write_report(args.output / CTR_REPORT, top_by_ctr(result.campaigns, args.top))
        write_report(args.output / CPA_REPORT, top_by_cpa(result.campaigns, args.top))
    except OSError as error:
        logger.error("Error writing reports to %s: %s", args.output, error)
        return EXIT_PROCESSING_ERROR

    logger.info(
        "Aggregated %d row(s) into %d campaign(s) in %.2fs",
        result.rows_aggregated,
        len(result.campaigns),
        time.perf_counter() - started,
    )
    if result.rows_skipped:
        logger.warning("Warning: %d malformed row(s) skipped", result.rows_skipped)
    logger.info("Reports written to %s", args.output)
    return EXIT_OK
