"""Fail closed on unreviewed redistribution and accidental disclosure of audit data."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import tomllib
import unittest

from tools.license_check import asset_check, inventory, read_json, SHA, TOOLS

ROOT = Path(__file__).resolve().parents[1]


class DistributionPolicy(unittest.TestCase):
    def test_new_and_disguised_assets_require_review(self):
        for name, data in [
            ("manual.docx", b"PK"), ("cache.json", b"\0"),
            ("tests/fixtures/book.txt", b"new content"),
            ("tests/audits/new/report.md", b"copied excerpt"),
            ("tests/audits/new/summary.json", b"{}"),
            ("inputs.py", b'content = "UEsDB' + b"A" * 120 + b'"'),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                asset_check(name, data, {})
        item = {"demo.doc": {"sha256": hashlib.sha256(b"approved").hexdigest()}}
        asset_check("demo.doc", b"approved", item)
        with self.assertRaisesRegex(ValueError, "Asset changed"):
            asset_check("demo.doc", b"other", item)

    def test_license_inventory_matches_pins(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]
        groups = read_json(TOOLS / "external-licenses.json")
        inventory(project, groups)
        groups["MIT"].append("untested-package==1.0.0")
        with self.assertRaisesRegex(ValueError, "untested-package"):
            inventory(project, groups)
        project["dependencies"] = ["new-package"]
        with self.assertRaisesRegex(ValueError, "SDK license"):
            inventory(project, groups)

    def test_ledger_preserves_verdicts_without_source_content(self):
        fields = {"sha256", "response_sha256", "batch", "fmt", "bytes", "http", "status", "reviewed_verdict"}
        allowed = {"Passed source checks", "Partial extraction", "Rejected input", "Structure only",
                   "Source check differs", "Format differs", "Source comparison differs",
                   "Detected format differs", "Reference inconclusive"}
        seen = set()
        for path in sorted((ROOT / "tests/audits").glob("*/files.jsonl")):
            summary = read_json(path.parent / "summary.json")
            raw = path.read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), summary["ledger_sha256"])
            self.assertRegex(summary["historical_ledger_sha256"], r"^[0-9a-f]{64}$")
            counts, formats, batches, http = Counter(), Counter(), Counter(), Counter()
            size = 0
            for line in raw.splitlines():
                row = json.loads(line)
                self.assertEqual(set(row), fields)
                self.assertIsNotNone(SHA.fullmatch(row["sha256"]))
                self.assertNotIn(row["sha256"], seen)
                seen.add(row["sha256"])
                if row["response_sha256"] is not None:
                    self.assertIsNotNone(SHA.fullmatch(row["response_sha256"]))
                self.assertIn(row["reviewed_verdict"], allowed)
                self.assertIn(row["status"], ("complete", "partial", "failed"))
                self.assertIn(row["http"], (200, 422))
                self.assertRegex(row["fmt"], r"^[a-z]{2,6}$")
                size += row["bytes"]
                counts[row["reviewed_verdict"]] += 1
                formats[row["fmt"]] += 1
                batches[row["batch"]] += 1
                http[str(row["http"])] += 1
            self.assertEqual(batches, dict.fromkeys(range(1, 101), 100))
            self.assertEqual(counts, summary["outcomes"])
            self.assertEqual(formats, summary["formats"])
            self.assertEqual(size, summary["input_bytes"])
            self.assertEqual(http, summary["http"])
        self.assertEqual(len(seen), 80_000)
