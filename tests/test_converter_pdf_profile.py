import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from reportlab.lib.utils import ImageReader
from test_formats import pdf_bytes, scan

from converter import create_converter


def cropped_grid(c, crop):
    c.setCropBox(crop)
    for x in (30, 110, 190, 270, 350):
        c.line(x, 100, x, 220)
    for y in (100, 140, 180, 220):
        c.line(30, y, 350, y)


class PDFProfileTests(unittest.TestCase):
    def test_native_pdf_in_fresh_interpreter(self):
        interpreter = os.environ.get("AIDOCPREP_PDF_TEST_PYTHON", sys.executable)
        script = """
import json, os, sys
from importlib.util import find_spec
from converter import create_converter
reader = create_converter(['pdf'], ocr='off')
doc = reader.convert('fixture', sys.stdin.buffer.read())
assert 'aidocprep.parsers.pdf_ocr' not in sys.modules
assert not {'zxingcpp','rapidocr','onnxruntime','openpyxl','pptx'} & sys.modules.keys()
if os.environ.get('AIDOCPREP_PDF_TEST_PYTHON'):
    assert all(find_spec(m) is None for m in ('zxingcpp','rapidocr','onnxruntime','openpyxl','pptx'))
print(json.dumps(doc))
"""
        native = pdf_bytes(lambda c: c.drawString(20, 350, "native"))
        result = subprocess.run([interpreter, "-c", script], check=False, input=native, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        doc = json.loads(result.stdout)
        self.assertEqual((doc["status"], doc["elements"][0]["text"]), ("complete", "native"))

    def test_off_ignores_image_beyond_crop(self):
        for left, expected in ((19, "complete"), (20, "complete"), (21, "partial")):
            def draw(c, left=left):
                c.setCropBox((50, 80, 350, 380))
                c.drawString(70, 350, "Native")
                c.drawImage(ImageReader(scan()), left, 150, width=30, height=30)

            with self.subTest(left=left):
                doc = create_converter("pdf", ocr="off").convert("crop.pdf", pdf_bytes(draw))
                self.assertEqual(doc["status"], expected, doc["warnings"])
                self.assertEqual([e["text"] for e in doc["elements"]], ["Native"])

    def test_cropped_table_keeps_visible_cells_and_page_coordinates(self):
        def ruled_table(c, crop):
            cropped_grid(c, crop)
            for row, baseline in enumerate((112, 152, 192), start=1):
                for column, x in zip("ABCD", (75, 155, 235, 315)):
                    c.drawString(x, baseline, f"{column}{row}")
            c.drawString(195, 152, "Old")

        cases = [
            ((110, 140, 350, 220), [["B3", "C3", "D3"], ["B2", "Old C2", "D2"]], (110, 280, 350, 360)),
            ((220, 145, 350, 175), [["C2", "D2"]], (220, 325, 350, 355)),
        ]
        for crop, rows, bbox in cases:
            with self.subTest(crop=crop):
                data = pdf_bytes(lambda c: ruled_table(c, crop))
                doc = create_converter("pdf", ocr="off").convert("table.pdf", data)
                self.assertEqual(doc["status"], "complete", doc["warnings"])
                table, = doc["elements"]
                self.assertEqual((table["type"], table["rows"]), ("table", rows))
                self.assertEqual((table["page"], tuple(table["bbox"])), (1, bbox))

    def test_cropped_table_claims_only_glyphs_inside_visible_cells(self):
        for x, cell, remainder in [(274, "Amount: 197.5", "2"), (290, "Amount: 19", "7.52"),
                                   (300, "Amount:", "197.52"), (310, "Amount", ": 197.52")]:
            def draw(c):
                cropped_grid(c, (220, 145, 395, 175))
                c.drawString(x, 152, "Amount: 197.52")

            with self.subTest(x=x):
                doc = create_converter("pdf", ocr="off").convert("amount.pdf", pdf_bytes(draw))
                self.assertEqual(doc["status"], "complete", doc["warnings"])
                table, tail = doc["elements"]
                self.assertEqual(table["rows"], [["", cell]])
                self.assertEqual((tail["type"], tail["text"]), ("paragraph", remainder))
                self.assertGreaterEqual(tail["bbox"][0], 346)
                self.assertIn(remainder, doc["document_html"])

    def test_cropped_cell_right_edge_excludes_glyph_centered_on_it(self):
        def draw(c):
            cropped_grid(c, (220, 145, 395, 175))
            c.setFont("Courier", 10)
            c.drawString(341, 152, "AB")  # Midpoints are 344 and 350, right edge is 350.

        doc = create_converter("pdf", ocr="off").convert("edge.pdf", pdf_bytes(draw))
        table, tail = doc["elements"]
        self.assertEqual((table["rows"], tail["text"]), ([["", "A"]], "B"))

    def test_crop_inside_an_empty_cell_keeps_blank_page_marker(self):
        def draw(c):
            cropped_grid(c, (285, 145, 344, 175))
            c.drawString(36, 152, "Hidden")

        doc = create_converter("pdf", ocr="off").convert("blank-cell.pdf", pdf_bytes(draw))
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        page, = doc["elements"]
        self.assertEqual((page["type"], page["page"], page["page_status"]), ("page", 1, "blank"))
        self.assertNotIn("Hidden", doc["document_html"])

    def test_off_preserves_native_scan_and_blank_page_positions(self):
        def draw(c):
            for mixed in (True, False):
                if mixed:
                    c.drawString(20, 450, "Native heading")
                c.drawImage(ImageReader(scan()), 25, 170, width=330, height=65)
                c.showPage()
            c.showPage()
        with patch("pdfplumber.page.Page.to_image", side_effect=AssertionError("OCR off rendered a page")):
            doc = create_converter("pdf", ocr="off").convert("mixed", pdf_bytes(draw))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual([(e["page"], e.get("page_status", e["text"])) for e in doc["elements"]],
                         [(1, "Native heading"), (2, "no_readable_text"), (3, "blank")])
        self.assertTrue(any("disabled" in w for w in doc["warnings"]))
