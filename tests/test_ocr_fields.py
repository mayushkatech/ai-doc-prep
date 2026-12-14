"""Opt-in OCR identifier checks on provider, table, raster and streamed results."""
import io
import json
import unittest
from unittest.mock import patch

from PIL import Image

from aidocprep import OCRField, create_converter
from aidocprep.parsers.common import Report
from aidocprep.parsers.ocr_fields import review_element
from aidocprep.parsers.ocr_language import _digit_conflict
from aidocprep.parsers.visual import image_page
from test_formats import image_bytes


class OCRFieldTests(unittest.TestCase):
    def test_masks_check_counts_and_ascii_classes(self):
        rule = OCRField(pattern="AA-99/X")
        self.assertIsNone(rule.issue("AB-09/z"))
        for value in ("ab-09/z", "AA-１2/F", "AB-90", "AB_09/X", "AB-09/!"):
            self.assertEqual(rule.issue(value), "format_mismatch")
        for args in ({}, {"pattern": "[0-9]"}, {"column": -1, "pattern": "99"},
                     {"pattern": "X", "column": 1, "label": "ID"},
                     {"allowed_values": "AA12"}, {"checksum": 1}):
            with self.assertRaises(ValueError):
                OCRField(**args)
        for args in ({"ocr_fields": [None]}, {"ocr_fields": [rule], "ocr": "off"}):
            with self.assertRaises(ValueError):
                create_converter(**args)

    def test_field_validation_preserves_raw_text_and_streaming(self):
        blocks = ["ID: 0021", "ID: OP18", "ID: OO21", "ID: AB 12", "ID:", "Other: XX99"]
        field = OCRField(label="ID", pattern="AA99", allowed_values={"OO21", "DP18", "AB12"})

        def recognize(image):
            for n, text in enumerate(blocks):
                yield dict(text=text, bbox=(0, n, 8, n+1), confidence=96.5)

        reader = create_converter("png", ocr=lambda: recognize, ocr_fields=[field], preview=False)
        image = image_bytes("PNG")
        doc = reader.convert("x.png", image)
        self.assertEqual([e["text"] for e in doc["elements"]], blocks)
        marks = [m for e in doc["elements"] for m in e.get("ocr_review", ())]
        self.assertEqual([(m["text"], m["field_issue"]) for m in marks], [
            ("0021", "format_mismatch"), ("OP18", "unknown_identifier"),
            ("AB 12", "split_value"), ("", "missing_value")])
        self.assertTrue(any("ocr_review" in w for w in doc["warnings"]))
        out = io.BytesIO()
        reader.write_document("x.png", image, out)
        self.assertEqual(json.loads(out.getvalue()), json.loads(json.dumps(doc)))
        original = create_converter("png", ocr=lambda: recognize).convert("x.png", image)
        self.assertFalse(any("ocr_review" in e for e in original["elements"]))
        self.assertNotIn("ocr_review", create_converter(ocr_fields=[field]).convert(
            "native.txt", b"ID: 0021")["elements"][0])

    def test_bad_checksum_input_does_not_discard_remaining_blocks(self):
        rule = OCRField(label="ID", checksum=lambda s: int(s) % 2 == 0)

        def recognize(image):
            for s in ("1234", "abcd", "1011", "0002"):
                yield dict(text="ID: " + s, bbox=(0, 0, 8, 4), confidence=95)

        doc = create_converter("png", ocr=lambda: recognize, ocr_fields=[rule]).convert(
            "x.png", image_bytes("PNG"))
        self.assertEqual(doc["status"], "complete")
        self.assertEqual(len(doc["elements"]), 4)
        self.assertEqual([entry["field_issue"] for e in doc["elements"] for entry in e.get("ocr_review", ())],
                         ["checksum_unavailable", "checksum_failed"])

    def test_table_rules_use_cell_geometry_and_do_not_duplicate_low_scores(self):
        element = dict(method="ocr", type="table", bbox=(2, 0, 100, 40), column_edges=[2, 55, 100],
                       rows=[["item", "id"], ["pen", "0021"], ["paper"], ["tape", "AA 00"]],
                       row_bboxes=[(2, n, 100, n+10) for n in range(0, 40, 10)],
                       ocr_review=[dict(text="0021", row=1, column=1, bbox=(57, 12, 89, 17), confidence=37)])
        checked = review_element(element, [OCRField(column=1, pattern="AA99")])
        wrong, missing, split = checked["ocr_review"]
        self.assertEqual((wrong["confidence"], wrong["bbox"]), (37, (57, 12, 89, 17)))
        self.assertNotIn("field_issue", element["ocr_review"][0])
        self.assertEqual(missing["bbox"], [55, 20, 100, 30])
        self.assertEqual(missing["field_issue"], "missing_value")
        self.assertNotIn("confidence", missing)
        self.assertEqual(split["field_issue"], "split_value")

    def test_high_confidence_identifier_reread_is_bounded_and_preserves_evidence(self):
        image = Image.new("L", (600, 120), 255)
        tokens = [("1001", (i*55, 2, i*55+40, 22), 97, ()) for i in range(9)]
        for y in (30, 60, 90):
            tokens.extend([("ID:", (4, y, 36, y+20), 98, ()),
                           ("0021", (41, y, 110, y+20), 96.6, ())])
        report = Report()
        report.recognition.fields = (OCRField(label="ID", pattern="AA99"),)
        with patch("aidocprep.parsers.ocr_language.layout_words", return_value=(tokens, set())), \
                patch("aidocprep.parsers.ocr_language.words", return_value=[("OO21", (), 79, ())]) as read:
            block, = image_page(image, report, reader=lambda *_: "")
        self.assertEqual(read.call_count, 2)
        self.assertEqual(block["text"].count("0021"), 3)
        marks = block["ocr_review"]
        self.assertEqual(len(marks), 3)
        self.assertEqual([m.get("alternative") for m in marks], ["OO21", "OO21", None])
        for mark in marks:
            self.assertEqual((mark["text"], mark["confidence"], mark["field_issue"]),
                             ("0021", 96.6, "format_mismatch"))
        for a, b in (("B10", "810"), ("S001", "5001"), ("IO10", "1010")):
            self.assertTrue(_digit_conflict(a, b))
        self.assertFalse(_digit_conflict("AB10", "AC10"))
