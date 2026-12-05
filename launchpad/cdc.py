"""Replay deterministic local CDC events with durable checkpoints."""

import argparse
import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

SNAPSHOT_COLUMNS = ("customer_id", "customer_name", "segment")
EVENT_COLUMNS = (
    "source_position",
    "event_id",
    "operation",
    "customer_id",
    "customer_name",
    "segment",
)
EXPECTED_COLUMNS = ("customer_id", "customer_name", "segment", "last_position")
OPERATIONS = {"insert", "update", "delete"}
SQLITE_INTEGER_MAX = 2**63 - 1


class CDCError(ValueError):
    """Invalid input or unsafe CDC state with an actionable explanation."""


class InjectedFailure(CDCError):
    """Intentional failure used to demonstrate transactional recovery."""


@dataclass(frozen=True)
class ChangeEvent:
    source_position: int
    event_id: str
    operation: str
    customer_id: str
    customer_name: str
    segment: str

    def values(self) -> tuple[object, ...]:
        return (
            self.source_position,
            self.event_id,
            self.operation,
            self.customer_id,
            self.customer_name,
            self.segment,
        )


def _read_csv(path: Path, expected_columns: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle, strict=True)
            if reader.fieldnames is None or tuple(reader.fieldnames) != expected_columns:
                raise CDCError(
                    f"CSV must contain exactly these columns: {', '.join(expected_columns)}"
                )
            rows = []
            for row_number, row in enumerate(reader, start=2):
                if None in row or any(value is None for value in row.values()):
                    raise CDCError(f"row {row_number}: malformed CSV row")
                rows.append({key: value.strip() for key, value in row.items()})
    except CDCError:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise CDCError(f"cannot read {path}: {exc}") from exc
    if not rows:
        raise CDCError("CSV must contain at least one data row")
    return rows


def _parse_position(value: str, *, field: str, row_number: int) -> int:
    try:
        position = int(value)
    except ValueError as exc:
        raise CDCError(f"row {row_number}: {field} must be a non-negative integer") from exc
    if not 0 <= position <= SQLITE_INTEGER_MAX:
        raise CDCError(
            f"row {row_number}: {field} must be between 0 and {SQLITE_INTEGER_MAX}"
        )
    return position


def read_snapshot(path: Path) -> list[tuple[str, str, str]]:
    rows = _read_csv(path, SNAPSHOT_COLUMNS)
    customers = []
    seen = set()
    for row_number, row in enumerate(rows, start=2):
        for field in SNAPSHOT_COLUMNS:
            if not row[field]:
                raise CDCError(f"row {row_number}: {field} must not be empty")
        if row["customer_id"] in seen:
            raise CDCError(f"row {row_number}: duplicate customer_id {row['customer_id']!r}")
        seen.add(row["customer_id"])
        customers.append((row["customer_id"], row["customer_name"], row["segment"]))
    return customers


def read_events(path: Path) -> list[ChangeEvent]:
    rows = _read_csv(path, EVENT_COLUMNS)
    events = []
    for row_number, row in enumerate(rows, start=2):
        for field in ("event_id", "operation", "customer_id"):
            if not row[field]:
                raise CDCError(f"row {row_number}: {field} must not be empty")
        operation = row["operation"].lower()
        if operation not in OPERATIONS:
            raise CDCError(
                f"row {row_number}: operation must be one of {', '.join(sorted(OPERATIONS))}"
            )
        has_attributes = bool(row["customer_name"] and row["segment"])
        if operation == "delete" and (row["customer_name"] or row["segment"]):
            raise CDCError(f"row {row_number}: delete attributes must be empty")
        if operation != "delete" and not has_attributes:
            raise CDCError(f"row {row_number}: {operation} attributes must not be empty")
        events.append(
            ChangeEvent(
                source_position=_parse_position(
                    row["source_position"], field="source_position", row_number=row_number
                ),
                event_id=row["event_id"],
                operation=operation,
                customer_id=row["customer_id"],
                customer_name=row["customer_name"],
                segment=row["segment"],
            )
        )
    return events


