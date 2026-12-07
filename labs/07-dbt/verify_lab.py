"""Run the dbt lab's happy path, failure path, recovery, and artifact checks."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LAB_DIRECTORY = Path(__file__).resolve().parent
EXPECTED_DAILY = [
    ("2026-01-01", 1, 2500),
    ("2026-01-02", 1, 1000),
    ("2026-01-03", 1, 3000),
]
DBT_EXECUTABLE = shutil.which("dbt") or str(Path(sys.executable).with_name("dbt"))


class VerificationError(RuntimeError):
    """The optional dbt lab did not produce its documented evidence."""


def run_dbt(
    arguments: list[str],
    *,
    database: Path,
    target_path: Path,
    expect_success: bool,
) -> subprocess.CompletedProcess[str]:
    command = [
        DBT_EXECUTABLE,
        *arguments,
        "--project-dir",
        str(LAB_DIRECTORY),
        "--profiles-dir",
        str(LAB_DIRECTORY),
        "--target-path",
        str(target_path),
        "--log-path",
        str(target_path / "logs"),
    ]
    environment = {**os.environ, "DBT_DUCKDB_PATH": str(database)}
    result = subprocess.run(
        command,
        text=True,
        capture_output=True,
        env=environment,
        check=False,
    )
    succeeded = result.returncode == 0
    if succeeded != expect_success:
        output = "\n".join((result.stdout + result.stderr).splitlines()[-80:])
        expectation = "succeed" if expect_success else "fail"
        raise VerificationError(
            f"dbt command was expected to {expectation}: {' '.join(command)}\n{output}"
        )
    return result


def load_results(target_path: Path) -> list[dict[str, object]]:
    path = target_path / "run_results.json"
    if not path.is_file():
        raise VerificationError(f"missing dbt results artifact: {path}")
    return json.loads(path.read_text(encoding="utf-8"))["results"]


def assert_database(database: Path) -> None:
    try:
        import duckdb
    except ImportError as exc:
        raise VerificationError("duckdb is not installed; use requirements-dbt.lock") from exc
    connection = duckdb.connect(str(database), read_only=True)
    try:
        current_count, paid_total = connection.execute(
            "select count(*), sum(case when status = 'paid' then amount_cents else 0 end) "
            "from current_orders"
        ).fetchone()
        daily = connection.execute(
            "select cast(revenue_date as varchar), paid_orders, revenue_cents "
            "from daily_revenue order by revenue_date"
        ).fetchall()
    finally:
        connection.close()
    if (current_count, paid_total) != (6, 6500):
        raise VerificationError(
            f"unexpected current order evidence: rows={current_count}, paid_cents={paid_total}"
        )
    if daily != EXPECTED_DAILY:
        raise VerificationError(f"unexpected daily revenue evidence: {daily!r}")


def verify() -> dict[str, object]:
    if not Path(DBT_EXECUTABLE).is_file() and shutil.which(DBT_EXECUTABLE) is None:
        raise VerificationError("dbt is not installed; use requirements-dbt.lock")
    with tempfile.TemporaryDirectory(prefix="launchpad-dbt-") as directory:
        workspace = Path(directory)
        valid_database = workspace / "valid.duckdb"
        valid_target = workspace / "valid-artifacts"
        run_dbt(
            ["build", "--target", "valid", "--vars", '{"orders_fixture":"orders_valid"}'],
            database=valid_database,
            target_path=valid_target,
            expect_success=True,
        )
        if any(result["status"] not in ("success", "pass") for result in load_results(valid_target)):
            raise VerificationError("the canonical build contains a non-passing node")
        assert_database(valid_database)

        recovery_database = workspace / "recovery.duckdb"
        failure_target = workspace / "failure-artifacts"
        run_dbt(
            [
                "build",
                "--target",
                "failure",
                "--vars",
                '{"orders_fixture":"orders_invalid"}',
            ],
            database=recovery_database,
            target_path=failure_target,
            expect_success=False,
        )
        failures = [
            result
            for result in load_results(failure_target)
            if result["status"] not in ("success", "pass")
        ]
        if len(failures) != 1 or "assert_daily_revenue_reconciles" not in failures[0][
            "unique_id"
        ]:
            evidence = [(result["unique_id"], result["status"]) for result in failures]
            raise VerificationError(f"unexpected failure evidence: {evidence!r}")

        recovery_target = workspace / "recovery-artifacts"
        run_dbt(
            [
                "build",
                "--full-refresh",
                "--target",
                "failure",
                "--vars",
                '{"orders_fixture":"orders_valid"}',
            ],
            database=recovery_database,
            target_path=recovery_target,
            expect_success=True,
        )
        if any(
            result["status"] not in ("success", "pass")
            for result in load_results(recovery_target)
        ):
            raise VerificationError("recovery contains a non-passing node")
        assert_database(recovery_database)

        docs_target = workspace / "docs-artifacts"
        run_dbt(
            ["docs", "generate", "--target", "failure"],
            database=recovery_database,
            target_path=docs_target,
            expect_success=True,
        )
        missing = [
            name for name in ("catalog.json", "index.html", "manifest.json")
            if not (docs_target / name).is_file()
        ]
        if missing:
            raise VerificationError(f"documentation artifacts are missing: {missing}")

    return {
        "status": "pass",
        "canonical": {"current_orders": 6, "paid_revenue_cents": 6500},
        "intentional_failure": "assert_daily_revenue_reconciles",
        "recovery": "pass",
        "docs": "generated",
        "workspace_removed": True,
    }


def main() -> None:
    try:
        result = verify()
    except (OSError, UnicodeError, VerificationError) as exc:
        raise SystemExit(f"dbt lab verification failed: {exc}") from exc
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
