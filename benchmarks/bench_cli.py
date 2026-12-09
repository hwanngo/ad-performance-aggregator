"""Time the aggregator CLI end to end and record its peak memory.

Peak memory is the child process's peak RSS from ``os.wait4``, which the kernel measures
for the whole process, including DuckDB's native memory. This needs nothing but Python, so
the same script runs natively and inside the distroless container (no shell, no `time`).

Native:     uv run python benchmarks/bench_cli.py data/ad_data.csv --label native
Container:  see "Benchmarks" in README.md
Appends a section to benchmarks/cli_benchmark.md.
"""

import argparse
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from environment import describe, peak_rss_mb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORT = Path(__file__).resolve().parent / "cli_benchmark.md"
CONFIGURATIONS = {
    "default": [],
    "--memory-limit 256MB": ["--memory-limit", "256MB"],
    "--threads 1": ["--threads", "1"],
}


def run_once(input_path: str, extra_args: list[str]) -> tuple[float, float]:
    with tempfile.TemporaryDirectory() as output:
        command = [sys.executable, "aggregator.py", "--input", input_path, "--output", output]
        started = time.perf_counter()
        child = subprocess.Popen(
            [*command, *extra_args], cwd=PROJECT_ROOT, stderr=subprocess.DEVNULL
        )
        _, status, usage = os.wait4(child.pid, 0)
        elapsed = time.perf_counter() - started
    if os.waitstatus_to_exitcode(status) != 0:
        sys.exit(f"aggregator failed with {' '.join(extra_args) or 'default settings'}")
    return elapsed, peak_rss_mb(usage)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("--label", required=True, help="e.g. native or container")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()

    lines = [
        f"## {args.label}: {args.runs} runs each, median wall time, max peak RSS",
        "",
        f"Environment: {describe(['duckdb'])}",
        "",
        "| Configuration | Wall time | Peak RSS |",
        "|---------------|-----------|----------|",
    ]
    for name, extra_args in CONFIGURATIONS.items():
        runs = [run_once(args.input, extra_args) for _ in range(args.runs)]
        median_time = statistics.median(elapsed for elapsed, _ in runs)
        peak = max(memory for _, memory in runs)
        lines.append(f"| {name} | {median_time:.2f} s | {peak:.0f} MB |")

    section = "\n".join(lines) + "\n\n"
    with REPORT.open("a") as report:
        report.write(section)
    print(section, end="")


if __name__ == "__main__":
    main()