def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS cdc_metadata (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            snapshot_position INTEGER NOT NULL CHECK (snapshot_position >= 0),
            snapshot_rows INTEGER NOT NULL CHECK (snapshot_rows >= 0),
            snapshot_sha256 TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cdc_checkpoint (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            source_position INTEGER NOT NULL CHECK (source_position >= 0)
        );
        CREATE TABLE IF NOT EXISTS cdc_events (
            source_position INTEGER PRIMARY KEY CHECK (source_position >= 0),
            event_id TEXT NOT NULL UNIQUE,
            operation TEXT NOT NULL CHECK (operation IN ('insert', 'update', 'delete')),
            customer_id TEXT NOT NULL,
            customer_name TEXT NOT NULL,
            segment TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS cdc_target (
            customer_id TEXT PRIMARY KEY,
            customer_name TEXT NOT NULL,
            segment TEXT NOT NULL,
            last_position INTEGER NOT NULL CHECK (last_position >= 0)
        );
    """)


def load_snapshot(source: Path, database: Path, through_position: int) -> dict[str, object]:
    if not 0 <= through_position <= SQLITE_INTEGER_MAX:
        raise CDCError(f"through_position must be between 0 and {SQLITE_INTEGER_MAX}")
    customers = read_snapshot(source)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection:
        initialize(connection)
        if connection.execute("SELECT 1 FROM cdc_metadata").fetchone():
            raise CDCError("snapshot already loaded; use a new database or continue with replay")
        with connection:
            connection.executemany(
                "INSERT INTO cdc_target VALUES (?, ?, ?, ?)",
                ((*customer, through_position) for customer in customers),
            )
            connection.execute(
                "INSERT INTO cdc_metadata VALUES (1, ?, ?, ?)",
                (through_position, len(customers), digest),
            )
            connection.execute(
                "INSERT INTO cdc_checkpoint VALUES (1, ?)", (through_position,)
            )
    return {
        "status": "loaded",
        "snapshot_position": through_position,
        "snapshot_rows": len(customers),
        "checkpoint": through_position,
        "snapshot_sha256": digest,
    }


def replay_events(
    source: Path,
    database: Path,
    *,
    fail_after_target: int | None = None,
) -> dict[str, object]:
    events = read_events(source)
    if fail_after_target is not None and not 0 <= fail_after_target <= SQLITE_INTEGER_MAX:
        raise CDCError(f"fail_after_target must be between 0 and {SQLITE_INTEGER_MAX}")
    applied = 0
    duplicates = 0
    with closing(_open_existing(database)) as connection:
        starting_checkpoint = _checkpoint(connection)
        for event in events:
            outcome = _apply_event(connection, event, fail_after_target=fail_after_target)
            applied += outcome == "applied"
            duplicates += outcome == "duplicate"
        checkpoint = _checkpoint(connection)
        target_rows = connection.execute("SELECT COUNT(*) FROM cdc_target").fetchone()[0]
    return {
        "status": "replayed",
        "input_events": len(events),
        "applied_events": applied,
        "duplicate_events": duplicates,
        "starting_checkpoint": starting_checkpoint,
        "checkpoint": checkpoint,
        "target_rows": target_rows,
    }


def _apply_event(
    connection: sqlite3.Connection,
    event: ChangeEvent,
    *,
    fail_after_target: int | None,
) -> str:
    with connection:
        checkpoint = _checkpoint(connection)
        if event.source_position <= checkpoint:
            stored = connection.execute(
                """
                SELECT source_position, event_id, operation, customer_id, customer_name, segment
                FROM cdc_events WHERE source_position = ? OR event_id = ?
                """,
                (event.source_position, event.event_id),
            ).fetchall()
            if len(stored) == 1 and stored[0] == event.values():
                return "duplicate"
            raise CDCError(
                f"event {event.event_id!r} at position {event.source_position} conflicts with "
                f"checkpoint {checkpoint} or the stored event ledger"
            )
        expected = checkpoint + 1
        if event.source_position != expected:
            raise CDCError(
                f"source position gap: expected {expected}, received {event.source_position}; "
                "processing stopped at the last safe checkpoint"
            )
        event_id_row = connection.execute(
            "SELECT source_position FROM cdc_events WHERE event_id = ?", (event.event_id,)
        ).fetchone()
        if event_id_row:
            raise CDCError(
                f"event_id {event.event_id!r} was already stored at position {event_id_row[0]}"
            )
        _mutate_target(connection, event)
        connection.execute("INSERT INTO cdc_events VALUES (?, ?, ?, ?, ?, ?)", event.values())
        if event.source_position == fail_after_target:
            raise InjectedFailure(
                f"injected failure after target write at position {event.source_position}; "
                "the event transaction was rolled back"
            )
        connection.execute(
            "UPDATE cdc_checkpoint SET source_position = ? WHERE singleton = 1",
            (event.source_position,),
        )
    return "applied"


def _mutate_target(connection: sqlite3.Connection, event: ChangeEvent) -> None:
    current = connection.execute(
        "SELECT customer_name, segment FROM cdc_target WHERE customer_id = ?",
        (event.customer_id,),
    ).fetchone()
    if event.operation == "insert":
        if current is not None:
            raise CDCError(f"insert requires absent customer {event.customer_id!r}")
        connection.execute(
            "INSERT INTO cdc_target VALUES (?, ?, ?, ?)",
            (event.customer_id, event.customer_name, event.segment, event.source_position),
        )
    elif event.operation == "update":
        if current is None:
            raise CDCError(f"update requires existing customer {event.customer_id!r}")
        connection.execute(
            """
            UPDATE cdc_target
            SET customer_name = ?, segment = ?, last_position = ?
            WHERE customer_id = ?
            """,
            (event.customer_name, event.segment, event.source_position, event.customer_id),
        )
    else:
        if current is None:
            raise CDCError(f"delete requires existing customer {event.customer_id!r}")
        connection.execute("DELETE FROM cdc_target WHERE customer_id = ?", (event.customer_id,))


def state(database: Path) -> dict[str, object]:
    with closing(_open_existing(database)) as connection:
        rows = [
            {
                "customer_id": row[0],
                "customer_name": row[1],
                "segment": row[2],
                "last_position": row[3],
            }
            for row in connection.execute(
                """
                SELECT customer_id, customer_name, segment, last_position
                FROM cdc_target ORDER BY customer_id
                """
            )
        ]
        return {"checkpoint": _checkpoint(connection), "customers": rows}


def verify(database: Path, expected_source: Path) -> dict[str, object]:
    expected_rows = _read_csv(expected_source, EXPECTED_COLUMNS)
    expected = []
    for row_number, row in enumerate(expected_rows, start=2):
        for field in ("customer_id", "customer_name", "segment"):
            if not row[field]:
                raise CDCError(f"row {row_number}: {field} must not be empty")
        expected.append(
            (
                row["customer_id"],
                row["customer_name"],
                row["segment"],
                _parse_position(
                    row["last_position"], field="last_position", row_number=row_number
                ),
            )
        )
    if len({row[0] for row in expected}) != len(expected):
        raise CDCError("expected CSV contains duplicate customer_id values")
    expected.sort()

    with closing(_open_existing(database)) as connection:
        checkpoint = _checkpoint(connection)
        metadata = connection.execute(
            "SELECT snapshot_position, snapshot_rows FROM cdc_metadata WHERE singleton = 1"
        ).fetchone()
        positions = [row[0] for row in connection.execute(
            "SELECT source_position FROM cdc_events ORDER BY source_position"
        )]
        actual = connection.execute(
            """
            SELECT customer_id, customer_name, segment, last_position
            FROM cdc_target ORDER BY customer_id
            """
        ).fetchall()
        violations = []
        expected_event_count = checkpoint - metadata[0]
        contiguous = (
            expected_event_count >= 0
            and len(positions) == expected_event_count
            and all(
                position == metadata[0] + index
                for index, position in enumerate(positions, start=1)
            )
        )
        if not contiguous:
            violations.append("event ledger is not contiguous through the checkpoint")
        if positions and positions[-1] != checkpoint:
            violations.append("checkpoint does not match the latest stored event")
        if any(row[3] > checkpoint for row in actual):
            violations.append("target row is newer than the checkpoint")
        if actual != expected:
            violations.append("target rows do not match the expected reconciliation fixture")
    return {
        "status": "pass" if not violations else "fail",
        "checkpoint": checkpoint,
        "snapshot_rows": metadata[1],
        "stored_events": len(positions),
        "target_rows": len(actual),
        "violations": violations,
    }


def _checkpoint(connection: sqlite3.Connection) -> int:
    row = connection.execute(
        "SELECT source_position FROM cdc_checkpoint WHERE singleton = 1"
    ).fetchone()
    if row is None:
        raise CDCError("snapshot is not initialized; run the snapshot command first")
    return row[0]


def _open_existing(database: Path) -> sqlite3.Connection:
    if not database.is_file():
        raise CDCError(f"database not found: {database}; run the snapshot command first")
    connection = sqlite3.connect(f"file:{database}?mode=rw", uri=True)
    try:
        initialize(connection)
    except Exception:
        connection.close()
        raise
    return connection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot_command = commands.add_parser("snapshot", help="load the initial snapshot")
    snapshot_command.add_argument("--input", type=Path, required=True)
    snapshot_command.add_argument("--through-position", type=int, required=True)
    snapshot_command.add_argument("--db", type=Path, required=True)
    replay_command = commands.add_parser("replay", help="apply ordered CDC events")
    replay_command.add_argument("--input", type=Path, required=True)
    replay_command.add_argument("--db", type=Path, required=True)
    replay_command.add_argument("--fail-after-target", type=int)
    show_command = commands.add_parser("show", help="show checkpoint and target rows")
    show_command.add_argument("--db", type=Path, required=True)
    verify_command = commands.add_parser("verify", help="verify ledger and expected target")
    verify_command.add_argument("--db", type=Path, required=True)
    verify_command.add_argument("--expected", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            result = load_snapshot(args.input, args.db, args.through_position)
        elif args.command == "replay":
            result = replay_events(
                args.input, args.db, fail_after_target=args.fail_after_target
            )
        elif args.command == "show":
            result = state(args.db)
        else:
            result = verify(args.db, args.expected)
    except (CDCError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.command == "verify" and result["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
