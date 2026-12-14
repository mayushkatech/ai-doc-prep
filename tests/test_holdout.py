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

    def test_mixed_case_suffixes_share_one_format_group(self):
        second = self.source.with_name("another.TXT")
        second.write_bytes(b"another synthetic source")
        labels = {self.source.name: self.label, second.name: dict(self.label, sha256=digest(second.read_bytes()))}
        data = json.dumps(labels).encode()
        (self.root / "manifest.json").write_bytes(data)
        with patch.dict(os.environ, {"AIDOCPREP_HOLDOUT_SHA256": digest(data)}):
            code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(set(report["by_format_language"]), {"txt/en"})
        self.assertEqual(report["by_format_language"]["txt/en"]["pass"], 2)

    def test_fact_boundaries_and_occurrences(self):
        for text in ("112.30", "12.300", "-12.30", "12.30.02", "T12.30", "−12.30", "12.30−", "1,12.30"):
            self.assertEqual(match_facts([{"text": "12.30"}], [{"text": text}]), [False])
        for text in ("AB4-8", "AB4.8", "AB4/Y", "Z/AB4", "Z-AB4"):
            self.assertEqual(match_facts([{"text": "AB4"}], [{"text": text}]), [False])
        self.assertEqual(match_facts([{"text": "AB4"}], [{"text": "Ref AB4."}]), [True])
        self.assertEqual(match_facts([{"text": "ID"}] * 3, [{"text": "ID ID"}]), [True, True, False])
        self.assertEqual(match_facts([{"text": "B"}, {"text": "A"}], [{"text": "A B"}]), [True, False])

    def test_facts_require_whole_tokens_including_signs_and_combining_marks(self):
        for fact, values in {
            "AB4": ("AB4//8", "Z//AB4", "AB4::8", "Z::AB4", "AB4/-8", "Z-/AB4",
                    "AB4./:8", "AB4–7", "AB4/", "AB4\u200b8", '"AB4"extra'),
            "-12.30": ("--12.30", "99-12.30", "−-12.30"),
            "12.30": ("12.30..9", "12.30%", "−12.30", "12.30\u0301"),
            "word": ("word\u0301s", "word\u0301"),
            "_A": ("x_A",), "ID.": ("ID.123",), "two words": ("two  words",),
        }.items():
            for value in values:
                with self.subTest(fact=fact, value=value):
                    self.assertEqual(match_facts([{"text": fact}], [{"text": value}]), [False])
        facts = [{"text": "ID"}] * 2
        for text, hits in (("ID//ID", [False, False]), ("ID//8 ID.", [True, False]),
                           ("ID, ID!", [True, True]), ('"ID" [ID]', [True, True])):
            self.assertEqual(match_facts(facts, [{"text": text}]), hits)
        self.assertEqual(match_facts([{"text": "AB4"}, {"text": "-12.30"}, {"text": "AB4//8"}],
                                     [{"text": "(AB4) (-12.30) AB4//8"}]), [True] * 3)

    def test_exact_tokens_elsewhere_cannot_rescue_incomplete_attachment_facts(self):
        owner = ["invoice.txt"]
        self.label["facts"] = [{"text": text, "source_path": owner} for text in ("Issuer", "AB4", "-3.25")]
        correct = "Issuer AB4 -3.25"
        for status in ("complete", "partial"):
            warnings = ["secret"] if status == "partial" else []
            self.label.update(status=status, warnings=warnings)
            self.seal()
            first = {"text": correct, "source_path": owner}
            copy = {"text": "unrelated", "source_path": ["copy.txt"]}
            self.convert.return_value.update(status=status, warnings=warnings, elements=[first, copy])
            self.assertEqual(self.report()[0], 0)
            # Even if the document-level counts match, the invoice must own each fact.
            for text, elsewhere in (("Issuer AB4//8 -3.25", "AB4"), ("Issuer Z::AB4 -3.25", "AB4"),
                                    ("Issuer AB4 --3.25", "-3.25"), ("Issuer\u0301 AB4 -3.25", "Issuer")):
                with self.subTest(status=status, text=text):
                    first["text"] = text
                    copy["text"] = elsewhere
                    code, report = self.report()
                    self.assertEqual(code, 1)
                    self.assertEqual(report["cases"]["case-001"]["mismatches"], ["facts"])
                    for field in ("ids", "amounts"):
                        self.assertEqual(report["critical"]["matched"][field], [1, 1])

    def test_duplicate_amount_and_id_fail_even_when_the_expected_source_matches(self):
        self.convert.return_value["elements"].append({"text": "Ref AB4 -3.25", "page": 3})
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(report["cases"]["case-001"]["mismatches"], ["amounts", "ids"])
        for field in ("ids", "amounts"):
            self.assertEqual(report["critical"]["matched"][field], [0, 1])

    def test_accounting_sign_cannot_be_hidden_by_another_attachment(self):
        self.label.update(facts=[{"text": "12.30", "source_path": ["invoice.txt"]}], amounts=["12.30"])
        self.label.pop("ids")
        self.seal()
        self.convert.return_value["elements"] = [
            {"text": "(12.30)", "source_path": ["invoice.txt"]},
            {"text": "12.30", "source_path": ["other.txt"]},
        ]
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(report["cases"]["case-001"]["mismatches"], ["facts"])
        self.label.update(facts=[{"text": "(12.30)", "source_path": ["invoice.txt"]}], amounts=["(12.30)"])
        self.seal()
        self.assertEqual(self.report()[0], 0)

    def test_list_ordinal_binds_text_even_when_words_and_block_counts_match(self):
        self.label.pop("facts")
        self.label.pop("amounts")
        self.label["ids"] = ["AB4"] * 3
        self.label["elements"] = [{"text": "AB4", "list_ordinal": 1}, {"text": "AB4 AB4", "list_ordinal": 2}]
        self.seal()
        self.convert.return_value["elements"] = [dict(el) for el in self.label["elements"]]
        self.assertEqual(self.report()[0], 0)
        first, second = self.convert.return_value["elements"]
        first["text"], second["text"] = second["text"], first["text"]
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(report["critical"]["matched"]["owners"], [0, 2])

    def test_paragraph_boundaries_and_empty_rows_cannot_be_moved(self):
        self.label.pop("facts")
        self.label.pop("amounts")
        self.label.pop("ids")
        self.label["elements"] = [{"text": "A"}, {"text": "A A"}]
        self.seal()
        self.convert.return_value["elements"] = [{"text": "A A"}, {"text": "A"}]
        self.assertEqual(self.report()[0], 1)
        self.label["elements"] = [{"rows": [["A"], []]}]
        self.seal()
        self.convert.return_value["elements"] = [{"type": "table", "text": "A", "rows": [["A"]]}]
        self.assertEqual(self.report()[0], 1)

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
        self.label.update(status="partial", warnings=["secret skipped line 2"])
        self.seal()
        self.assertEqual(self.report()[0], 1)
        self.convert.return_value.update(status="partial", warnings=[])
        self.assertEqual(self.report()[0], 1)
        for warnings in (["secret skipped line 3"], ["secret formatting line 2"],
                         ["secret skipped line 2"] * 2, ["secret skipped line 2", "secret error"]):
            self.convert.return_value["warnings"] = warnings
            code, report = self.report()
            self.assertEqual(code, 1)
            self.assertEqual(report["cases"]["case-001"]["mismatches"], ["warnings"])
        self.convert.return_value["warnings"] = ["secret skipped line 2"]
        self.assertEqual(self.report()[0], 0)

    def test_malformed_labels_fail_privately_before_any_reader_runs(self):
        original = self.label
        for change in (
            {"ammounts": ["secret"]}, {"ids": "secret"}, {"amounts": [1.25]}, {"ids": ["A B"]},
            {"ocr": 1}, {"producer": []}, {"language": None}, {"sha256": []}, {"status": "secret"},
            {"status": "partial"}, {"status": "partial", "warnings": []}, {"warnings": "secret"},
            {"facts": ["secret"]}, {"facts": [{"text": "secret", "souce_path": ["secret"]}]},
            {"facts": [{"text": "secret", "page": True}]}, {"facts": [{"text": "secret", "source_path": "a"}]},
            {"elements": [{"text": "secret", "bbox": []}]}, {"elements": [{"rows": [["a"]], "addresses": []}]},
            {"elements": [{"rows": ["secret"]}]}, {"elements": [{"text": "secret", "rows": [["a"]]}]},
            {"elements": [{"text": "a"}], "review": [{"word": -1, "page": 1, "bbox": [1, 2, 3, 4]}]},
        ):
            with self.subTest(change=change):
                self.label = dict(original, **change)
                self.seal()
                with redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit):
                    main(["--set", "holdout"])
                for private in (self.source.name, "AB4", "secret"):
                    self.assertNotIn(private, stderr.getvalue())
        self.convert.assert_not_called()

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

    def test_matching_error_code_still_requires_the_right_format(self):
        self.label = {k: self.label[k] for k in ("sha256", "language", "critical", "producer")}
        self.label.update(error="damaged", format="json")
        self.seal()
        for detected in ("xml", None):
            with self.subTest(detected=detected):
                self.convert.side_effect = ParseError("damaged", "secret", detected)
                code, report = self.report()
                self.assertEqual(code, 1)
                self.assertEqual(report["cases"]["case-001"]["mismatches"], ["format"])
        self.convert.side_effect = ParseError("damaged", "secret", "json")
        self.assertEqual(self.report()[0], 0)
        del self.label["format"]  # Suffix is .txt.
        self.seal()
        self.assertEqual(self.report()[0], 1)
        self.convert.side_effect = ParseError("damaged", "secret", "txt")
        self.assertEqual(self.report()[0], 0)
        self.convert.side_effect = ParseError("damaged", "secret")
        self.assertEqual(self.report()[0], 0)

    def test_review_targets_cannot_share_marks_across_attachments(self):
        self.label.pop("facts")
        self.label.pop("ids")
        self.label["amounts"] *= 2
        entries = [{"text": "-3.25", "page": 1, "source_path": [filename]}
                   for filename in ("first.pdf", "second.pdf")]
        box = [100, 100, 132, 109]
        targets = [{"word": i, "bbox": box, "page": 1} for i in range(2)]
        self.label.update(elements=entries, review=targets)
        self.seal()
        mark = {"text": "-3.25", "bbox": box}
        actual = [dict(entries[0]), dict(entries[1], ocr_review=[mark])]
        self.convert.return_value["elements"] = actual
        code, report = self.report()
        self.assertEqual((code, report["critical"]["matched"]["review"]), (1, [1, 2]))
        self.label["review"] = targets[:1]
        self.seal()
        self.assertEqual(self.report()[0], 1)
        actual[0]["ocr_review"] = [mark]
        self.assertEqual(self.report()[0], 0)
        actual[0]["source_path"] = ["other.pdf"]
        self.assertEqual(self.report()[1]["critical"]["matched"]["review"], [0, 1])
