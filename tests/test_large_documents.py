import io
import json
import unittest
from tempfile import TemporaryFile
from unittest.mock import patch

from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from converter import convert, saved_elements, write_document
from aidocprep.parsers.formatting import html_blocks
from quality.large import large_csv, large_pdf, large_workbook, wide_csv


class WholeDocumentTests(unittest.TestCase):
    def test_wide_multiline_fields_and_trailing_record(self):
        doc = convert("wide.csv", wide_csv(), preview=False)
        self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
        value = "A" * 200000 + ',"second"\r\n' + "B" * 200000
        self.assertEqual(doc["elements"][0]["rows"],
                         [["Ref", "Details"]] + [["001", value]] * 8 + [["009", "end"]])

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
        with patch("aidocprep.parsers.visual.image_page", return_value=[block]) as recognize:
            doc = convert("figures.pdf", buf.getvalue(), preview=False)
        recognize.assert_called_once()
        self.assertEqual([e["page"] for e in doc["elements"] if e["text"] == "repeated figure"], [1, 2, 3])

    def test_pdf_pages_across_old_cutoff_and_large_upload(self):
        doc = convert("no-extension", large_pdf(), preview=False)
        self.assertEqual(doc["status"], "complete")
        self.assertEqual([e["page"] for e in doc["elements"]], list(range(1,104)))
        self.assertEqual(doc["elements"][100]["page_status"], "blank")
        self.assertEqual(doc["elements"][-1]["text"], "Page 103")

    def test_whole_workbook_with_sheet_transition_after_old_cutoff(self):
        with TemporaryFile() as output:
            meta, count = write_document("records.xlsx", large_workbook(), output)
            self.assertEqual((meta["status"], count), ("complete", 50002))
            for i, el in enumerate(saved_elements(output), 1):
                self.assertEqual(el["id"], f"e{i}")
                if i <= 50001:
                    self.assertEqual((el["sheet"], el["row"], el["cells"][0]["value"]), ("Records", str(i), str(i)))
                else:
                    self.assertEqual((el["sheet"], el["cells"][0]["formula"]), ("Totals", "Records!A50001"))

    def test_csv_crosses_both_row_and_cell_thresholds(self):
        doc = convert("data.csv", large_csv(), preview=False)
        self.assertEqual(doc["status"], "complete")
        self.assertEqual(len(doc["elements"]), 1)
        rows = doc["elements"][0]["rows"]
        self.assertEqual(len(rows), 100001)
        self.assertEqual(rows[-1], ["last", "record", "with", "five", "cells"])

    def test_multilingual_table_preserves_spool_bytes_and_replay(self):
        field = '漢😀, "quoted"\r\n' * 6000
        data = ('id,description\r\n01,"' + field.replace('"', '""') + '"\r\n').encode()
        sample = []
        output = io.BytesIO()
        meta, count = write_document("data.csv", data, output, preview_elements=sample)
        self.assertEqual((count, sample), (1, []))
        element, = saved_elements(output)
        self.assertEqual(element["rows"], [["id", "description"], ["01", field]])
        self.assertEqual(element["text"], "id | description\n01 | " + field)
        self.assertEqual(list(saved_elements(output)), [element])

        def compact(value):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()

        expected = b'{"elements":[\n' + compact(element) + b"\n]," + compact(meta)[1:]
        self.assertEqual(output.getvalue(), expected)

    def test_html_yields_each_row_before_asking_for_the_next(self):
        visited = []

        def rows():
            for value in ("<&", "next"):
                visited.append(value)
                yield [value]

        blocks = html_blocks([{"type": "list_item", "text": "Intro"},
                              {"type": "table", "rows": rows()}])
        self.assertEqual([next(blocks) for _ in range(4)], ["<ul>", "<li>Intro", "</li></ul>", "<table>"])
        self.assertEqual(visited, [])
        self.assertEqual(next(blocks), "<tr><td>&lt;&amp;</td></tr>")
        self.assertEqual(visited, ["<&"])
        self.assertEqual(list(blocks), ["<tr><td>next</td></tr>", "</table>"])
