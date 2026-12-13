"""Exercise the release scorer with invented labels, never the sealed originals."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from converter import ParseError
from quality.holdout import match_facts
from quality.score import digest, main


class ReleaseHoldout(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / "sources").mkdir()
        self.source = self.root / "sources" / "private-name.txt"
        self.source.write_bytes(b"private-original")
        self.label = {
            "sha256": digest(self.source.read_bytes()), "language": "en", "critical": True,
            "producer": "test", "facts": [{"text": "Ref AB4", "page": 1}, {"text": "-3.25", "page": 2}],
            "ids": ["AB4"], "amounts": ["-3.25"],
        }
        self.seal()
        self.convert = self.enterContext(patch("quality.score.convert"))
        self.convert.return_value = {
            "format": "txt", "status": "complete",
            "elements": [{"text": "Ref AB4", "page": 1}, {"text": "-3.25", "page": 2}],
        }
        self.enterContext(patch("quality.score.runtime", return_value={}))

    def seal(self, name=None):
        data = json.dumps({name or self.source.name: self.label}).encode()
        (self.root / "manifest.json").write_bytes(data)
        self.enterContext(patch.dict(os.environ, {
            "AIDOCPREP_HOLDOUT": str(self.root), "AIDOCPREP_HOLDOUT_SHA256": digest(data),
        }))

    def report(self):
        with redirect_stdout(io.StringIO()) as output:
            result = main(["--set", "holdout"])
        for private in (self.source.name, "private-original", "AB4", "-3.25", "secret"):
            self.assertNotIn(private, output.getvalue())
        return result, json.loads(output.getvalue())

    def test_exact_owners_order_and_redaction(self):
        code, report = self.report()
        self.assertEqual((code, report["critical"]["pass"]), (0, 1))
        self.convert.return_value["elements"][1].update(page=1, text="-3.25 secret")
        code, report = self.report()
        self.assertEqual((code, report["summary"]["partial"]), (1, 1))
        self.assertEqual(report["cases"]["case-001"]["mismatches"], ["facts"])

    def test_fact_boundaries_and_occurrences(self):
        for text in ("112.30", "12.300", "-12.30", "12.30.02", "T12.30", "−12.30", "12.30−", "1,12.30"):
            self.assertEqual(match_facts([{"text": "12.30"}], [{"text": text}]), [False])
        for text in ("AB4-8", "AB4.8", "AB4/Y", "Z/AB4", "Z-AB4"):
            self.assertEqual(match_facts([{"text": "AB4"}], [{"text": text}]), [False])
        self.assertEqual(match_facts([{"text": "AB4"}], [{"text": "Ref AB4."}]), [True])
        self.assertEqual(match_facts([{"text": "ID"}] * 3, [{"text": "ID ID"}]), [True, True, False])
        self.assertEqual(match_facts([{"text": "B"}, {"text": "A"}], [{"text": "A B"}]), [True, False])

    def test_changed_or_missing_input_is_unrun(self):
        self.source.write_bytes(b"edited")
        for _ in range(2):
            code, report = self.report()
            self.assertEqual((code, report["summary"]["unrun"]), (1, 1))
            self.source.unlink(missing_ok=True)
        self.convert.assert_not_called()

    def test_swapped_owners_and_lost_internal_break_are_scored(self):
        self.label.pop("facts")
        self.label["elements"] = [{"text": "Ref AB4", "line": 1}, {"text": "-3.25", "line": 3}]
        self.seal()
        self.convert.return_value["elements"] = [{"text": "Ref AB4", "line": 3},
                                                  {"text": "-3.25", "line": 1}]
        self.assertEqual(self.report()[1]["summary"]["matched"]["owners"], [0, 2])
        self.label["elements"] = [{"text": "Ref AB4\n-3.25"}]
        self.seal()
        self.convert.return_value["elements"] = [{"text": "Ref AB4 -3.25"}]
        self.assertEqual(self.report()[1]["summary"]["matched"]["text"], [0, 1])

    def test_notebook_saved_output_must_match_the_declared_owner(self):
        self.label.pop("facts")
        self.label["elements"] = [{"text": "Ref AB4 -3.25", "notebook_cell": 2, "output_index": 2}]
        self.seal()
        self.convert.return_value["elements"] = [{"text": "Ref AB4 -3.25", "notebook_cell": 2, "output_index": 1}]
        self.assertEqual(self.report()[0], 1)
        self.convert.return_value["elements"][0]["output_index"] = 2
        self.assertEqual(self.report()[0], 0)

    def test_bad_seal_or_escaped_path_cannot_use_development_inputs(self):
        (self.root / "manifest.json").write_bytes(b"{}")
        for extra in ([], ["--sources", str(self.root)], ["--save-sources", str(self.root)]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["--set", "holdout", *extra])
        self.seal("../private-name.txt")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--set", "holdout"])
        self.convert.assert_not_called()

    def test_expected_partial_requires_warning_and_correct_status(self):
        self.label["status"] = "partial"
        self.seal()
        self.assertEqual(self.report()[0], 1)
        self.convert.return_value.update(status="partial", warnings=[])
        self.assertEqual(self.report()[0], 1)
        self.convert.return_value["warnings"] = ["secret"]
        self.assertEqual(self.report()[0], 0)

    def test_expected_error_must_match_and_unexpected_success_fails(self):
        self.label = {k: self.label[k] for k in ("sha256", "language", "critical", "producer")}
        self.label["error"] = "encrypted"
        self.seal()
        self.assertEqual(self.report()[0], 1)
        self.convert.side_effect = ParseError("damaged", "secret")
        self.assertEqual(self.report()[0], 1)
        self.convert.side_effect = ParseError("encrypted", "secret")
        code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(report["cases"]["case-001"]["status"], "failed")
