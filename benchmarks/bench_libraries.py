"""Compare data libraries on the same per-campaign aggregation of the real input file.

Each run is a fresh child process, so wall time includes interpreter start-up and imports,
and peak memory is the child's own peak RSS as measured by the kernel.

Usage: uv run python benchmarks/bench_libraries.py data/ad_data.csv [--runs 3]
Writes the result table to benchmarks/library_benchmark.md.
"""

import argparse
import inspect
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from decimal import Decimal
from pathlib import Path

from environment import describe, peak_rss_mb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORT = Path(__file__).resolve().parent / "library_benchmark.md"
METRICS = ["impressions", "clicks", "spend", "conversions"]
CSV_TYPES = (
    "{'campaign_id': 'VARCHAR', 'date': 'DATE', 'impressions': 'BIGINT', 'clicks': 'BIGINT', "
    "'spend': 'DECIMAL(18, 6)', 'conversions': 'BIGINT'}"
)

# Each function returns {campaign_id: [impressions, clicks, spend, conversions]}.


def pandas_chunks(csv_path: str, _: str) -> dict:
    import pandas as pd

    dtypes = {"campaign_id": "string", "impressions": "int64", "clicks": "int64"}
    dtypes |= {"spend": "float64", "conversions": "int64"}
    totals = None
    for chunk in pd.read_csv(
        csv_path, dtype=dtypes, usecols=["campaign_id", *METRICS], chunksize=2_000_000
    ):
        part = chunk.groupby("campaign_id")[METRICS].sum()
        totals = part if totals is None else totals.add(part, fill_value=0)
    return {cid: list(row) for cid, row in totals.iterrows()}


def polars_streaming(csv_path: str, _: str) -> dict:
    import polars as pl

    schema = {
        "campaign_id": pl.String,
        "date": pl.Date,
        "impressions": pl.Int64,
        "clicks": pl.Int64,
        "spend": pl.Decimal(18, 6),
        "conversions": pl.Int64,
    }
    result = (
        pl.scan_csv(csv_path, schema=schema)
        .group_by("campaign_id")
        .agg(pl.col(METRICS).sum())
        .collect(engine="streaming")
    )
    return {row[0]: list(row[1:]) for row in result.iter_rows()}


def duckdb_csv(csv_path: str, _: str) -> dict:
    import duckdb

    rows = duckdb.execute(
        f"SELECT campaign_id, sum(impressions), sum(clicks), sum(spend), sum(conversions) "
        f"FROM read_csv($path, header = true, auto_detect = false, columns = {CSV_TYPES}) "
        f"GROUP BY campaign_id",
        {"path": csv_path},
    ).fetchall()
    return {row[0]: list(row[1:]) for row in rows}


def parquet_convert(csv_path: str, parquet_path: str) -> dict:
    import duckdb

    duckdb.sql(
        f"SELECT * FROM read_csv($csv, header = true, auto_detect = false, columns = {CSV_TYPES})",
        params={"csv": csv_path},
    ).write_parquet(parquet_path)
    return {}


def parquet_query(_: str, parquet_path: str) -> dict:
    import duckdb

    rows = duckdb.execute(
        "SELECT campaign_id, sum(impressions), sum(clicks), sum(spend), sum(conversions) "
        "FROM read_parquet($path) GROUP BY campaign_id",
        {"path": parquet_path},
    ).fetchall()
    return {row[0]: list(row[1:]) for row in rows}


CASES = {
    "pandas (read_csv chunksize, float64 spend)": pandas_chunks,
    "polars (scan_csv, streaming engine)": polars_streaming,
    "duckdb (read_csv)": duckdb_csv,
    "parquet: convert CSV with duckdb": parquet_convert,
    "parquet: query with duckdb": parquet_query,
}


def run_child(case: str, csv_path: str, parquet_path: str) -> None:
    totals = CASES[case](csv_path, parquet_path)
    json.dump({cid: [str(value) for value in values] for cid, values in totals.items()}, sys.stdout)


def measure(case: str, csv_path: str, parquet_path: str) -> tuple[float, float, dict]:
    command = [sys.executable, __file__, "--child", case, csv_path, "--parquet", parquet_path]
    started = time.perf_counter()
    child = subprocess.Popen(command, stdout=subprocess.PIPE, cwd=PROJECT_ROOT)
    output = child.stdout.read()
    _, status, usage = os.wait4(child.pid, 0)
    elapsed = time.perf_counter() - started
    if os.waitstatus_to_exitcode(status) != 0:
        sys.exit(f"{case} failed")
    return elapsed, peak_rss_mb(usage), json.loads(output)


def in_cents(totals: dict) -> dict:
    """Round spend to cents so float and decimal results can be compared."""
    return {
        cid: (int(Decimal(i)), int(Decimal(c)), round(Decimal(s) * 100), int(Decimal(v)))
        for cid, (i, c, s, v) in totals.items()
    }


def max_spend_drift(totals: dict, exact: dict) -> Decimal:
    return max(abs(Decimal(totals[cid][2]) - Decimal(exact[cid][2])) for cid in exact)


def lines_of_code(case: str) -> int:
    """Non-blank lines in the function body, excluding the def line."""
    source = inspect.getsource(CASES[case]).splitlines()[1:]
    return sum(1 for line in source if line.strip())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--child")
    parser.add_argument("--parquet")
    args = parser.parse_args()
    if args.child:
        run_child(args.child, args.input, args.parquet)
        return

    rows = []
    results = {}
    with tempfile.TemporaryDirectory() as scratch:
        parquet_path = str(Path(scratch) / "ad_data.parquet")
        for case in CASES:
            runs = [measure(case, args.input, parquet_path) for _ in range(args.runs)]
            times = [elapsed for elapsed, _, _ in runs]
            memory = [peak for _, peak, _ in runs]
            results[case] = runs[-1][2]
            rows.append((case, statistics.median(times), max(memory)))
            print(f"{case}: {[f'{t:.2f}' for t in times]} s", file=sys.stderr)
        parquet_size_mb = Path(parquet_path).stat().st_size / 1024**2

    exact = results["duckdb (read_csv)"]
    lines = [
        f"# Library benchmark: {args.runs} runs each, median wall time, max peak RSS",
        "",
        f"Environment: {describe(['duckdb', 'polars', 'pandas'])}",
        f"Input: {args.input} ({Path(args.input).stat().st_size / 1024**3:.2f} GB), run natively",
        "",
        "| Approach | Wall time | Peak RSS | Lines of code | Same totals as DuckDB |",
        "|----------|-----------|----------|---------------|-----------------------|",
    ]
    for case, median_time, peak in rows:
        same = (
            "n/a"
            if not results[case]
            else ("yes" if in_cents(results[case]) == in_cents(exact) else "NO")
        )
        lines.append(
            f"| {case} | {median_time:.2f} s | {peak:.0f} MB | {lines_of_code(case)} | {same} |"
        )
    pandas_drift = max_spend_drift(results["pandas (read_csv chunksize, float64 spend)"], exact)
    lines += [
        "",
        f"Parquet file size: {parquet_size_mb:.0f} MB.",
        f"Largest float64 spend error in pandas vs exact decimal: ${pandas_drift:.10f} "
        "(totals compared after rounding to cents).",
    ]
    REPORT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
