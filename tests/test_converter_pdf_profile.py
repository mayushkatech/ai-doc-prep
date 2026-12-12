import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from reportlab.lib.utils import ImageReader
from test_formats import pdf_bytes, scan

from converter import create_converter


class PDFProfileTests(unittest.TestCase):
    def test_native_pdf_in_fresh_interpreter(self):
        interpreter = os.environ.get("AIDOCPREP_PDF_TEST_PYTHON", sys.executable)
        script = """
import json, os, sys
from importlib.util import find_spec
from converter import create_converter
reader = create_converter(['pdf'], ocr='off')
doc = reader.convert('fixture', sys.stdin.buffer.read())
assert 'parsers.pdf_ocr' not in sys.modules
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
