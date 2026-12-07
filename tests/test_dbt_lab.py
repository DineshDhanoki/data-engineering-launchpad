import csv
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "labs" / "07-dbt"


def load_workspace_module():
    path = LAB / "workspace.py"
    spec = importlib.util.spec_from_file_location("dbt_lab_workspace", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DbtLabArtifactTests(unittest.TestCase):
    def test_required_project_files_and_model_boundaries_exist(self):
        required = (
            "README.md",
            "dbt_project.yml",
            "profiles.yml",
            "requirements-dbt.in",
            "requirements-dbt.lock",
            "verify_lab.py",
            "workspace.py",
            "seeds/customers.csv",
            "seeds/orders_valid.csv",
            "seeds/orders_invalid.csv",
            "seeds/expected_daily_revenue.csv",
            "models/staging/stg_orders.sql",
            "models/marts/current_orders.sql",
            "models/marts/daily_revenue.sql",
            "tests/assert_daily_revenue_reconciles.sql",
        )
        for relative in required:
            with self.subTest(file=relative):
                self.assertTrue((LAB / relative).is_file())

    def test_fixtures_isolate_one_schema_valid_revenue_defect(self):
        with (LAB / "seeds" / "orders_valid.csv").open(newline="", encoding="utf-8") as file:
            valid = list(csv.DictReader(file))
        with (LAB / "seeds" / "orders_invalid.csv").open(newline="", encoding="utf-8") as file:
            invalid = list(csv.DictReader(file))

        self.assertEqual(len(valid), 8)
        self.assertEqual(len(invalid), 9)
        self.assertEqual(valid, invalid[:-1])
        duplicate = invalid[-1]
        self.assertEqual(duplicate["order_id"], "o106")
        self.assertEqual(duplicate["payment_reference"], "p104")
        self.assertEqual(duplicate["status"], "paid")
        self.assertEqual(duplicate["amount_cents"], "3000")

    def test_profile_is_local_and_contains_no_credential_fields(self):
        profile = (LAB / "profiles.yml").read_text(encoding="utf-8")
        project = (LAB / "dbt_project.yml").read_text(encoding="utf-8")
        self.assertIn("send_anonymous_usage_stats: false", project)
        self.assertIn("type: duckdb", profile)
        self.assertIn("DBT_DUCKDB_PATH", profile)
        self.assertNotRegex(
            profile.lower(),
            re.compile(r"(password|token|account|host|user):"),
        )

    def test_documentation_records_expected_results_failure_and_limits(self):
        readme = (LAB / "README.md").read_text(encoding="utf-8")
        for phrase in (
            "reviewed 2026-12-07",
            "current_orders\": 6",
            "paid_revenue_cents\": 6500",
            "assert_daily_revenue_reconciles",
            "Python 3.12 or 3.13",
            "not production",
            "dbt v2",
        ):
            self.assertIn(phrase, readme)


class DbtLabWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.workspace = Path(self.temporary.name) / "generated"
        self.module = load_workspace_module()

    def test_prepare_and_clean_are_idempotent(self):
        first = self.module.prepare_workspace(self.workspace)
        second = self.module.prepare_workspace(self.workspace)
        (self.workspace / "orders.duckdb").write_text("synthetic", encoding="utf-8")

        removed = self.module.clean_workspace(self.workspace)
        repeated = self.module.clean_workspace(self.workspace)

        self.assertEqual(first["status"], "ready")
        self.assertEqual(second["status"], "ready")
        self.assertEqual(removed["status"], "removed")
        self.assertEqual(repeated["status"], "already clean")
        self.assertFalse(self.workspace.exists())

    def test_cleanup_refuses_unmarked_directory(self):
        self.workspace.mkdir()
        keep = self.workspace / "keep.txt"
        keep.write_text("keep", encoding="utf-8")

        with self.assertRaisesRegex(self.module.WorkspaceError, "exact lab marker"):
            self.module.clean_workspace(self.workspace)

        self.assertEqual(keep.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
