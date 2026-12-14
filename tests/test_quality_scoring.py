"""Fault injection for the development scorecard. No OCR, models or host fonts needed."""

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from quality.score import MANIFEST, MissingFont, digest, evaluate, main, score, summary


LABELS = json.loads(MANIFEST.read_text(encoding="utf-8"))


def document(*elements):
    return {"status": "complete", "elements": list(elements)}


class QualityScoring(unittest.TestCase):
    def test_swapped_cells_and_changed_numeric_tokens(self):
        label = LABELS["orders.csv"]

        def compare(a, b, ref="0012"):
            rows = [["BM Ref", "Net"], [ref, a], ["0013", b]]
            text = "\n".join(" | ".join(row) for row in rows)
            return score(label, document({"type": "table", "rows": rows, "text": text}))

        self.assertEqual(compare("-12.30", "12.03")[1], {})
        counts, errors = compare("12.03", "-12.30")
        self.assertIn("order", errors)
        self.assertEqual(errors["cells"], [[0, 1, 1], [0, 2, 1]])
        self.assertNotIn("dropped_words", errors)
        self.assertEqual(counts["amounts"], [2, 2])
        self.assertEqual(counts["cells"], [4, 6])
        for error in ("12.30", "-123.0", "-12.300"):
            with self.subTest(error=error):
                self.assertEqual(compare(error, "12.03")[1]["amounts"], ["-12.30"])
        self.assertEqual(compare("-12.30", "12.03", "12")[1]["ids"], ["0012"])

    def test_dropped_line_duplicate_paragraph_and_wrong_page(self):
        label = LABELS["scan.pdf"]
        a, b = copy.deepcopy(label["elements"])
        self.assertEqual(score(label, document(a, b))[1], {})
        missing = score(label, document(a))[1]
        self.assertEqual(missing["dropped_words"], ["Total", "89.50"])
        self.assertEqual(missing["amounts"], ["89.50"])
        self.assertIn("text", score(label, document(a, a, b))[1])
        self.assertIn("order", score(label, document(b, a))[1])
        self.assertIn("owners", score(label, document(a, dict(b, page=2)))[1])

    def test_repeated_id_and_review_positions(self):
        label = LABELS["credit.png"]
        el = copy.deepcopy(label["elements"][0])
        words = el["text"].split()
        el["ocr_review"] = [{"text": words[mark["word"]], "bbox": mark["bbox"]}
                            for mark in label["review"]]
        self.assertEqual(score(label, document(el))[1], {})
        el["ocr_review"][2]["bbox"] = el["ocr_review"][0]["bbox"]
        el["text"] = el["text"].replace("INV-00015", "INV-15", 1)
        counts, errors = score(label, document(el))
        self.assertEqual(counts["ids"], [1, 2])
        self.assertEqual(errors["review"], [0, 2])

    def test_large_repeated_text_skips_unbounded_alignment(self):
        repeated = "0 " * 20000
        source = {"text": "first " + repeated + "last"}
        label = {"elements": [source]}
        with patch("quality.score.SequenceMatcher", side_effect=AssertionError):
            self.assertEqual(score(label, document(source))[1], {})
            errors = score(label, document({"text": "first " + repeated}))[1]
            self.assertEqual(errors["dropped_words"], ["last"])
            errors = score(label, document({"text": "A " + repeated + "B"}))[1]
            self.assertTrue(errors["text"])
            self.assertTrue(errors["unresolved_deletions"])

    def test_small_edits_in_large_text_only_align_the_changed_span(self):
        repeated = "0 " * 20000
        source = {"text": repeated + "was deleted " + repeated}
        actual = {"text": repeated + "now " + repeated}
        _, errors = score({"elements": [source]}, document(actual))
        self.assertEqual(errors["dropped_words"], ["deleted"])

    def test_frozen_manifest_and_input_mismatch(self):
        baseline = json.loads(MANIFEST.with_name("baseline.json").read_text(encoding="utf-8"))
        self.assertEqual(baseline["manifest_sha256"], digest(MANIFEST.read_text(encoding="utf-8").encode()))
        self.assertEqual(set(LABELS), set(baseline["cases"]))
        self.assertEqual(len({label["sha256"] for label in LABELS.values()}), len(LABELS))
        correct = evaluate("orders.csv", LABELS["orders.csv"])
        mismatch = evaluate("orders.csv", dict(LABELS["orders.csv"], sha256="wrong"))
        self.assertEqual(correct["outcome"], "pass")
        self.assertEqual(mismatch["outcome"], "unrun")
        totals = summary([correct, mismatch, {"outcome": "skipped"}])
        self.assertEqual(totals["total"], 3)
        self.assertEqual(totals["matched"]["amounts"], [2, 2])
        self.assertEqual(totals["skipped"], 1)


class SourceReplay(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.sources = root / "saved"
        manifest = root / "manifest.json"
        manifest.write_text(json.dumps({"orders.csv": LABELS["orders.csv"]}), encoding="utf-8")
        self.enterContext(patch("quality.score.MANIFEST", manifest))
        self.enterContext(patch("quality.score.runtime", return_value={}))

    def run_score(self, mode):
        with redirect_stdout(io.StringIO()) as output:
            status = main(["--set", "development", mode, str(self.sources)])
        return status, json.loads(output.getvalue())["cases"]["orders.csv"]

    def test_verified_export_and_replay_without_generation(self):
        saved = self.run_score("--save-sources")
        self.assertEqual(saved, (0, evaluate("orders.csv", LABELS["orders.csv"])))
        self.assertEqual(digest((self.sources / "orders.csv").read_bytes()), LABELS["orders.csv"]["sha256"])
        with patch("quality.score.generate", side_effect=AssertionError):
            self.assertEqual(self.run_score("--sources"), saved)

    def test_missing_and_changed_sources_never_reach_converter(self):
        self.sources.mkdir()
        with patch("quality.score.convert", side_effect=AssertionError):
            status, missing = self.run_score("--sources")
            self.assertEqual((status, missing["outcome"]), (1, "unrun"))
            (self.sources / "orders.csv").write_bytes(b"changed")
            status, changed = self.run_score("--sources")
            self.assertEqual((status, changed["outcome"]), (1, "unrun"))
            self.assertEqual(changed["sha256"], digest(b"changed"))

    def test_unverified_sources_are_never_saved(self):
        with patch("quality.score.generate", return_value=b"changed"):
            status, changed = self.run_score("--save-sources")
        self.assertEqual((status, changed["outcome"]), (1, "unrun"))
        self.assertEqual(list(self.sources.iterdir()), [])
        with patch("quality.score.generate", side_effect=MissingFont("font unavailable")):
            self.assertEqual(evaluate("orders.csv", LABELS["orders.csv"])["outcome"], "skipped")
            skipped = evaluate("orders.csv", LABELS["orders.csv"], save_sources=self.sources)
            self.assertEqual(skipped["outcome"], "unrun")
        self.assertEqual(list(self.sources.iterdir()), [])

    def test_exclusive_options_and_no_overwrite(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--set", "development", "--save-sources", str(self.sources), "--sources", str(self.sources)])
        self.assertFalse(self.sources.exists())
        self.sources.mkdir()
        source = self.sources / "orders.csv"
        source.write_bytes(b"existing")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_score("--save-sources")
        self.assertEqual(source.read_bytes(), b"existing")
