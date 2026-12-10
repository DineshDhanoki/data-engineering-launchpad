import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from launchpad.incident_game_day import (
    InjectedFailure,
    prepare,
    recover,
    review_response,
    verify,
)

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "labs" / "08-incident-game-day"
REFERENCE_RESPONSE = LAB / "instructor" / "reference-response.json"


class IncidentGameDayTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def workspace(self, name="game-day"):
        return self.root / name

    def test_prepare_creates_successful_but_incorrect_publication(self):
        workspace = self.workspace()

        result = prepare(workspace)

        self.assertEqual(result["status"], "incident_ready")
        self.assertEqual(result["pipeline_exit_code"], 0)
        self.assertEqual(result["pipeline_status"], "completed")
        self.assertEqual(result["reconciliation_status"], "fail")
        self.assertEqual(result["evidence_files"], 6)
        run = json.loads((workspace / "evidence" / "run-metadata.json").read_text())
        reconciliation = json.loads(
            (workspace / "evidence" / "reconciliation.json").read_text()
        )
        self.assertEqual(run["process_exit_code"], 0)
        self.assertEqual(reconciliation["status"], "fail")
        self.assertEqual(
            [row["order_date"] for row in reconciliation["reconciliation"]["mismatched_dates"]],
            ["2026-01-05"],
        )
        self.assertEqual(verify(workspace)["status"], "fail")

    def test_both_recovery_strategies_converge_and_are_idempotent(self):
        expected_deployment = {
            "rollback-replay": "revenue-1.0.0",
            "forward-repair": "revenue-2.0.1",
        }
        for strategy, deployment in expected_deployment.items():
            with self.subTest(strategy=strategy):
                workspace = self.workspace(strategy)
                prepare(workspace)

                first = recover(workspace, strategy)
                second = recover(workspace, strategy)

                self.assertEqual(first, second)
                self.assertEqual(first["status"], "pass")
                self.assertEqual(first["active_deployment"], deployment)
                self.assertEqual(
                    first["completed_steps"], ["containment", "repair", "verification"]
                )
                self.assertEqual(first["violations"], [])

    def test_recovery_retries_after_each_injected_boundary(self):
        for strategy in ("rollback-replay", "forward-repair"):
            for boundary in ("containment", "repair"):
                with self.subTest(strategy=strategy, boundary=boundary):
                    workspace = self.workspace(f"{strategy}-{boundary}")
                    prepare(workspace)
                    with self.assertRaisesRegex(InjectedFailure, f"after committed {boundary}"):
                        recover(workspace, strategy, fail_after=boundary)

                    interrupted = verify(workspace)
                    self.assertEqual(interrupted["status"], "fail")
                    recovered = recover(workspace, strategy)
                    self.assertEqual(recovered["status"], "pass")
                    self.assertEqual(verify(workspace), recovered)

    def test_validator_detects_tampering_after_recovery(self):
        workspace = self.workspace()
        prepare(workspace)
        recover(workspace, "rollback-replay")
        with closing(sqlite3.connect(workspace / "incident.db")) as connection:
            with connection:
                connection.execute(
                    "UPDATE daily_revenue SET revenue_cents = 1 WHERE order_date = '2026-01-05'"
                )

        result = verify(workspace)

        self.assertEqual(result["status"], "fail")
        self.assertIn("silver-to-gold reconciliation failed", result["violations"])
        self.assertIn(
            "published revenue does not match the committed expected result", result["violations"]
        )

    def test_validator_does_not_trust_a_modified_generated_baseline(self):
        workspace = self.workspace()
        prepare(workspace)
        recover(workspace, "rollback-replay")
        (workspace / "baseline-revenue.json").write_text("[]\n", encoding="utf-8")

        result = verify(workspace)

        self.assertEqual(result["status"], "fail")
        self.assertIn(
            "generated baseline evidence differs from the committed expected result",
            result["violations"],
        )

    def test_response_review_accepts_owned_actions_and_rejects_vague_actions(self):
        self.assertEqual(review_response(REFERENCE_RESPONSE), {"status": "pass", "violations": []})
        response = json.loads(REFERENCE_RESPONSE.read_text(encoding="utf-8"))
        response["actions"][0]["description"] = "Be more careful"
        vague = self.root / "vague.json"
        vague.write_text(json.dumps(response), encoding="utf-8")

        result = review_response(vague)

        self.assertEqual(result["status"], "fail")
        self.assertIn("action 1 needs a specific technical or process change", result["violations"])

    def test_public_cli_prepares_recovers_and_verifies(self):
        workspace = self.workspace("cli")

        prepared = subprocess.run(
            [
                sys.executable,
                "-m",
                "launchpad.incident_game_day",
                "prepare",
                "--workspace",
                str(workspace),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(prepared.stdout)["status"], "incident_ready")
        before = subprocess.run(
            [
                sys.executable,
                "-m",
                "launchpad.incident_game_day",
                "verify",
                "--workspace",
                str(workspace),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(before.returncode, 1)
        self.assertEqual(json.loads(before.stdout)["status"], "fail")
        recovered = subprocess.run(
            [
                sys.executable,
                "-m",
                "launchpad.incident_game_day",
                "recover",
                "--workspace",
                str(workspace),
                "--strategy",
                "rollback-replay",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(recovered.stdout)["status"], "pass")


if __name__ == "__main__":
    unittest.main()
