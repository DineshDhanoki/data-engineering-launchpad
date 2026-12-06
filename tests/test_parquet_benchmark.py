import csv
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from launchpad.parquet_benchmark import (
    BenchmarkError,
    benchmark,
    generate,
    setup,
    teardown,
)

HAS_DUCKDB = importlib.util.find_spec("duckdb") is not None


class ParquetGeneratorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def paths(self, name):
        return self.directory / f"{name}.csv", self.directory / f"{name}.json"

    def test_same_parameters_are_byte_identical_and_match_aggregates(self):
        first_csv, first_manifest = self.paths("first")
        second_csv, second_manifest = self.paths("second")

        first = generate(
            seed=2026,
            row_count=240,
            month_count=6,
            output_path=first_csv,
            manifest_path=first_manifest,
        )
        second = generate(
            seed=2026,
            row_count=240,
            month_count=6,
            output_path=second_csv,
            manifest_path=second_manifest,
        )

        self.assertEqual(first_csv.read_bytes(), second_csv.read_bytes())
        self.assertEqual(first_manifest.read_bytes(), second_manifest.read_bytes())
        self.assertEqual(first, second)
        self.assertEqual(first["expected"]["rows"], 240)
        self.assertEqual(sum(first["expected"]["month_counts"].values()), 240)
        self.assertEqual(sum(first["expected"]["region_counts"].values()), 240)
        self.assertEqual(sum(first["expected"]["status_counts"].values()), 240)
        self.assertEqual(
            hashlib.sha256(first_csv.read_bytes()).hexdigest(), first["csv_sha256"]
        )
        with first_csv.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 240)
        self.assertEqual(
            sum(int(row["amount_cents"]) for row in rows),
            first["expected"]["amount_cents_sum"],
        )
        self.assertEqual(
            sorted({row["order_month"] for row in rows}),
            sorted(first["expected"]["month_counts"]),
        )

    def test_different_seed_changes_data_without_breaking_contract(self):
        first_csv, first_manifest = self.paths("first")
        second_csv, second_manifest = self.paths("second")
        first = generate(
            seed=1,
            row_count=120,
            month_count=4,
            output_path=first_csv,
            manifest_path=first_manifest,
        )
        second = generate(
            seed=2,
            row_count=120,
            month_count=4,
            output_path=second_csv,
            manifest_path=second_manifest,
        )

        self.assertNotEqual(first["csv_sha256"], second["csv_sha256"])
        self.assertEqual(first["expected"]["rows"], second["expected"]["rows"])
        self.assertEqual(len(first["expected"]["month_counts"]), 4)
        self.assertEqual(len(second["expected"]["month_counts"]), 4)

    def test_invalid_parameters_create_no_outputs(self):
        output, manifest = self.paths("invalid")
        with self.assertRaisesRegex(BenchmarkError, "row_count must be between"):
            generate(
                seed=1,
                row_count=0,
                month_count=1,
                output_path=output,
                manifest_path=manifest,
            )
        self.assertFalse(output.exists())
        self.assertFalse(manifest.exists())

        with self.assertRaisesRegex(BenchmarkError, "month_count must not exceed"):
            generate(
                seed=1,
                row_count=2,
                month_count=3,
                output_path=output,
                manifest_path=manifest,
            )
        self.assertFalse(output.exists())
        self.assertFalse(manifest.exists())

    def test_teardown_refuses_unmarked_directory(self):
        workspace = self.directory / "not-a-workspace"
        workspace.mkdir()
        (workspace / "keep.txt").write_text("keep", encoding="utf-8")

        with self.assertRaisesRegex(BenchmarkError, "workspace marker"):
            teardown(workspace)

        self.assertTrue((workspace / "keep.txt").is_file())

    @unittest.skipUnless(HAS_DUCKDB, "optional DuckDB dependency is not installed")
    def test_duckdb_smoke_proves_partition_coverage_plans_and_reconciliation(self):
        output, manifest = self.paths("orders")
        workspace = self.directory / "workspace"
        report_path = self.directory / "report.json"
        expected = generate(
            seed=2026,
            row_count=240,
            month_count=4,
            output_path=output,
            manifest_path=manifest,
        )

        setup_result = setup(
            input_path=output, manifest_path=manifest, workspace=workspace
        )
        report = benchmark(
            workspace=workspace,
            output_path=report_path,
            runs=2,
            warmups=0,
            target_month="2026-02",
        )

        self.assertEqual(setup_result["rows"], 240)
        self.assertEqual(setup_result["partitioned_files"], 4)
        self.assertEqual(report["source"]["rows"], 240)
        self.assertEqual(report["datasets"]["unpartitioned"]["files"], 1)
        self.assertEqual(report["datasets"]["partitioned"]["files"], 4)
        selective = report["queries"]["selective_month"]
        self.assertEqual(
            selective["result"]["rows"], expected["expected"]["month_counts"]["2026-02"]
        )
        self.assertTrue(selective["plans"]["partitioned"]["file_filter_present"])
        self.assertEqual(selective["plans"]["partitioned"]["scanning_files"], "1/4")
        self.assertFalse(
            report["queries"]["non_partition_region"]["plans"]["partitioned"]
            ["file_filter_present"]
        )
        self.assertEqual(len(selective["timings"]["partitioned"]["runs_ms"]), 2)
        self.assertEqual(json.loads(report_path.read_text(encoding="utf-8")), report)

        teardown_result = teardown(workspace)
        self.assertEqual(teardown_result["status"], "removed")
        self.assertFalse(workspace.exists())


if __name__ == "__main__":
    unittest.main()
