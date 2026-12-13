"""Fault injection for the development scorecard. No OCR, models or host fonts needed."""

import copy
import json
import unittest

from quality.score import MANIFEST, digest, evaluate, score, summary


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
