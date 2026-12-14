"""Release comparison gates with invented, anonymized case reports."""

import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

from quality.compare_wheels import checked_wheel, compare


class WheelComparison(unittest.TestCase):
    def setUp(self):
        self.old = {"manifest_sha256": "sealed", "runtime": {"python": "3.14"},
                    "sdk": {"sha256": "a"}, "cases": {
                        "case-001": {"critical": True, "outcome": "pass"},
                        "case-002": {"critical": False, "outcome": "pass"}}}
        self.new = copy.deepcopy(self.old)
        self.new["sdk"]["sha256"] = "b"

    def test_noncritical_mismatches_and_skipped_baseline_block_automatic_success(self):
        self.assertEqual(compare(self.old, self.new)[1], 0)
        self.new["cases"]["case-002"].update(outcome="partial", mismatches=["ids"],
                                             matched={"ids": [1, 3]}, dropped_words=0)
        result, code = compare(self.old, self.new)
        self.assertEqual((result["regressions"], result["review_required"], code),
                         (["case-002"], ["case-002"], 1))
        self.old["cases"]["case-002"].update(outcome="partial", mismatches=["ids"],
                                             matched={"ids": [2, 3]}, dropped_words=0)
        self.assertEqual(compare(self.old, self.new)[0]["regressions"], ["case-002"])
        self.new["cases"]["case-002"] = {"critical": False, "outcome": "pass"}
        self.assertEqual(compare(self.old, self.new)[1], 0)
        self.old["cases"]["case-001"]["outcome"] = "skipped"
        self.assertEqual(compare(self.old, self.new)[0]["incomplete"], ["case-001"])

    def test_incomparable_reports_rejected(self):
        for field, changed in (("sdk", {"sha256": "a"}), ("manifest_sha256", "edited"),
                               ("runtime", {}), ("cases", {})):
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare(self.old, self.new | {field: changed})

    def test_wheel_version_and_digest(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wheel = folder / "aidocprep-1.0.2-py3-none-any.whl"
        wheel.write_bytes(b"practice")
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        checks = folder / "SHA256SUMS"
        line = f"{digest}  {wheel.name}\n"
        checks.write_text(line)
        self.assertEqual(checked_wheel(wheel, "1.0.2"), (wheel.resolve(), digest))
        with self.assertRaises(ValueError):
            checked_wheel(wheel, "1.0.1")
        checks.write_text(line * 2)
        with self.assertRaises(ValueError):
            checked_wheel(wheel, "1.0.2")
        checks.write_text(line)
        wheel.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            checked_wheel(wheel, "1.0.2")
