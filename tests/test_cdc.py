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

from launchpad.cdc import (
    EVENT_COLUMNS,
    CDCError,
    InjectedFailure,
    load_snapshot,
    main,
    read_events,
    replay_events,
    state,
    verify,
)

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "labs" / "05-cdc"
SNAPSHOT = LAB / "snapshot.csv"
CHANGES = LAB / "changes.csv"
GAP = LAB / "changes-with-gap.csv"
CONFLICT = LAB / "conflicting-event.csv"
EXPECTED = LAB / "expected-final.csv"


class CDCReplayTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.database = self.directory / "cdc.db"

    def load_snapshot(self):
        return load_snapshot(SNAPSHOT, self.database, 100)

    def write_events(self, name, rows):
        path = self.directory / name
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(EVENT_COLUMNS)
            writer.writerows(rows)
        return path

    def test_snapshot_replay_and_reconciliation(self):
        snapshot = self.load_snapshot()

        replay = replay_events(CHANGES, self.database)

        self.assertEqual(snapshot["status"], "loaded")
        self.assertEqual(snapshot["snapshot_position"], 100)
        self.assertEqual(snapshot["snapshot_rows"], 3)
        self.assertEqual(len(snapshot["snapshot_sha256"]), 64)
        self.assertEqual(replay, {
            "status": "replayed",
            "input_events": 7,
            "applied_events": 6,
            "duplicate_events": 1,
            "starting_checkpoint": 100,
            "checkpoint": 106,
            "target_rows": 4,
        })
        self.assertEqual(verify(self.database, EXPECTED), {
            "status": "pass",
            "checkpoint": 106,
            "snapshot_rows": 3,
            "stored_events": 6,
            "target_rows": 4,
            "violations": [],
        })
        self.assertEqual(
            [(row["customer_id"], row["segment"]) for row in state(self.database)["customers"]],
            [
                ("cust-001", "enterprise"),
                ("cust-002", "enterprise"),
                ("cust-004", "growth"),
                ("cust-005", "small_business"),
            ],
        )

    def test_full_replay_is_idempotent(self):
        self.load_snapshot()
        replay_events(CHANGES, self.database)
        before = state(self.database)

        result = replay_events(CHANGES, self.database)

        self.assertEqual(result["applied_events"], 0)
        self.assertEqual(result["duplicate_events"], 7)
        self.assertEqual(result["starting_checkpoint"], 106)
        self.assertEqual(result["checkpoint"], 106)
        self.assertEqual(state(self.database), before)

    def test_failure_after_target_write_rolls_back_current_event_and_recovers(self):
        self.load_snapshot()

        with self.assertRaisesRegex(InjectedFailure, "position 103.*rolled back"):
            replay_events(CHANGES, self.database, fail_after_target=103)

        interrupted = state(self.database)
        self.assertEqual(interrupted["checkpoint"], 102)
        customers = {row["customer_id"]: row for row in interrupted["customers"]}
        self.assertEqual(customers["cust-002"]["segment"], "small_business")
        self.assertIn("cust-004", customers)
        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT source_position FROM cdc_events ORDER BY source_position"
                ).fetchall(),
                [(101,), (102,)],
            )

        recovered = replay_events(CHANGES, self.database)

        self.assertEqual(recovered["applied_events"], 4)
        self.assertEqual(recovered["duplicate_events"], 3)
        self.assertEqual(verify(self.database, EXPECTED)["status"], "pass")

    def test_gap_stops_at_last_safe_checkpoint_then_complete_log_recovers(self):
        self.load_snapshot()

        with self.assertRaisesRegex(CDCError, "expected 104, received 105"):
            replay_events(GAP, self.database)

        self.assertEqual(state(self.database)["checkpoint"], 103)
        recovered = replay_events(CHANGES, self.database)
        self.assertEqual(recovered["applied_events"], 3)
        self.assertEqual(recovered["duplicate_events"], 4)
        self.assertEqual(verify(self.database, EXPECTED)["status"], "pass")

    def test_conflicting_and_out_of_order_events_do_not_change_state(self):
        self.load_snapshot()
        replay_events(CHANGES, self.database)
        before = state(self.database)

        with self.assertRaisesRegex(CDCError, "conflicts with checkpoint"):
            replay_events(CONFLICT, self.database)

        unknown_old = self.write_events("unknown-old.csv", [[
            "100", "evt-unknown", "update", "cust-001", "Asha Fictional", "consumer"
        ]])
        with self.assertRaisesRegex(CDCError, "conflicts with checkpoint"):
            replay_events(unknown_old, self.database)
        self.assertEqual(state(self.database), before)

    def test_invalid_operation_transition_rolls_back_event(self):
        self.load_snapshot()
        missing_update = self.write_events("missing-update.csv", [[
            "101", "evt-missing", "update", "cust-999", "Nobody Fictional", "consumer"
        ]])

        with self.assertRaisesRegex(CDCError, "update requires existing customer"):
            replay_events(missing_update, self.database)

        self.assertEqual(state(self.database)["checkpoint"], 100)
        with closing(sqlite3.connect(self.database)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM cdc_events").fetchone()[0], 0)

    def test_verification_detects_target_and_ledger_tampering(self):
        self.load_snapshot()
        replay_events(CHANGES, self.database)
        with closing(sqlite3.connect(self.database)) as connection:
            with connection:
                connection.execute(
                    "UPDATE cdc_target SET segment = 'tampered' WHERE customer_id = 'cust-001'"
                )
                connection.execute("DELETE FROM cdc_events WHERE source_position = 104")

        result = verify(self.database, EXPECTED)

        self.assertEqual(result["status"], "fail")
        self.assertIn("event ledger is not contiguous through the checkpoint", result["violations"])
        self.assertIn(
            "target rows do not match the expected reconciliation fixture", result["violations"]
        )

    def test_invalid_input_is_rejected_before_database_creation(self):
        invalid_delete = self.write_events("invalid-delete.csv", [[
            "101", "evt-101", "delete", "cust-001", "must", "be-empty"
        ]])
        with self.assertRaisesRegex(CDCError, "delete attributes must be empty"):
            replay_events(invalid_delete, self.database)
        self.assertFalse(self.database.exists())

        malformed = self.directory / "malformed.csv"
        malformed.write_text("source_position,event_id\n101,evt-101\n", encoding="utf-8")
        with self.assertRaisesRegex(CDCError, "exactly these columns"):
            read_events(malformed)
        self.assertFalse(self.database.exists())

        non_utf8 = self.directory / "non-utf8.csv"
        non_utf8.write_bytes(b"\xff")
        with self.assertRaisesRegex(CDCError, "cannot read"):
            read_events(non_utf8)
        self.assertFalse(self.database.exists())

    def run_cli(self, *args):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch("sys.argv", ["launchpad.cdc", *args]),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            try:
                main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        return code, stdout.getvalue(), stderr.getvalue()

    def test_cli_json_failure_and_recovery(self):
        code, output, error = self.run_cli(
            "snapshot", "--input", str(SNAPSHOT), "--through-position", "100",
            "--db", str(self.database),
        )
        self.assertEqual(code, 0)
        self.assertNotIn("error:", error)
        self.assertEqual(json.loads(output)["checkpoint"], 100)

        code, output, error = self.run_cli(
            "replay", "--input", str(CHANGES), "--db", str(self.database),
            "--fail-after-target", "103",
        )
        self.assertEqual(code, 2)
        self.assertEqual(output, "")
        self.assertIn("rolled back", error)
        self.assertNotIn("Traceback", error)

        code, output, error = self.run_cli(
            "replay", "--input", str(CHANGES), "--db", str(self.database)
        )
        self.assertEqual(code, 0)
        self.assertNotIn("error:", error)
        self.assertEqual(json.loads(output)["checkpoint"], 106)


if __name__ == "__main__":
    unittest.main()
