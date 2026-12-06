# Lab 06: reproducible Parquet partition and query-plan benchmark

This optional lab creates one deterministic logical order dataset, writes it as unpartitioned and
month-partitioned Parquet, and compares query plans plus repeated local timings. The purpose is to
observe when partition pruning occurs—not to claim that one layout or engine is universally
faster. All records are synthetic.

Complete Lab 01 first. You should understand SQL filters and aggregates, Parquet at a conceptual
level, and the difference between a correctness check and a performance measurement.

## Learning objectives

After the lab you should be able to:

- reproduce the same logical dataset from explicit seed, row, and month parameters;
- compare file count and total bytes for unpartitioned and partitioned layouts;
- use `EXPLAIN` file-filter and scanned-file evidence to demonstrate partition pruning;
- distinguish a predicate aligned with the partition key from one that cannot prune partitions;
- report warm-up policy, repeated timings, software/machine context, and logical results;
- explain skew, cache effects, small-file costs, and high-cardinality partition risks.

## Install the pinned optional dependency

The rest of the repository remains standard-library-only. From a clean checkout, create an
isolated environment and install the exact benchmark engine version:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-benchmark.txt
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. The dependency is pinned to
`duckdb==2.0.1`; update it only in a reviewed change that reruns the plan assertions and records a
new review date.

## Generate deterministic input

```bash
python -m launchpad.parquet_benchmark generate \
  --seed 20261206 --rows 120000 --months 12 \
  --output generated/parquet-benchmark/orders.csv \
  --manifest generated/parquet-benchmark/orders.manifest.json
```

The manifest records parameters, CSV SHA-256, total rows and amount, and counts by month, region,
and status. Identical parameters produce byte-identical CSV and manifest files across supported
Python versions. The generator uses SHA-256-derived selections rather than Python's random module.
Rows must be at least the number of months, and the generator assigns the first row for each month
explicitly so every declared month has physical partition coverage.
It intentionally creates regional skew (approximately 55% `north`) so the report has an explicit
skew caveat; this is not intended to resemble real commerce data.

## Write and validate both Parquet layouts

```bash
python -m launchpad.parquet_benchmark setup \
  --input generated/parquet-benchmark/orders.csv \
  --manifest generated/parquet-benchmark/orders.manifest.json \
  --workspace generated/parquet-benchmark/datasets
```

Setup first verifies the CSV digest, row count, and amount aggregate. It writes:

- one `unpartitioned/orders.parquet` file;
- one Hive-style `order_month=YYYY-MM` directory per represented month under `partitioned/`.

The command refuses to overwrite an existing workspace. Generated CSV, Parquet, and reports are
ignored by Git and must not be committed.

## Capture plans and repeated timings

```bash
python -m launchpad.parquet_benchmark benchmark \
  --workspace generated/parquet-benchmark/datasets \
  --target-month 2026-07 --warmups 1 --runs 7 \
  --output generated/parquet-benchmark/report.json
```

The report contains Python, DuckDB, OS, machine, processor, logical CPU count, single-thread
policy, file counts/sizes, all run durations, min/median/max, query results, and sanitized plan
text. It runs two predicates against both layouts:

| Query | Expected plan evidence |
| --- | --- |
| `order_month = '2026-07'` | The partitioned plan has a `File Filters` section and normally reports `Scanning Files: 1/12`. |
| `region = 'north'` | Month partitioning cannot eliminate a directory from this predicate; no partition `File Filters` evidence is expected. |

The command refuses to report timings if the two layouts return different row counts or sums.
Plan evidence is the correctness proof for pruning; timing is only an observation from this run.
Do not replace the plan check with a rule such as “partitioned must be 2x faster.”

## Interpret results honestly

- The first execution can include file-system and engine warm-up. One explicit warm-up is the
  default, and the report preserves every measured run rather than one favorable number.
- OS page cache, CPU frequency, storage, other processes, compression, DuckDB version, file size,
  and row-group statistics can dominate small local measurements.
- Month counts will not be perfectly equal. A selective month with more rows can legitimately take
  longer than a smaller month even when both prune to one partition.
- Partitioning produces more files and directories. At small scale, metadata/open costs can exceed
  saved scan work; at large scale, file sizing and compaction policy matter.
- `order_id` has one value per row. Partitioning 120,000 rows by that high-cardinality key could
  imply roughly 120,000 directories/files, so the lab discusses this deliberately poor choice
  without creating it.
- Results do not generalize to object storage, another engine, concurrent workloads, or production
  data. Re-run on the environment whose decision you are evaluating.

## Correctness smoke test and teardown

CI installs the pinned optional dependency in one dedicated job and runs only a 240-row correctness
smoke test. It checks deterministic generation, aggregates, four partition directories, identical
query results, and `1/4` pruning evidence. It has no wall-clock pass/fail threshold.

Run it locally with:

```bash
python -m unittest tests.test_parquet_benchmark -v
```

Teardown first validates the workspace marker and refuses unmarked or protected directories:

```bash
python -m launchpad.parquet_benchmark teardown \
  --workspace generated/parquet-benchmark/datasets
rm generated/parquet-benchmark/orders.csv \
  generated/parquet-benchmark/orders.manifest.json \
  generated/parquet-benchmark/report.json
rmdir generated/parquet-benchmark
```

The benchmark is bounded to two million generated rows and 120 months. It is not a load-test
harness, capacity model, cloud cost study, vendor comparison, or production recommendation. The
CSV and manifest are each replaced atomically, but the pair is not a transactional filesystem
unit; rerun generation if publication is interrupted between the two replacements.

Primary references reviewed 2026-12-06:

- [DuckDB partitioned writes](https://duckdb.org/docs/stable/data/partitioning/partitioned_writes)
- [DuckDB Hive partitioning](https://duckdb.org/docs/stable/data/partitioning/hive_partitioning)
- [DuckDB `EXPLAIN` and `EXPLAIN ANALYZE`](https://duckdb.org/docs/stable/guides/meta/explain)
- [Python `time.perf_counter_ns`](https://docs.python.org/3/library/time.html#time.perf_counter_ns)
