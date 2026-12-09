need help build a CLI for a take-home challenge. read carefully before code

input: ~1GB `ad_data.csv`, columns campaign_id, date (YYYY-MM-DD), impressions, clicks, spend (float USD), conversions
- aggregate by campaign_id: total_impressions, total_clicks, total_spend, total_conversions, CTR = clicks/impressions, CPA = spend/conversions (null if conversions = 0)
- output top10_ctr.csv (highest CTR) and top10_cpa.csv (lowest CPA, exclude 0 conversions)
- columns: campaign_id,total_impressions,total_clicks,total_spend,total_conversions,CTR,CPA. CTR 4 decimals, spend and CPA 2 decimals
- run: `python aggregator.py --input ad_data.csv --output results/`
- graded on: exact correct result, clean code (no dead code), error handling, memory efficient, tests, README explain decisions
- my machine is macOS with OrbStack, not Docker Desktop

1. library - not sure yet, want benchmark first
considering pandas (chunksize), polars (scan_csv streaming), duckdb, or convert to parquet first (i think parquet not worth for one-shot job since convert already read whole file, but include it to prove). write a bench script in benchmarks/ run same aggregation each way on real file, 3 runs, record time + peak mem, verify all give same result. show me table and recommend one, not just fastest but also simplest code. dont write main code yet

2. correctness
- check how many decimals spend really has, then tell me float64 vs decimal vs int cents
- tie -> sort by campaign_id asc
- impressions = 0 -> CTR null, no crash
- malformed rows (empty, non numeric, negative, bad date, wrong column count) -> skip, log count to stderr
- missing file / empty file / only header -> clear error, exit code non zero

3. tests: pytest, small fixture i can verify by hand + edge cases. maybe compare with naive pure python version on random generated file

4. Dockerfile
- python 3.15, not alpine (musl wheel issue? correct me). slim or distroless, whichever smaller and still works
- copy deps file first then src so deps layer cached, BuildKit cache mount for pip (or uv)
- multi-stage only if it really reduce size
- .dockerignore exclude ad_data.csv, results/, .git, venv
- mount data by volume, non-root user
- OrbStack on apple silicon = arm64, dont assume amd64

5. benchmark log
repo is public, worry about leaking hostname, username in path, exact cpu model, os version. i think only keep cores, RAM, OS family, python + lib versions, relative paths. also maybe bench both native mac and in container (OrbStack bind mount could be slower), label which is which. your opinion before do this part. peak mem: /usr/bin/time -l on mac, -v in container (need install `time`) or resource.getrusage, which more accurate since native mem outside python heap?

6. other: gitignore the csv, commit results/ outputs, README short (setup, run local + docker, libs, time, peak mem, decisions), type hints, logging not print

first look at the data (head, row count, unique campaigns, weird values), run the bench, give me short plan + result. wait my ok

------------

ok duckdb win (fast, lowest mem, simplest code), go with it. polars/pandas only in bench script as dev deps. start main code + tests + docker + readme

duckdb notes:
- read_csv with explicit types, no auto detect
- spend as DECIMAL if max 2 decimals so sum is exact
- use store_rejects / reject_errors to count bad rows, log summary to stderr. negative and bad date need extra sql filter
- memory_limit, threads as cli flags with default, set temp_directory
- no f-string user path into sql
- sql readable, separate file or constant, your call
- check docker build ok on arm64

put bench table + why duckdb + parquet finding in README decisions section. strip device info, label native vs container numbers
