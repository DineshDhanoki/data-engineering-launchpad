"""Prepare, recover, and verify the deterministic data-incident game day."""

import argparse
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from launchpad import pipeline

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "labs" / "08-incident-game-day"
SOURCE = LAB / "orders.csv"
AS_OF = datetime.fromisoformat("2026-01-07T12:00:00+00:00")
AFFECTED_DATE = "2026-01-05"
EXPECTED_CHECKPOINT = "source-position-0006"
EXPECTED_REVENUE = [
    {"order_date": "2026-01-05", "paid_orders": 1, "revenue_cents": 5000},
    {"order_date": "2026-01-06", "paid_orders": 1, "revenue_cents": 1800},
]
STRATEGIES = {"rollback-replay", "forward-repair"}
STEPS = ("containment", "repair", "verification")
STEP_TIMES = {
    "containment": "2026-01-07T10:15:00+00:00",
    "repair": "2026-01-07T10:32:00+00:00",
    "verification": "2026-01-07T10:41:00+00:00",
}


class GameDayError(ValueError):
    """An invalid scenario operation with an actionable explanation."""


class InjectedFailure(GameDayError):
    """A deliberate interruption after a committed recovery boundary."""


def _write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _database(workspace: Path) -> Path:
    database = workspace / "incident.db"
    if not database.is_file():
        raise GameDayError(
            f"incident workspace is not prepared: {database} is missing; run prepare first"
        )
    return database


