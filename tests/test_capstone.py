import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

from launchpad.capstone import CapstoneError, load_assumptions, verify

ROOT = Path(__file__).resolve().parents[1]
CAPSTONE = ROOT / "docs" / "capstone"
ASSUMPTIONS = CAPSTONE / "assumptions.json"


class CapstoneAssumptionTests(unittest.TestCase):
    def test_reference_assumptions_are_internally_consistent(self):
        result = verify(ASSUMPTIONS)

        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["violations"], [])
        derived = result["derived"]
        self.assertEqual(derived["totals"], {
            "current_records_per_day": 54_000_000,
            "horizon_records_per_day": 165_276_125,
            "current_raw_gb_per_day": 69.4,
            "horizon_raw_gb_per_day": 210.088,
            "horizon_peak_records_per_second": 7128.649,
            "daily_scan_tb": 17.6,
        })
        self.assertEqual(derived["storage"]["total_storage_tb"], 26.454)
        self.assertEqual(derived["cost"]["monthly_total"], 185700.33)
        self.assertTrue(derived["cost"]["within_budget"])
        self.assertEqual(derived["cost"]["sensitivity_monthly_totals"], {
            "volume_plus_50_percent": 220228.09,
            "scan_volume_double": 188868.33,
            "compute_rate_plus_25_percent": 214536.33,
        })

    def test_changed_assumption_requires_expected_totals_to_be_reviewed(self):
        document = copy.deepcopy(load_assumptions(ASSUMPTIONS))
        document["sources"][0]["annual_growth_rate"] = 0.6
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "changed.json"
            path.write_text(json.dumps(document), encoding="utf-8")

            result = verify(path)

        self.assertEqual(result["status"], "fail")
        self.assertTrue(
            any("horizon_records_per_day" in violation for violation in result["violations"])
        )

    def test_invalid_negative_volume_is_actionable(self):
        document = copy.deepcopy(load_assumptions(ASSUMPTIONS))
        document["sources"][0]["records_per_day"] = -1
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(CapstoneError, "records_per_day must be positive"):
                verify(path)

    def test_fractional_planning_horizon_is_rejected(self):
        document = copy.deepcopy(load_assumptions(ASSUMPTIONS))
        document["planning_horizon_years"] = 3.5
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(CapstoneError, "must be a positive integer"):
                verify(path)

    def test_expected_totals_cannot_silently_omit_a_metric(self):
        document = copy.deepcopy(load_assumptions(ASSUMPTIONS))
        del document["expected_derived"]["daily_scan_tb"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "incomplete.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            result = verify(path)

        self.assertEqual(result["status"], "fail")
        self.assertIn("expected_derived is missing: daily_scan_tb", result["violations"])


class CapstoneArtifactTests(unittest.TestCase):
    required_files = (
        "README.md",
        "architecture.md",
        "governance-operations.md",
        "capacity-cost.md",
        "migration.md",
        "failure-modes.md",
        "runbooks.md",
        "incident-retrospective.md",
        "delivery-plan.md",
        "rubric.md",
        "references.md",
        "adrs/001-regional-event-backbone.md",
        "adrs/002-storage-and-serving.md",
        "adrs/003-regional-data-boundaries.md",
    )

    def test_required_deliverables_and_adr_sections_exist(self):
        for relative in self.required_files:
            with self.subTest(file=relative):
                self.assertTrue((CAPSTONE / relative).is_file())

        required_headings = (
            "## Context",
            "## Options considered",
            "## Decision",
            "## Consequences",
            "## Reversal trigger",
        )
        for path in sorted((CAPSTONE / "adrs").glob("[0-9][0-9][0-9]-*.md")):
            content = path.read_text(encoding="utf-8")
            with self.subTest(adr=path.name):
                for heading in required_headings:
                    self.assertIn(heading, content)

    def test_diagrams_have_text_alternatives(self):
        content = (CAPSTONE / "architecture.md").read_text(encoding="utf-8")
        self.assertEqual(content.count("```mermaid"), 2)
        self.assertEqual(content.count("### Text alternative"), 2)
        self.assertIn("flowchart LR", content)
        self.assertIn("flowchart TB", content)

    def test_all_relative_markdown_links_resolve_including_anchors(self):
        link_pattern = re.compile(r"\[[^]]+\]\(([^)]+)\)")
        for source in sorted(CAPSTONE.rglob("*.md")):
            for link in link_pattern.findall(source.read_text(encoding="utf-8")):
                if link.startswith(("https://", "http://", "mailto:", "#")):
                    continue
                raw_path, separator, anchor = link.partition("#")
                target = (source.parent / raw_path).resolve()
                with self.subTest(source=source.name, link=link):
                    self.assertTrue(target.is_file(), f"missing linked file: {target}")
                    if separator:
                        headings = [
                            line.lstrip("#").strip()
                            for line in target.read_text(encoding="utf-8").splitlines()
                            if line.startswith("#")
                        ]
                        slugs = {
                            re.sub(r"[^a-z0-9 _-]", "", heading.lower()).replace(" ", "-")
                            for heading in headings
                        }
                        self.assertIn(anchor, slugs, f"missing anchor in {target}")

    def test_references_are_dated_and_rubric_has_evidence_levels(self):
        references = (CAPSTONE / "references.md").read_text(encoding="utf-8")
        rubric = (CAPSTONE / "rubric.md").read_text(encoding="utf-8")
        self.assertIn("Reviewed 2026-12-07", references)
        for domain in ("docs.github.com", "sre.google", "nist.gov", "openlineage.io"):
            self.assertIn(domain, references)
        for level in ("Weak — 0", "Adequate — 2", "Strong — 4"):
            self.assertIn(level, rubric)


if __name__ == "__main__":
    unittest.main()
