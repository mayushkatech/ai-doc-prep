"""Check the shipped sample against its recipe and an independent Word reader."""

import unittest
from zipfile import ZipFile

from docx import Document

from payment_sample import SAMPLE, payment_sample


class PaymentSample(unittest.TestCase):
    def test_minimal_package_matches_recipe(self):
        self.assertEqual(SAMPLE.read_bytes(), payment_sample())
        with ZipFile(SAMPLE) as archive:
            self.assertEqual(archive.namelist(), ["[Content_Types].xml", "_rels/.rels", "word/document.xml"])
            self.assertNotIn(b"External", archive.read("_rels/.rels"))

    def test_word_content_and_formatting(self):
        document = Document(SAMPLE)
        paragraph, = document.paragraphs
        self.assertEqual(paragraph.text, "Payment due in 30 days 15 days.")
        self.assertEqual([run.text for run in paragraph.runs if run.italic and run.font.strike], ["30 days"])
        self.assertEqual([run.text for run in paragraph.runs if run.bold and run.underline], ["15 days"])
        table, = document.tables
        row, = table.rows
        self.assertEqual([cell.text for cell in row.cells], ["Withdrawn", "Approved"])
        self.assertTrue(row.cells[0].paragraphs[0].runs[0].font.strike)
