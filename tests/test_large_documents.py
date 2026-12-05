import io
import unittest
from tempfile import TemporaryFile
from unittest.mock import patch

from openpyxl import Workbook
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from PIL import Image, ImageDraw
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException

from converter import convert, saved_elements, write_document


class WholeDocumentTests(unittest.TestCase):
    def test_bad_pdf_page_keeps_its_position_and_later_pages(self):
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        for label in ("first", "damaged", "last"):
            c.drawString(40, 600, label)
            c.showPage()
        c.save()
        find_tables = Page.find_tables

        def find_on_page(page):
            if page.page_number == 2:
                raise PdfminerException("malformed page stream")
            return find_tables(page)

        with patch.object(Page, "find_tables", find_on_page):
            doc = convert("pages.pdf", buf.getvalue(), preview=False)
        self.assertEqual(doc["status"], "partial")
        self.assertEqual([e["text"] for e in doc["elements"]], ["first", "", "last"])
        self.assertEqual(doc["elements"][1]["page_status"], "unreadable")

    def test_repeated_mixed_page_images_keep_each_occurrence(self):
        image = Image.new("RGB", (160, 40), "white")
        ImageDraw.Draw(image).text((4, 4), "repeated figure", fill="black")
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        for page in range(3):
            c.drawString(20, 500, f"Page {page + 1}")
            c.drawImage(ImageReader(image), 30, 300, width=160, height=40)
            c.showPage()
        c.save()
        block = {"type": "paragraph", "text": "repeated figure", "bbox": (0, 0, 150, 34)}
        with patch("parsers.visual.image_page", return_value=[block]) as recognize:
            doc = convert("figures.pdf", buf.getvalue(), preview=False)
        recognize.assert_called_once()
        self.assertEqual([e["page"] for e in doc["elements"] if e["text"] == "repeated figure"], [1, 2, 3])

    def test_pdf_pages_across_old_cutoff_and_large_upload(self):
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        for page in range(1, 104):
            if page != 101:
                c.drawString(40, 600, f"Page {page}")
            c.showPage()
        c.save()
        # Trailing PDF whitespace exceeds the previous upload cap without moving xref offsets.
        # Put it before the final startxref so readers can still find the trailer.
        head, trailer = buf.getvalue().rsplit(b"startxref", 1)
        payload = head + b" " * (21 * 1024**2) + b"\nstartxref" + trailer
        doc = convert("no-extension", payload, preview=False)
        self.assertEqual(doc["status"], "complete")
        self.assertEqual([e["page"] for e in doc["elements"]], list(range(1,104)))
        self.assertEqual(doc["elements"][100]["page_status"], "blank")
        self.assertEqual(doc["elements"][-1]["text"], "Page 103")

    def test_whole_workbook_with_sheet_transition_after_old_cutoff(self):
        book = Workbook(write_only=True)
        first = book.create_sheet("Records")
        for row in range(1, 50002):
            first.append([row])
        last = book.create_sheet("Totals")
        last.append(["=Records!A50001"])
        buf = io.BytesIO()
        book.save(buf)
        with TemporaryFile() as output:
            meta, count = write_document("records.xlsx", buf.getvalue(), output)
            self.assertEqual((meta["status"], count), ("complete", 50002))
            for i, el in enumerate(saved_elements(output), 1):
                self.assertEqual(el["id"], f"e{i}")
                if i <= 50001:
                    self.assertEqual((el["sheet"], el["row"], el["cells"][0]["value"]), ("Records", str(i), str(i)))
                else:
                    self.assertEqual((el["sheet"], el["cells"][0]["formula"]), ("Totals", "Records!A50001"))

    def test_csv_crosses_both_row_and_cell_thresholds(self):
        data = b"a,b,c,d,e\n" * 100000 + b"last,record,with,five,cells\n"
        doc = convert("data.csv", data, preview=False)
        self.assertEqual(doc["status"], "complete")
        rows = doc["elements"][0]["rows"]
        self.assertEqual(len(rows), 100001)
        self.assertEqual(rows[-1], ["last", "record", "with", "five", "cells"])
