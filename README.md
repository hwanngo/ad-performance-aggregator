# Ad Performance Aggregator

CLI that aggregates a ~1 GB advertising CSV (26.8M rows) by `campaign_id` and writes:

- `results/top10_ctr.csv`: 10 campaigns with the highest CTR
- `results/top10_cpa.csv`: 10 campaigns with the lowest CPA (zero-conversion campaigns excluded)

**1 GB file: 0.80 s, 276 MB peak memory** (native, median of 3 runs).

## Setup

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.15 if it is missing.

```bash
uv sync
```

Download the input (Git LFS file in the challenge repo) into `data/`:

```bash
mkdir -p data && cd data
curl -L -o ad_data.csv.zip \
  https://media.githubusercontent.com/media/flinters-vietnam/recruitment/main/fv-sec-001-software-engineer-challenge/ad_data.csv.zip
unzip ad_data.csv.zip && cd ..
```

## Run

```bash
uv run python aggregator.py --input data/ad_data.csv --output results/
```

| Option | Default | |
|--------|---------|---|
| `--input` | required | input CSV |
| `--output` | `results` | output directory, created if missing |
| `--top` | `10` | rows per report |
| `--threads` | CPU cores | DuckDB worker threads |
| `--memory-limit` | `1GB` | DuckDB memory cap; above it DuckDB spills to a temp directory |

Exit codes: `0` success, `1` processing or write error, `2` invalid input (missing, empty or
header-only file, missing columns, no valid rows, bad arguments such as `--memory-limit abc`). The run summary and the
count of skipped malformed rows go to stderr.

### Docker

```bash
docker build -t ad-aggregator .
docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/data:/data:ro" -v "$PWD/results:/results" ad-aggregator
```

Tested on OrbStack (Apple silicon, `linux/arm64`). `--user` makes the reports owned by you.

### Tests

```bash
uv run pytest        # 44 tests
uv run ruff check .
uv run python scripts/verify_reference.py data/ad_data.csv results/   # full-file check
```

`verify_reference.py` re-aggregates the full file with a plain `csv` + `Decimal` loop (~27 s)
and checks that both reports are byte-identical.

## Libraries

| Library | Use |
|---------|-----|
| DuckDB | streaming CSV parse and group-by (the only runtime dependency) |
| pytest, ruff | tests, lint |
| pandas, polars | library benchmark only (dev dependencies) |

## Benchmarks

Environment: macOS arm64, 10 cores, 24 GB RAM, Python 3.15.2. Container runs use the
OrbStack Linux VM (4 cores, 6 GB RAM). Wall time is the whole process, interpreter start-up
included. Peak memory is the kernel's peak RSS for the process, so it includes DuckDB's native
memory, not just the Python heap.

**Library comparison** (native, same aggregation, 3 runs; [log](benchmarks/library_benchmark.md)):

| Approach | Wall time | Peak RSS | Lines of code | Same totals |
|----------|-----------|----------|---------------|-------------|
| pandas, `read_csv(chunksize=...)` | 3.43 s | 462 MB | 10 | yes |
| polars, `scan_csv` streaming | 0.65 s | 1127 MB | 16 | yes |
| **duckdb, `read_csv`** | **0.64 s** | **275 MB** | **8** | yes |
| parquet: convert CSV (duckdb) | 1.09 s | 1252 MB | 6 | |
| parquet: query (duckdb) | 0.20 s | 285 MB | 7 | yes |

**This CLI** (3 runs; [log](benchmarks/cli_benchmark.md)):

| Configuration | Native time | Native peak RSS | Container time | Container peak RSS |
|---------------|-------------|-----------------|----------------|--------------------|
| default | 0.80 s | 276 MB | 1.18 s | 329 MB |
| `--memory-limit 256MB` | 0.82 s | 307 MB | 1.17 s | 265 MB |
| `--threads 1` | 4.06 s | 139 MB | 3.53 s | 203 MB |

The container is slower mainly because the 1 GB input is read through the VM's bind mount,
and the VM has 4 cores instead of 10.

Reproduce:

```bash
uv run python benchmarks/bench_libraries.py data/ad_data.csv
uv run python benchmarks/bench_cli.py data/ad_data.csv --label native
docker run --rm --user "$(id -u):$(id -g)" --entrypoint python \
  -v "$PWD/data:/data:ro" -v "$PWD/benchmarks:/app/benchmarks" \
  ad-aggregator benchmarks/bench_cli.py /data/ad_data.csv --label container
```

## Decisions

- **DuckDB.** It matched Polars on speed, used about a quarter of its memory (Polars maps the
  whole file), and needed the least code. pandas was 5x slower.
- **No Parquet step.** Querying Parquet is 3x faster than the CSV, but converting costs more
  (1.09 s) than aggregating the CSV directly (0.64 s). Worth it only when the same data is
  queried repeatedly.
- **Exact spend.** The data has at most 2 decimals, so `spend` is parsed as `DECIMAL(18, 6)` and
  summed exactly. On this file float64 would also round to the right cents (max error
  $0.0000001), but decimal removes the risk instead of relying on it.
- **Thin SQL, plain Python.** SQL only parses, validates and groups. CTR, CPA, ranking and
  formatting run in Python on the 50 aggregated rows and are unit-tested. The input path is
  passed as a query parameter, never formatted into SQL.
- **Ranking.** Every campaign's CTR rounds to about 0.0275, so rankings use unrounded values;
  exact ties go to the lower `campaign_id`. CTR is written with 4 decimals, spend and CPA
  with 2, rounding half up. Undefined CTR or CPA is an empty field.
- **Malformed rows** (wrong column count, non-numeric, bad date, negative, empty id or fields,
  more clicks than impressions) are skipped and counted using DuckDB's `reject_errors` plus a
  SQL validity filter. Fully blank lines are not rows and are ignored. Campaign ids are
  trimmed, so ` CMP001 ` and `CMP001` are one campaign. The provided file has no malformed rows.
- **Columns by name.** The header is checked in Python first, so column order does not matter
  and a missing column is a clear error.
- **Docker.** Multi-stage build with uv. The runtime image is distroless (`cc-debian12`,
  non-root, no shell) with a uv-managed CPython 3.15 minus unused parts (Tcl/Tk, headers,
  tests, pip): 175 MB, versus 249 MB on `python:3.15-slim`. Not Alpine: DuckDB and Polars
  publish no musl wheels.

## AI usage

Built with Claude Code. Prompts are in [PROMPTS.md](PROMPTS.md).
