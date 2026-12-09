## native: 3 runs each, median wall time, max peak RSS

Environment: macOS arm64, 10 cores, 24 GB RAM, Python 3.15.2, duckdb 2.0.1

| Configuration | Wall time | Peak RSS |
|---------------|-----------|----------|
| default | 0.80 s | 276 MB |
| --memory-limit 256MB | 0.82 s | 307 MB |
| --threads 1 | 4.06 s | 139 MB |

## container: 3 runs each, median wall time, max peak RSS

Environment: Linux aarch64, 4 cores, 6 GB RAM, Python 3.15.2, duckdb 2.0.1

| Configuration | Wall time | Peak RSS |
|---------------|-----------|----------|
| default | 1.18 s | 329 MB |
| --memory-limit 256MB | 1.17 s | 265 MB |
| --threads 1 | 3.53 s | 203 MB |

