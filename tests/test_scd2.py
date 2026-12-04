import contextlib
import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from launchpad.scd2 import (
    EVENT_COLUMNS,
    SCD2Error,
    apply_events,
    as_of_orders,
    dimension_rows,
    main,
    read_events,
    verify,
)

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "labs" / "04-scd2"
INITIAL = LAB / "initial-events.csv"
LATE = LAB / "late-arriving-events.csv"
CONFLICT = LAB / "conflicting-event.csv"
ORDERS = LAB / "orders.csv"


class SCD2LabTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.database = self.directory / "scd2.db"

    def write_events(self, name, rows):
        path = self.directory / name
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(EVENT_COLUMNS)
            writer.writerows(rows)
        return path

    def test_initial_load_and_identical_replay_are_deterministic(self):
        first = apply_events(INITIAL, self.database)
        self.assertEqual(first, {
            "input_rows": 6,
            "unique_input_events": 5,
            "inserted_events": 5,
            "stored_events": 5,
            "dimension_rows": 4,
            "current_customers": 3,
        })
        before = dimension_rows(self.database)

        replay = apply_events(INITIAL, self.database)

        self.assertEqual(replay, {**first, "inserted_events": 0})
        self.assertEqual(dimension_rows(self.database), before)
        self.assertEqual(verify(self.database), {
            "status": "pass",
            "stored_events": 5,
            "dimension_rows": 4,
            "current_customers": 3,
            "violations": [],
        })

    def test_equal_effective_time_uses_source_order_without_zero_length_row(self):
        apply_events(INITIAL, self.database)
        rows = [row for row in dimension_rows(self.database) if row["customer_id"] == "cust-003"]

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["segment"], "enterprise")
        self.assertEqual(rows[0]["source_event_id"], "evt-c3-002")
        self.assertEqual(rows[0]["is_current"], 1)
        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM customer_events WHERE customer_id = 'cust-003'"
                ).fetchone()[0],
                2,
            )

    def test_late_arrival_splits_interval_and_does_not_change_other_customers(self):
        apply_events(INITIAL, self.database)
        unrelated_before = {
            row["customer_id"]: row
            for row in dimension_rows(self.database)
            if row["customer_id"] != "cust-001"
        }

        result = apply_events(LATE, self.database)

        self.assertEqual(result["inserted_events"], 1)
        self.assertEqual(result["dimension_rows"], 5)
        customer = [
            row for row in dimension_rows(self.database) if row["customer_id"] == "cust-001"
        ]
        self.assertEqual(
            [(row["segment"], row["effective_from"], row["effective_to"], row["is_current"])
             for row in customer],
            [
                ("consumer", "2026-01-01T00:00:00+00:00", "2026-02-01T00:00:00+00:00", 0),
                ("growth", "2026-02-01T00:00:00+00:00", "2026-03-01T00:00:00+00:00", 0),
                ("enterprise", "2026-03-01T00:00:00+00:00", None, 1),
            ],
        )
        unrelated_after = {
            row["customer_id"]: row
            for row in dimension_rows(self.database)
            if row["customer_id"] != "cust-001"
        }
        self.assertEqual(unrelated_after, unrelated_before)
        self.assertEqual(apply_events(LATE, self.database)["inserted_events"], 0)

    def test_conflicting_event_id_rolls_back_without_changing_valid_state(self):
        apply_events(INITIAL, self.database)
        before_rows = dimension_rows(self.database)
        before_check = verify(self.database)

        with self.assertRaisesRegex(SCD2Error, "evt-c1-001.*conflicts"):
            apply_events(CONFLICT, self.database)

        self.assertEqual(dimension_rows(self.database), before_rows)
        self.assertEqual(verify(self.database), before_check)

    def test_ambiguous_equal_time_and_order_rolls_back(self):
        apply_events(INITIAL, self.database)
        ambiguous = self.write_events("ambiguous.csv", [[
            "evt-c2-ambiguous", "cust-002", "2026-01-15T00:00:00Z", "10",
            "Ravi Fictional", "enterprise",
        ]])

        with self.assertRaisesRegex(SCD2Error, "ambiguous events"):
            apply_events(ambiguous, self.database)

        self.assertEqual(verify(self.database)["status"], "pass")
        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM customer_events WHERE event_id = 'evt-c2-ambiguous'"
                ).fetchone()[0],
                0,
            )

    def test_as_of_join_obeys_half_open_boundaries(self):
        apply_events(INITIAL, self.database)
        apply_events(LATE, self.database)

        joined = as_of_orders(self.database, ORDERS)

        self.assertEqual(
            [(row["order_id"], row["segment"]) for row in joined],
            [
                ("ord-001", "consumer"),
                ("ord-002", "growth"),
                ("ord-003", "enterprise"),
                ("ord-004", "small_business"),
                ("ord-005", "enterprise"),
            ],
        )
        customer_rows = {
            row["segment"]: row["customer_sk"]
            for row in dimension_rows(self.database)
            if row["customer_id"] == "cust-001"
        }
        for row in joined[:3]:
            self.assertEqual(row["customer_sk"], customer_rows[row["segment"]])

    def test_verification_reconciles_dimension_to_ledger(self):
        apply_events(INITIAL, self.database)
        with closing(sqlite3.connect(self.database)) as connection:
            with connection:
                connection.execute(
                    "UPDATE dim_customer SET segment = 'tampered' WHERE customer_id = 'cust-002'"
                )

        result = verify(self.database)

        self.assertEqual(result["status"], "fail")
        self.assertIn("dimension rows do not reconcile", result["violations"][0])

    def test_constraints_and_verification_detect_invalid_intervals(self):
        apply_events(INITIAL, self.database)
        with closing(sqlite3.connect(self.database)) as connection:
            with connection:
                current = connection.execute(
                    "SELECT * FROM dim_customer WHERE customer_id = 'cust-002'"
                ).fetchone()
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        "INSERT INTO dim_customer VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            "cus_extra_current",
                            "cust-002",
                            current[2],
                            current[3],
                            "2026-02-01T00:00:00+00:00",
                            None,
                            1,
                            current[7],
                        ),
                    )
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        "UPDATE dim_customer SET effective_to = effective_from "
                        "WHERE customer_id = 'cust-001' AND is_current = 0"
                    )
                connection.execute(
                    "UPDATE dim_customer SET effective_to = '2026-04-01T00:00:00+00:00' "
                    "WHERE customer_id = 'cust-001' AND is_current = 0"
                )

        result = verify(self.database)

        self.assertEqual(result["status"], "fail")
        self.assertIn("customer validity intervals overlap", result["violations"])
        self.assertIn(
            "dimension rows do not reconcile with the event ledger", result["violations"]
        )

    def test_invalid_input_is_rejected_before_database_creation(self):
        invalid = self.write_events("invalid.csv", [[
            "evt-1", "cust-1", "2026-01-01T00:00:00", "-1", "Fictional", "consumer"
        ]])
        with self.assertRaisesRegex(SCD2Error, "include a timezone|between 0"):
            apply_events(invalid, self.database)
        self.assertFalse(self.database.exists())

        invalid.write_text("event_id,customer_id\na,b\n", encoding="utf-8")
        with self.assertRaisesRegex(SCD2Error, "exactly these columns"):
            read_events(invalid)
        self.assertFalse(self.database.exists())

        too_large = self.write_events("too-large.csv", [[
            "evt-1", "cust-1", "2026-01-01T00:00:00Z", str(2**63),
            "Fictional", "consumer",
        ]])
        with self.assertRaisesRegex(SCD2Error, "between 0"):
            apply_events(too_large, self.database)
        self.assertFalse(self.database.exists())

        non_utf8 = self.directory / "non-utf8.csv"
        non_utf8.write_bytes(b"\xff")
        with self.assertRaisesRegex(SCD2Error, "cannot read"):
            apply_events(non_utf8, self.database)
        self.assertFalse(self.database.exists())

    def run_cli(self, *args):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch("sys.argv", ["launchpad.scd2", *args]),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            try:
                main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_outputs_json_and_conflict_is_actionable(self):
        code, output, error = self.run_cli(
            "apply", "--input", str(INITIAL), "--db", str(self.database)
        )
        self.assertEqual(code, 0)
        self.assertNotIn("error:", error)
        self.assertNotIn("Traceback", error)
        self.assertEqual(json.loads(output)["dimension_rows"], 4)

        code, output, error = self.run_cli("verify", "--db", str(self.database))
        self.assertEqual(code, 0)
        self.assertNotIn("error:", error)
        self.assertNotIn("Traceback", error)
        self.assertEqual(json.loads(output)["status"], "pass")

        code, output, error = self.run_cli(
            "apply", "--input", str(CONFLICT), "--db", str(self.database)
        )
        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("evt-c1-001", error)
        self.assertNotIn("Traceback", error)


if __name__ == "__main__":
    unittest.main()
