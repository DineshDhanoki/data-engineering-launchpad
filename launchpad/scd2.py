"""Build and verify a deterministic local SCD Type 2 customer dimension."""

import argparse
import csv
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

EVENT_COLUMNS = (
    "event_id",
    "customer_id",
    "effective_at",
    "source_order",
    "customer_name",
    "segment",
)
ORDER_COLUMNS = ("order_id", "customer_id", "ordered_at", "amount_cents")
SQLITE_INTEGER_MAX = 2**63 - 1


class SCD2Error(ValueError):
    """Invalid input or dimension state with an actionable explanation."""


@dataclass(frozen=True)
class CustomerEvent:
    event_id: str
    customer_id: str
    effective_at: str
    source_order: int
    customer_name: str
    segment: str


def canonical_timestamp(value: str, *, field: str, row_number: int) -> str:
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise SCD2Error(f"row {row_number}: {field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SCD2Error(f"row {row_number}: {field} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def _read_csv(path: Path, expected_columns: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle, strict=True)
            if reader.fieldnames is None or tuple(reader.fieldnames) != expected_columns:
                raise SCD2Error(
                    f"CSV must contain exactly these columns: {', '.join(expected_columns)}"
                )
            rows = []
            for row_number, row in enumerate(reader, start=2):
                if None in row or any(value is None for value in row.values()):
                    raise SCD2Error(f"row {row_number}: malformed CSV row")
                rows.append({key: value.strip() for key, value in row.items()})
    except SCD2Error:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise SCD2Error(f"cannot read {path}: {exc}") from exc
    if not rows:
        raise SCD2Error("CSV must contain at least one data row")
    return rows


def read_events(path: Path) -> tuple[list[CustomerEvent], int]:
    rows = _read_csv(path, EVENT_COLUMNS)
    unique = {}
    for row_number, row in enumerate(rows, start=2):
        for field in ("event_id", "customer_id", "customer_name", "segment"):
            if not row[field]:
                raise SCD2Error(f"row {row_number}: {field} must not be empty")
        try:
            source_order = int(row["source_order"])
        except ValueError as exc:
            raise SCD2Error(f"row {row_number}: source_order must be a non-negative integer") from exc
        if not 0 <= source_order <= SQLITE_INTEGER_MAX:
            raise SCD2Error(
                f"row {row_number}: source_order must be between 0 and {SQLITE_INTEGER_MAX}"
            )
        event = CustomerEvent(
            event_id=row["event_id"],
            customer_id=row["customer_id"],
            effective_at=canonical_timestamp(
                row["effective_at"], field="effective_at", row_number=row_number
            ),
            source_order=source_order,
            customer_name=row["customer_name"],
            segment=row["segment"],
        )
        existing = unique.get(event.event_id)
        if existing is not None and existing != event:
            raise SCD2Error(
                f"row {row_number}: event_id {event.event_id!r} conflicts with an earlier row"
            )
        unique[event.event_id] = event
    return list(unique.values()), len(rows)


def initialize(connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS customer_events (
            event_id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            effective_at TEXT NOT NULL,
            source_order INTEGER NOT NULL CHECK (source_order >= 0),
            customer_name TEXT NOT NULL,
            segment TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS customer_events_rebuild
            ON customer_events(customer_id, effective_at, source_order);
        CREATE TABLE IF NOT EXISTS dim_customer (
            customer_sk TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            customer_name TEXT NOT NULL,
            segment TEXT NOT NULL,
            effective_from TEXT NOT NULL,
            effective_to TEXT,
            is_current INTEGER NOT NULL CHECK (is_current IN (0, 1)),
            source_event_id TEXT NOT NULL REFERENCES customer_events(event_id),
            UNIQUE (customer_id, effective_from),
            CHECK (
                (is_current = 1 AND effective_to IS NULL)
                OR (is_current = 0 AND effective_to IS NOT NULL AND effective_to > effective_from)
            )
        );
        CREATE UNIQUE INDEX IF NOT EXISTS dim_customer_one_current
            ON dim_customer(customer_id) WHERE is_current = 1;
    """)


def apply_events(source: Path, database: Path) -> dict[str, int]:
    events, input_rows = read_events(source)
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection:
        initialize(connection)
        inserted = 0
        affected = set()
        with connection:
            for event in events:
                existing = connection.execute(
                    """
                    SELECT event_id, customer_id, effective_at, source_order, customer_name, segment
                    FROM customer_events WHERE event_id = ?
                    """,
                    (event.event_id,),
                ).fetchone()
                values = (
                    event.event_id,
                    event.customer_id,
                    event.effective_at,
                    event.source_order,
                    event.customer_name,
                    event.segment,
                )
                if existing is None:
                    connection.execute(
                        "INSERT INTO customer_events VALUES (?, ?, ?, ?, ?, ?)", values
                    )
                    inserted += 1
                elif existing != values:
                    raise SCD2Error(
                        f"event_id {event.event_id!r} conflicts with the stored event"
                    )
                affected.add(event.customer_id)
            for customer_id in sorted(affected):
                _rebuild_customer(connection, customer_id)
        counts = _counts(connection)
    return {
        "input_rows": input_rows,
        "unique_input_events": len(events),
        "inserted_events": inserted,
        **counts,
    }


def _rebuild_customer(connection: sqlite3.Connection, customer_id: str) -> None:
    rows = connection.execute(
        """
        SELECT event_id, customer_id, effective_at, source_order, customer_name, segment
        FROM customer_events WHERE customer_id = ?
        ORDER BY effective_at, source_order, event_id
        """,
        (customer_id,),
    ).fetchall()
    winners = []
    for row in rows:
        event = CustomerEvent(*row)
        if winners and winners[-1].effective_at == event.effective_at:
            if winners[-1].source_order == event.source_order:
                raise SCD2Error(
                    f"customer {customer_id!r} has ambiguous events at "
                    f"{event.effective_at} with source_order {event.source_order}"
                )
            winners[-1] = event
        else:
            winners.append(event)
    connection.execute("DELETE FROM dim_customer WHERE customer_id = ?", (customer_id,))
    for index, event in enumerate(winners):
        effective_to = winners[index + 1].effective_at if index + 1 < len(winners) else None
        connection.execute(
            "INSERT INTO dim_customer VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                surrogate_key(event),
                event.customer_id,
                event.customer_name,
                event.segment,
                event.effective_at,
                effective_to,
                int(effective_to is None),
                event.event_id,
            ),
        )


def surrogate_key(event: CustomerEvent) -> str:
    identity = f"{event.customer_id}\x1f{event.effective_at}\x1f{event.event_id}"
    return "cus_" + hashlib.sha256(identity.encode()).hexdigest()[:20]


def dimension_rows(database: Path) -> list[dict[str, object]]:
    with closing(_open_existing(database)) as connection:
        columns = [item[1] for item in connection.execute("PRAGMA table_info(dim_customer)")]
        return [
            dict(zip(columns, row, strict=True))
            for row in connection.execute(
                "SELECT * FROM dim_customer ORDER BY customer_id, effective_from"
            )
        ]


def verify(database: Path) -> dict[str, object]:
    with closing(_open_existing(database)) as connection:
        counts = _counts(connection)
        violations = []
        duplicate_current = connection.execute("""
            SELECT customer_id FROM dim_customer
            GROUP BY customer_id HAVING SUM(is_current) <> 1
        """).fetchall()
        if duplicate_current:
            violations.append("each customer must have exactly one current row")
        overlap = connection.execute("""
            SELECT earlier.customer_id
            FROM dim_customer earlier JOIN dim_customer later
              ON earlier.customer_id = later.customer_id
             AND earlier.effective_from < later.effective_from
             AND (earlier.effective_to IS NULL OR earlier.effective_to > later.effective_from)
            LIMIT 1
        """).fetchone()
        if overlap:
            violations.append("customer validity intervals overlap")
        ambiguous = connection.execute("""
            SELECT customer_id, effective_at, source_order
            FROM customer_events
            GROUP BY customer_id, effective_at, source_order
            HAVING COUNT(*) > 1
            LIMIT 1
        """).fetchone()
        if ambiguous:
            violations.append("event ledger contains an ambiguous equal-time/equal-order change")
        expected = _expected_dimension(connection)
        actual = connection.execute("""
            SELECT customer_sk, customer_id, customer_name, segment, effective_from,
                   effective_to, is_current, source_event_id
            FROM dim_customer ORDER BY customer_id, effective_from
        """).fetchall()
        if actual != expected:
            violations.append("dimension rows do not reconcile with the event ledger")
    return {"status": "pass" if not violations else "fail", **counts, "violations": violations}


def _expected_dimension(connection: sqlite3.Connection) -> list[tuple[object, ...]]:
    customer_ids = [row[0] for row in connection.execute(
        "SELECT DISTINCT customer_id FROM customer_events ORDER BY customer_id"
    )]
    expected = []
    for customer_id in customer_ids:
        rows = connection.execute(
            """
            SELECT event_id, customer_id, effective_at, source_order, customer_name, segment
            FROM customer_events WHERE customer_id = ?
            ORDER BY effective_at, source_order, event_id
            """,
            (customer_id,),
        ).fetchall()
        winners = []
        for row in rows:
            event = CustomerEvent(*row)
            if winners and winners[-1].effective_at == event.effective_at:
                winners[-1] = event
            else:
                winners.append(event)
        for index, event in enumerate(winners):
            effective_to = winners[index + 1].effective_at if index + 1 < len(winners) else None
            expected.append((
                surrogate_key(event), event.customer_id, event.customer_name, event.segment,
                event.effective_at, effective_to, int(effective_to is None), event.event_id,
            ))
    return expected


def as_of_orders(database: Path, source: Path) -> list[dict[str, object]]:
    rows = _read_csv(source, ORDER_COLUMNS)
    orders = []
    for row_number, row in enumerate(rows, start=2):
        for field in ("order_id", "customer_id"):
            if not row[field]:
                raise SCD2Error(f"row {row_number}: {field} must not be empty")
        try:
            amount_cents = int(row["amount_cents"])
        except ValueError as exc:
            raise SCD2Error(f"row {row_number}: amount_cents must be a non-negative integer") from exc
        if not 0 <= amount_cents <= SQLITE_INTEGER_MAX:
            raise SCD2Error(
                f"row {row_number}: amount_cents must be between 0 and {SQLITE_INTEGER_MAX}"
            )
        orders.append((
            row["order_id"], row["customer_id"],
            canonical_timestamp(row["ordered_at"], field="ordered_at", row_number=row_number),
            amount_cents,
        ))
    with closing(_open_existing(database)) as connection:
        connection.execute(
            "CREATE TEMP TABLE orders(order_id TEXT, customer_id TEXT, ordered_at TEXT, amount_cents INTEGER)"
        )
        connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", orders)
        joined = connection.execute("""
            SELECT o.order_id, o.customer_id, o.ordered_at, o.amount_cents,
                   d.customer_sk, d.customer_name, d.segment
            FROM orders o LEFT JOIN dim_customer d
              ON o.customer_id = d.customer_id
             AND o.ordered_at >= d.effective_from
             AND (d.effective_to IS NULL OR o.ordered_at < d.effective_to)
            ORDER BY o.order_id
        """).fetchall()
    columns = (
        "order_id", "customer_id", "ordered_at", "amount_cents",
        "customer_sk", "customer_name", "segment",
    )
    return [dict(zip(columns, row, strict=True)) for row in joined]


def _counts(connection: sqlite3.Connection) -> dict[str, int]:
    return {
        "stored_events": connection.execute("SELECT COUNT(*) FROM customer_events").fetchone()[0],
        "dimension_rows": connection.execute("SELECT COUNT(*) FROM dim_customer").fetchone()[0],
        "current_customers": connection.execute(
            "SELECT COUNT(*) FROM dim_customer WHERE is_current = 1"
        ).fetchone()[0],
    }


def _open_existing(database: Path) -> sqlite3.Connection:
    if not database.is_file():
        raise SCD2Error(f"database not found: {database}; run the apply command first")
    connection = sqlite3.connect(f"file:{database}?mode=rw", uri=True)
    initialize(connection)
    return connection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    apply_command = commands.add_parser("apply", help="apply customer events and rebuild intervals")
    apply_command.add_argument("--input", type=Path, required=True)
    apply_command.add_argument("--db", type=Path, required=True)
    show_command = commands.add_parser("show", help="show dimension rows")
    show_command.add_argument("--db", type=Path, required=True)
    verify_command = commands.add_parser("verify", help="verify interval and ledger integrity")
    verify_command.add_argument("--db", type=Path, required=True)
    join_command = commands.add_parser("as-of", help="join orders to historical customer rows")
    join_command.add_argument("--db", type=Path, required=True)
    join_command.add_argument("--orders", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "apply":
            result = apply_events(args.input, args.db)
        elif args.command == "show":
            result = dimension_rows(args.db)
        elif args.command == "verify":
            result = verify(args.db)
        else:
            result = as_of_orders(args.db, args.orders)
    except (OSError, sqlite3.Error, SCD2Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.command == "verify" and result["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