def _initialize_game_state(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE game_day_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE recovery_steps (
            strategy TEXT NOT NULL,
            step TEXT NOT NULL,
            completed_at TEXT NOT NULL,
            PRIMARY KEY(strategy, step)
        )
        """
    )
    connection.executemany(
        "INSERT INTO game_day_state(key, value) VALUES(?, ?)",
        (
            ("active_deployment", "revenue-2.0.0"),
            ("checkpoint", EXPECTED_CHECKPOINT),
            ("incident_status", "open"),
            ("publication_enabled", "1"),
            ("recovery_strategy", ""),
        ),
    )


def _inject_defect(connection: sqlite3.Connection) -> None:
    """Publish paid historical versions instead of current paid orders."""
    connection.execute("DELETE FROM daily_revenue")
    connection.execute(
        """
        INSERT INTO daily_revenue
        SELECT order_date, COUNT(*), SUM(amount_cents)
        FROM bronze_orders
        WHERE status = 'paid'
        GROUP BY order_date
        """
    )


def _state(connection: sqlite3.Connection) -> dict[str, str]:
    return dict(connection.execute("SELECT key, value FROM game_day_state ORDER BY key"))


def _set_state(connection: sqlite3.Connection, key: str, value: str) -> None:
    connection.execute("UPDATE game_day_state SET value = ? WHERE key = ?", (value, key))


def _completed_steps(connection: sqlite3.Connection, strategy: str) -> set[str]:
    return {
        row[0]
        for row in connection.execute(
            "SELECT step FROM recovery_steps WHERE strategy = ?", (strategy,)
        )
    }


def _mark_step(connection: sqlite3.Connection, strategy: str, step: str) -> None:
    connection.execute(
        "INSERT OR IGNORE INTO recovery_steps(strategy, step, completed_at) VALUES(?,?,?)",
        (strategy, step, STEP_TIMES[step]),
    )


def _evidence(workspace: Path, run_result: dict[str, int]) -> None:
    evidence = workspace / "evidence"
    evidence.mkdir()
    reconciliation = pipeline.check(workspace / "incident.db", AS_OF)
    actual = pipeline.report(workspace / "incident.db")
    baseline = json.loads((workspace / "baseline-revenue.json").read_text(encoding="utf-8"))
    _write_json(
        evidence / "run-metadata.json",
        {
            "run_id": "run-20260107-0942",
            "started_at": "2026-01-07T09:42:00+00:00",
            "completed_at": "2026-01-07T09:42:03+00:00",
            "process_exit_code": 0,
            "status": "completed",
            "deployment": "revenue-2.0.0",
            "checkpoint": EXPECTED_CHECKPOINT,
            "counts": run_result,
        },
    )
    _write_json(evidence / "reconciliation.json", reconciliation)
    _write_json(
        evidence / "quality-results.json",
        {
            "run_id": "run-20260107-0942",
            "schema_check": "pass",
            "row_count_check": "pass",
            "freshness_check": "pass",
            "revenue_reconciliation": "fail",
            "failed_checks": 1,
        },
    )
    _write_json(
        evidence / "change-record.json",
        {
            "change_id": "change-204",
            "deployed_at": "2026-01-07T09:35:00+00:00",
            "previous_version": "revenue-1.0.0",
            "deployed_version": "revenue-2.0.0",
            "summary": "Use the event-history table as the publication source.",
            "owner_role": "analytics-engineering",
            "rollback_available": True,
        },
    )
    _write_json(
        evidence / "consumer-report.json",
        {
            "reported_at": "2026-01-07T10:02:00+00:00",
            "consumer": "fictional-finance-dashboard",
            "message": "Revenue for one recent order date is higher than the approved baseline.",
            "baseline": baseline,
            "observed": actual,
        },
    )
    (evidence / "pipeline.log").write_text(
        "\n".join(
            (
                "2026-01-07T09:42:00Z INFO run_started run_id=run-20260107-0942",
                "2026-01-07T09:42:01Z INFO input_validated rows=6",
                "2026-01-07T09:42:01Z INFO bronze_committed versions=6",
                "2026-01-07T09:42:02Z INFO silver_rebuilt current_orders=5",
                "2026-01-07T09:42:02Z INFO gold_published deployment=revenue-2.0.0",
                "2026-01-07T09:42:03Z INFO checkpoint_committed position=source-position-0006",
                "2026-01-07T09:42:03Z INFO run_completed exit_code=0",
                "2026-01-07T10:00:00Z WARN revenue_reconciliation_failed partitions=1",
            )
        )
        + "\n",
        encoding="utf-8",
    )


def prepare(workspace: Path) -> dict[str, object]:
    """Create a disposable workspace containing a successful but incorrect publication."""
    if workspace.exists() and any(workspace.iterdir()):
        raise GameDayError("workspace must not exist or must be empty")
    workspace.mkdir(parents=True, exist_ok=True)
    input_path = workspace / "orders.csv"
    shutil.copyfile(SOURCE, input_path)
    database = workspace / "incident.db"
    run_result = pipeline.run(input_path, database)
    baseline = pipeline.report(database)
    if baseline != EXPECTED_REVENUE:
        raise GameDayError("committed incident fixture no longer matches its expected baseline")
    _write_json(workspace / "baseline-revenue.json", baseline)
    with closing(sqlite3.connect(database)) as connection:
        with connection:
            _initialize_game_state(connection)
            _inject_defect(connection)
    _evidence(workspace, run_result)
    reconciliation = pipeline.check(database, AS_OF)
    return {
        "status": "incident_ready",
        "workspace": str(workspace),
        "pipeline_exit_code": 0,
        "pipeline_status": "completed",
        "reconciliation_status": reconciliation["status"],
        "evidence_files": len(list((workspace / "evidence").iterdir())),
    }


def _contain(database: Path, strategy: str) -> None:
    with closing(sqlite3.connect(database)) as connection:
        if "containment" in _completed_steps(connection, strategy):
            return
        state = _state(connection)
        selected = state["recovery_strategy"]
        if selected and selected != strategy:
            raise GameDayError(
                f"workspace already selected recovery strategy {selected!r}; do not mix strategies"
            )
        with connection:
            _set_state(connection, "recovery_strategy", strategy)
            _set_state(connection, "publication_enabled", "0")
            _set_state(connection, "incident_status", "contained")
            _mark_step(connection, strategy, "containment")


def _repair_rollback(workspace: Path, strategy: str) -> None:
    database = _database(workspace)
    with closing(sqlite3.connect(database)) as connection:
        if "repair" in _completed_steps(connection, strategy):
            return
    pipeline.run(workspace / "orders.csv", database)
    with closing(sqlite3.connect(database)) as connection:
        with connection:
            _set_state(connection, "active_deployment", "revenue-1.0.0")
            _set_state(connection, "incident_status", "repairing")
            _mark_step(connection, strategy, "repair")


def _repair_forward(database: Path, strategy: str) -> None:
    with closing(sqlite3.connect(database)) as connection:
        if "repair" in _completed_steps(connection, strategy):
            return
        with connection:
            connection.execute("DELETE FROM daily_revenue WHERE order_date = ?", (AFFECTED_DATE,))
            connection.execute(
                """
                INSERT INTO daily_revenue
                SELECT order_date, COUNT(*), SUM(amount_cents)
                FROM silver_orders
                WHERE status = 'paid' AND order_date = ?
                GROUP BY order_date
                """,
                (AFFECTED_DATE,),
            )
            _set_state(connection, "active_deployment", "revenue-2.0.1")
            _set_state(connection, "incident_status", "repairing")
            _mark_step(connection, strategy, "repair")


def _data_violations(workspace: Path) -> list[str]:
    database = _database(workspace)
    baseline = json.loads((workspace / "baseline-revenue.json").read_text(encoding="utf-8"))
    reconciliation = pipeline.check(database, AS_OF)
    violations = []
    if reconciliation["status"] != "pass":
        violations.append("silver-to-gold reconciliation failed")
    if baseline != EXPECTED_REVENUE:
        violations.append("generated baseline evidence differs from the committed expected result")
    if pipeline.report(database) != EXPECTED_REVENUE:
        violations.append("published revenue does not match the committed expected result")
    with closing(sqlite3.connect(database)) as connection:
        duplicate_versions = connection.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT order_id, updated_at FROM bronze_orders
                GROUP BY order_id, updated_at HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]
        silver_count, distinct_orders = connection.execute(
            "SELECT COUNT(*), COUNT(DISTINCT order_id) FROM silver_orders"
        ).fetchone()
        state = _state(connection)
    if duplicate_versions:
        violations.append("bronze contains duplicate logical versions")
    if silver_count != distinct_orders:
        violations.append("silver contains more than one current row per order")
    if state["checkpoint"] != EXPECTED_CHECKPOINT:
        violations.append("checkpoint does not match the complete synthetic input")
    return violations


def _finish_verification(workspace: Path, strategy: str) -> None:
    database = _database(workspace)
    with closing(sqlite3.connect(database)) as connection:
        if "verification" in _completed_steps(connection, strategy):
            return
    violations = _data_violations(workspace)
    if violations:
        raise GameDayError("recovery verification failed: " + "; ".join(violations))
    with closing(sqlite3.connect(database)) as connection:
        with connection:
            _set_state(connection, "publication_enabled", "1")
            _set_state(connection, "incident_status", "recovered")
            _mark_step(connection, strategy, "verification")


def recover(
    workspace: Path,
    strategy: str,
    *,
    fail_after: str | None = None,
) -> dict[str, object]:
    """Run a retry-safe recovery, optionally stopping after a committed step."""
    if strategy not in STRATEGIES:
        raise GameDayError(f"strategy must be one of: {', '.join(sorted(STRATEGIES))}")
    if fail_after is not None and fail_after not in {"containment", "repair"}:
        raise GameDayError("fail_after must be containment or repair")
    database = _database(workspace)
    _contain(database, strategy)
    if fail_after == "containment":
        raise InjectedFailure("injected interruption after committed containment")
    if strategy == "rollback-replay":
        _repair_rollback(workspace, strategy)
    else:
        _repair_forward(database, strategy)
    if fail_after == "repair":
        raise InjectedFailure("injected interruption after committed repair")
    _finish_verification(workspace, strategy)
    result = verify(workspace)
    _write_json(workspace / "recovery-result.json", result)
    return result


def verify(workspace: Path) -> dict[str, object]:
    """Validate reconciliation, invariants, checkpoint, and final recovery state."""
    database = _database(workspace)
    violations = _data_violations(workspace)
    with closing(sqlite3.connect(database)) as connection:
        state = _state(connection)
        strategy = state["recovery_strategy"]
        steps = _completed_steps(connection, strategy) if strategy else set()
    if state["publication_enabled"] != "1":
        violations.append("publication is still disabled")
    if state["incident_status"] != "recovered":
        violations.append("incident is not marked recovered")
    if strategy not in STRATEGIES:
        violations.append("no supported recovery strategy is recorded")
    missing_steps = set(STEPS) - steps
    if missing_steps:
        violations.append("recovery steps are incomplete: " + ", ".join(sorted(missing_steps)))
    return {
        "status": "pass" if not violations else "fail",
        "strategy": strategy or None,
        "active_deployment": state["active_deployment"],
        "checkpoint": state["checkpoint"],
        "completed_steps": sorted(steps),
        "violations": violations,
    }


def review_response(path: Path) -> dict[str, object]:
    """Check that a learner response contains evidence-based, owned follow-up actions."""
    try:
        response = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GameDayError(f"cannot read learner response {path}: {exc}") from exc
    if not isinstance(response, dict):
        raise GameDayError("learner response must be a JSON object")
    violations = []
    required_text = (
        "incident_commander_role",
        "severity",
        "severity_reason",
        "affected_window",
        "containment_decision",
        "recovery_strategy",
        "stakeholder_update",
    )
    for field in required_text:
        if not isinstance(response.get(field), str) or not response[field].strip():
            violations.append(f"{field} must be a non-empty string")
    for field in (
        "owner_roles",
        "timeline",
        "facts",
        "assumptions",
        "decisions",
        "hindsight",
        "verification_evidence",
    ):
        if not isinstance(response.get(field), list) or not response[field]:
            violations.append(f"{field} must be a non-empty list")
    actions = response.get("actions")
    if not isinstance(actions, list) or not actions:
        violations.append("actions must be a non-empty list")
        actions = []
    vague_phrases = {"be more careful", "monitor better", "improve process", "communicate more"}
    categories = {"prevention", "detection", "containment", "recovery"}
    for index, action in enumerate(actions, start=1):
        if not isinstance(action, dict):
            violations.append(f"action {index} must be an object")
            continue
        description = str(action.get("description", "")).strip().casefold()
        if not description or description in vague_phrases:
            violations.append(f"action {index} needs a specific technical or process change")
        if action.get("category") not in categories:
            violations.append(f"action {index} category must map to prevention/detection/containment/recovery")
        for field in ("owner_role", "due", "evidence"):
            if not isinstance(action.get(field), str) or not action[field].strip():
                violations.append(f"action {index} {field} must be a non-empty string")
    return {"status": "pass" if not violations else "fail", "violations": violations}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare_command = subparsers.add_parser("prepare", help="create the disposable incident")
    prepare_command.add_argument("--workspace", type=Path, required=True)
    recover_command = subparsers.add_parser("recover", help="run a retry-safe recovery")
    recover_command.add_argument("--workspace", type=Path, required=True)
    recover_command.add_argument("--strategy", choices=sorted(STRATEGIES), required=True)
    recover_command.add_argument("--fail-after", choices=("containment", "repair"))
    verify_command = subparsers.add_parser("verify", help="verify the final recovered state")
    verify_command.add_argument("--workspace", type=Path, required=True)
    response_command = subparsers.add_parser(
        "review-response", help="validate an incident response JSON"
    )
    response_command.add_argument("--response", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(args.workspace)
        elif args.command == "recover":
            result = recover(args.workspace, args.strategy, fail_after=args.fail_after)
        elif args.command == "verify":
            result = verify(args.workspace)
        else:
            result = review_response(args.response)
    except GameDayError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    if result.get("status") == "fail":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
