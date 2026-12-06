"""Generate and benchmark deterministic partitioned Parquet datasets."""

import argparse
import csv
import hashlib
import importlib
import json
import os
import platform
import re
import shutil
import statistics
import tempfile
import time
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

FIELDS = (
    "order_id",
    "customer_id",
    "order_date",
    "order_month",
    "region",
    "amount_cents",
    "status",
)
REGIONS = ("north", "south", "west", "east")
STATUSES = ("paid", "refunded", "cancelled")
FORMAT_VERSION = "launchpad-parquet-benchmark-v1"
MAX_ROWS = 2_000_000
MAX_MONTHS = 120
MIN_RUNS = 2
MAX_RUNS = 50
MAX_WARMUPS = 10


class BenchmarkError(ValueError):
    """Invalid benchmark input or state with an actionable explanation."""


def _number(seed: int, label: str, upper_bound: int) -> int:
    digest = hashlib.sha256(f"parquet-benchmark-v1\0{seed}\0{label}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % upper_bound


def _month(month_index: int) -> tuple[int, int]:
    zero_based = month_index
    return 2026 + zero_based // 12, zero_based % 12 + 1


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _json_bytes(document: object) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generate(
    *,
    seed: int,
    row_count: int,
    month_count: int,
    output_path: Path,
    manifest_path: Path,
) -> dict[str, object]:
    if not 1 <= row_count <= MAX_ROWS:
        raise BenchmarkError(f"row_count must be between 1 and {MAX_ROWS}")
    if not 1 <= month_count <= MAX_MONTHS:
        raise BenchmarkError(f"month_count must be between 1 and {MAX_MONTHS}")
    if month_count > row_count:
        raise BenchmarkError("month_count must not exceed row_count")
    if output_path.resolve() == manifest_path.resolve():
        raise BenchmarkError("output and manifest paths must be different")

    month_counts = {
        f"{year:04d}-{month:02d}": 0
        for year, month in (_month(index) for index in range(month_count))
    }
    region_counts = {region: 0 for region in REGIONS}
    status_counts = {status: 0 for status in STATUSES}
    amount_cents_sum = 0
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=output_path.parent,
            newline="",
            encoding="utf-8",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(FIELDS)
            customer_pool = max(100, row_count // 20)
            for index in range(1, row_count + 1):
                selected_month = (
                    index - 1
                    if index <= month_count
                    else _number(seed, f"month:{index}", month_count)
                )
                year, month = _month(selected_month)
                month_value = f"{year:04d}-{month:02d}"
                day = 1 + _number(seed, f"day:{index}", 28)
                region_roll = _number(seed, f"region:{index}", 100)
                if region_roll < 55:
                    region = "north"
                elif region_roll < 75:
                    region = "south"
                elif region_roll < 90:
                    region = "west"
                else:
                    region = "east"
                status_roll = _number(seed, f"status:{index}", 100)
                if status_roll < 75:
                    status = "paid"
                elif status_roll < 90:
                    status = "refunded"
                else:
                    status = "cancelled"
                amount_cents = 100 + _number(seed, f"amount:{index}", 49_901)
                writer.writerow(
                    (
                        f"ord-{index:09d}",
                        f"cust-{1 + _number(seed, f'customer:{index}', customer_pool):07d}",
                        date(year, month, day).isoformat(),
                        month_value,
                        region,
                        amount_cents,
                        status,
                    )
                )
                month_counts[month_value] += 1
                region_counts[region] += 1
                status_counts[status] += 1
                amount_cents_sum += amount_cents
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(output_path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    manifest = {
        "format": FORMAT_VERSION,
        "parameters": {"seed": seed, "rows": row_count, "months": month_count},
        "csv_sha256": _sha256(output_path),
        "expected": {
            "rows": row_count,
            "amount_cents_sum": amount_cents_sum,
            "month_counts": month_counts,
            "region_counts": region_counts,
            "status_counts": status_counts,
        },
    }
    _atomic_write(manifest_path, _json_bytes(manifest))
    return manifest


def _read_json(path: Path, description: str) -> dict[str, object]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BenchmarkError(f"cannot read {description} {path}: {exc}") from exc
    if not isinstance(document, dict):
        raise BenchmarkError(f"{description} must contain a JSON object")
    return document


def _read_manifest(path: Path) -> dict[str, object]:
    document = _read_json(path, "manifest")
    if document.get("format") != FORMAT_VERSION:
        raise BenchmarkError(f"manifest must use format {FORMAT_VERSION!r}")
    try:
        parameters = document["parameters"]
        expected = document["expected"]
        if not isinstance(parameters, dict) or not isinstance(expected, dict):
            raise TypeError
        month_counts = expected["month_counts"]
        if (
            type(parameters["seed"]) is not int
            or type(parameters["rows"]) is not int
            or type(parameters["months"]) is not int
            or type(expected["rows"]) is not int
            or type(expected["amount_cents_sum"]) is not int
            or not isinstance(month_counts, dict)
            or not month_counts
            or not all(
                isinstance(month, str) and type(count) is int and count > 0
                for month, count in month_counts.items()
            )
            or parameters["rows"] != expected["rows"]
            or parameters["months"] != len(month_counts)
            or sum(month_counts.values()) != expected["rows"]
            or not isinstance(document["csv_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", document["csv_sha256"]) is None
        ):
            raise TypeError
    except (KeyError, TypeError) as exc:
        raise BenchmarkError("manifest is missing required typed fields") from exc
    return document


def _duckdb():
    try:
        return importlib.import_module("duckdb")
    except ModuleNotFoundError as exc:
        raise BenchmarkError(
            "DuckDB is optional; install the pinned requirements-benchmark.txt dependencies"
        ) from exc


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def setup(
    *, input_path: Path, manifest_path: Path, workspace: Path
) -> dict[str, object]:
    manifest = _read_manifest(manifest_path)
    if not input_path.is_file():
        raise BenchmarkError(f"input CSV not found: {input_path}")
    if _sha256(input_path) != manifest["csv_sha256"]:
        raise BenchmarkError("input CSV SHA-256 does not match the manifest")
    if workspace.exists():
        raise BenchmarkError(f"workspace already exists: {workspace}; teardown it first")
    duckdb = _duckdb()
    workspace.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(dir=workspace.parent, prefix=f".{workspace.name}-"))
    try:
        unpartitioned = temporary / "unpartitioned"
        partitioned = temporary / "partitioned"
        unpartitioned.mkdir()
        with closing(duckdb.connect()) as connection:
            connection.execute("SET threads = 1")
            connection.execute(
                f"""
                CREATE TABLE orders AS
                SELECT
                    order_id,
                    customer_id,
                    CAST(order_date AS DATE) AS order_date,
                    order_month,
                    region,
                    CAST(amount_cents AS BIGINT) AS amount_cents,
                    status
                FROM read_csv('{_sql_path(input_path)}', header = true, all_varchar = true)
                """
            )
            actual = connection.execute(
                "SELECT COUNT(*), SUM(amount_cents) FROM orders"
            ).fetchone()
            expected = manifest["expected"]
            if actual != (expected["rows"], expected["amount_cents_sum"]):
                raise BenchmarkError(
                    f"CSV aggregates {actual!r} do not match manifest expectations"
                )
            connection.execute(
                f"""
                COPY orders TO '{_sql_path(unpartitioned / 'orders.parquet')}'
                (FORMAT parquet, COMPRESSION zstd)
                """
            )
            connection.execute(
                f"""
                COPY orders TO '{_sql_path(partitioned)}'
                (FORMAT parquet, PARTITION_BY (order_month), COMPRESSION zstd)
                """
            )
        partition_files = sorted(partitioned.rglob("*.parquet"))
        expected_months = set(manifest["expected"]["month_counts"])
        actual_months = {
            file.parent.name.removeprefix("order_month=") for file in partition_files
        }
        if actual_months != expected_months:
            raise BenchmarkError(
                f"partition coverage mismatch: expected {sorted(expected_months)}, "
                f"found {sorted(actual_months)}"
            )
        marker = {
            "format": FORMAT_VERSION,
            "duckdb_version": duckdb.__version__,
            "csv_sha256": manifest["csv_sha256"],
            "rows": manifest["expected"]["rows"],
            "amount_cents_sum": manifest["expected"]["amount_cents_sum"],
            "months": sorted(expected_months),
        }
        _atomic_write(temporary / "benchmark-workspace.json", _json_bytes(marker))
        temporary.replace(workspace)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return {
        "status": "ready",
        "workspace": str(workspace),
        "rows": marker["rows"],
        "unpartitioned_files": 1,
        "partitioned_files": len(partition_files),
        "partitions": len(marker["months"]),
    }


def _read_marker(workspace: Path) -> dict[str, object]:
    if workspace.is_symlink() or not workspace.is_dir():
        raise BenchmarkError(f"benchmark workspace not found: {workspace}")
    marker = _read_json(workspace / "benchmark-workspace.json", "workspace marker")
    if marker.get("format") != FORMAT_VERSION:
        raise BenchmarkError(f"workspace marker must use format {FORMAT_VERSION!r}")
    required = ("duckdb_version", "csv_sha256", "rows", "months")
    if (
        any(field not in marker for field in required)
        or not isinstance(marker["duckdb_version"], str)
        or not isinstance(marker["csv_sha256"], str)
        or type(marker["rows"]) is not int
        or not isinstance(marker["months"], list)
        or not marker["months"]
        or not all(isinstance(month, str) for month in marker["months"])
        or len(set(marker["months"])) != len(marker["months"])
    ):
        raise BenchmarkError("benchmark workspace marker is incomplete")
    return marker


def _dataset_stats(path: Path) -> dict[str, int]:
    files = list(path.rglob("*.parquet"))
    return {"files": len(files), "bytes": sum(file.stat().st_size for file in files)}


def _summary(durations_ms: list[float]) -> dict[str, object]:
    return {
        "runs_ms": durations_ms,
        "minimum_ms": min(durations_ms),
        "median_ms": statistics.median(durations_ms),
        "maximum_ms": max(durations_ms),
    }


def _plan_fields(plan: str, workspace: Path) -> dict[str, object]:
    sanitized = plan.replace(str(workspace.resolve()), "<workspace>")
    scanning = re.search(r"Scanning Files:\s*([0-9]+/[0-9]+)", sanitized)
    return {
        "file_filter_present": "File Filters:" in sanitized,
        "scanning_files": scanning.group(1) if scanning else None,
        "text": sanitized,
    }


def benchmark(
    *,
    workspace: Path,
    output_path: Path,
    runs: int,
    warmups: int,
    target_month: str | None = None,
) -> dict[str, object]:
    if not MIN_RUNS <= runs <= MAX_RUNS:
        raise BenchmarkError(f"runs must be between {MIN_RUNS} and {MAX_RUNS}")
    if not 0 <= warmups <= MAX_WARMUPS:
        raise BenchmarkError(f"warmups must be between 0 and {MAX_WARMUPS}")
    marker = _read_marker(workspace)
    months = marker["months"]
    selected_month = target_month or months[len(months) // 2]
    if selected_month not in months:
        raise BenchmarkError(f"target_month must be one of {', '.join(months)}")
    duckdb = _duckdb()
    if marker["duckdb_version"] != duckdb.__version__:
        raise BenchmarkError(
            f"workspace was created by DuckDB {marker['duckdb_version']}, "
            f"but the active version is {duckdb.__version__}; recreate the workspace"
        )
    unpartitioned = workspace / "unpartitioned" / "orders.parquet"
    partitioned_glob = workspace / "partitioned" / "*" / "*.parquet"
    sources = {
        "unpartitioned": f"read_parquet('{_sql_path(unpartitioned)}')",
        "partitioned": (
            f"read_parquet('{_sql_path(partitioned_glob)}', hive_partitioning = true)"
        ),
    }
    predicates = {
        "selective_month": f"order_month = '{selected_month}'",
        "non_partition_region": "region = 'north'",
    }
    query_report = {}
    with closing(duckdb.connect()) as connection:
        connection.execute("SET threads = 1")
        for query_name, predicate in predicates.items():
            sql = {
                dataset: (
                    f"SELECT COUNT(*), SUM(amount_cents) FROM {source} WHERE {predicate}"
                )
                for dataset, source in sources.items()
            }
            results = {dataset: connection.execute(query).fetchone() for dataset, query in sql.items()}
            if results["unpartitioned"] != results["partitioned"]:
                raise BenchmarkError(f"{query_name} returned different logical results")
            for _ in range(warmups):
                for query in sql.values():
                    connection.execute(query).fetchone()
            durations = {dataset: [] for dataset in sources}
            for run_number in range(runs):
                order = list(sources)
                if run_number % 2:
                    order.reverse()
                for dataset in order:
                    started = time.perf_counter_ns()
                    connection.execute(sql[dataset]).fetchone()
                    durations[dataset].append((time.perf_counter_ns() - started) / 1_000_000)
            plans = {
                dataset: _plan_fields(
                    connection.execute(f"EXPLAIN {query}").fetchone()[1], workspace
                )
                for dataset, query in sql.items()
            }
            query_report[query_name] = {
                "predicate": predicate,
                "result": {
                    "rows": results["unpartitioned"][0],
                    "amount_cents_sum": results["unpartitioned"][1],
                },
                "timings": {
                    dataset: _summary(values) for dataset, values in durations.items()
                },
                "plans": plans,
            }
    report = {
        "format": FORMAT_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "context": {
            "python": platform.python_version(),
            "duckdb": duckdb.__version__,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "logical_cpu_count": os.cpu_count(),
        },
        "parameters": {
            "runs": runs,
            "warmups": warmups,
            "target_month": selected_month,
            "threads": 1,
        },
        "source": {
            "csv_sha256": marker["csv_sha256"],
            "rows": marker["rows"],
            "months": len(months),
        },
        "datasets": {
            "unpartitioned": _dataset_stats(workspace / "unpartitioned"),
            "partitioned": _dataset_stats(workspace / "partitioned"),
        },
        "queries": query_report,
        "interpretation_warning": (
            "Plans demonstrate file pruning; timings are machine-specific observations, "
            "not performance guarantees."
        ),
    }
    _atomic_write(output_path, _json_bytes(report))
    return report


def teardown(workspace: Path) -> dict[str, object]:
    marker = _read_marker(workspace)
    resolved = workspace.resolve()
    protected = {Path.cwd().resolve(), Path.home().resolve(), Path(resolved.anchor)}
    if resolved in protected:
        raise BenchmarkError(f"refusing to remove protected path: {resolved}")
    shutil.rmtree(workspace)
    return {"status": "removed", "workspace": str(workspace), "rows": marker["rows"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate_command = commands.add_parser("generate", help="generate deterministic CSV input")
    generate_command.add_argument("--seed", type=int, required=True)
    generate_command.add_argument("--rows", type=int, required=True)
    generate_command.add_argument("--months", type=int, required=True)
    generate_command.add_argument("--output", type=Path, required=True)
    generate_command.add_argument("--manifest", type=Path, required=True)
    setup_command = commands.add_parser("setup", help="write Parquet benchmark datasets")
    setup_command.add_argument("--input", type=Path, required=True)
    setup_command.add_argument("--manifest", type=Path, required=True)
    setup_command.add_argument("--workspace", type=Path, required=True)
    benchmark_command = commands.add_parser("benchmark", help="run plans and repeated timings")
    benchmark_command.add_argument("--workspace", type=Path, required=True)
    benchmark_command.add_argument("--output", type=Path, required=True)
    benchmark_command.add_argument("--runs", type=int, default=5)
    benchmark_command.add_argument("--warmups", type=int, default=1)
    benchmark_command.add_argument("--target-month")
    teardown_command = commands.add_parser("teardown", help="remove a marked workspace")
    teardown_command.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "generate":
            result = generate(
                seed=args.seed,
                row_count=args.rows,
                month_count=args.months,
                output_path=args.output,
                manifest_path=args.manifest,
            )
        elif args.command == "setup":
            result = setup(
                input_path=args.input,
                manifest_path=args.manifest,
                workspace=args.workspace,
            )
        elif args.command == "benchmark":
            result = benchmark(
                workspace=args.workspace,
                output_path=args.output,
                runs=args.runs,
                warmups=args.warmups,
                target_month=args.target_month,
            )
        else:
            result = teardown(args.workspace)
    except (BenchmarkError, OSError) as exc:
        parser.error(str(exc))
    except Exception as exc:
        if exc.__class__.__module__.startswith(("_duckdb", "duckdb")):
            parser.error(f"DuckDB operation failed: {exc}")
        raise
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
