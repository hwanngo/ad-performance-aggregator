# Library benchmark: 3 runs each, median wall time, max peak RSS

Environment: macOS arm64, 10 cores, 24 GB RAM, Python 3.15.2, duckdb 2.0.1, polars 2.2.0, pandas 3.1.2
Input: data/ad_data.csv (0.97 GB), run natively

| Approach | Wall time | Peak RSS | Lines of code | Same totals as DuckDB |
|----------|-----------|----------|---------------|-----------------------|
| pandas (read_csv chunksize, float64 spend) | 3.43 s | 462 MB | 10 | yes |
| polars (scan_csv, streaming engine) | 0.65 s | 1127 MB | 16 | yes |
| duckdb (read_csv) | 0.64 s | 275 MB | 8 | yes |
| parquet: convert CSV with duckdb | 1.09 s | 1252 MB | 6 | n/a |
| parquet: query with duckdb | 0.20 s | 285 MB | 7 | yes |

Parquet file size: 376 MB.
Largest float64 spend error in pandas vs exact decimal: $0.0000001000 (totals compared after rounding to cents).
