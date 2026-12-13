"""A damaged Office metadata part must not suppress unrelated content."""
import io
import unittest
import zipfile

import xlsxwriter
from bs4 import BeautifulSoup
from test_formats import package

from converter import convert


def corrupt_member(parts, member, compression):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
        info = archive.getinfo(member)
    data = bytearray(stream.getvalue())
    # These synthetic members have ASCII names and no extra header fields.
    start = info.header_offset + 30 + len(info.filename)
    if compression == zipfile.ZIP_STORED:
        data[start] ^= 1  # Leave the original CRC in the directory.
    else:
        data[start] |= 0b110  # Reserved DEFLATE block type.
    return bytes(data)


def word_parts(*, direct="", inherited="", abstract="1"):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    return {
        "word/document.xml": f"""<w:document {ns}><w:body>
          <w:p><w:r><w:t>First</w:t></w:r></w:p>
          <w:p><w:pPr><w:pStyle w:val="Step"/>{direct}</w:pPr>
            <w:r><w:rPr><w:b/></w:rPr><w:t>Step</w:t></w:r></w:p>
          <w:p><w:r><w:t>Final</w:t></w:r></w:p></w:body></w:document>""",
        "word/styles.xml": f"""<w:styles {ns}><w:style w:type="paragraph" w:styleId="Step">
          <w:pPr><w:numPr><w:numId w:val="4"/>{inherited}</w:numPr></w:pPr></w:style></w:styles>""",
        "word/numbering.xml": f"""<w:numbering {ns}><w:abstractNum w:abstractNumId="2">
          <w:lvl w:ilvl="{abstract}"><w:pStyle w:val="Step"/><w:numFmt w:val="bullet"/></w:lvl>
          </w:abstractNum><w:num w:numId="4"><w:abstractNumId w:val="2"/></w:num></w:numbering>""",
    }


class WordRecovery(unittest.TestCase):
    def assert_text_preserved(self, doc):
        self.assertEqual([e["text"] for e in doc["elements"]], ["First", "Step", "Final"])
        self.assertIn("bold", doc["elements"][1]["runs"][0]["marks"])
        self.assertIn("Final", BeautifulSoup(doc["document_html"], "html.parser").get_text())

    def test_invalid_list_level_keeps_paragraph_and_following_text(self):
        inherited = word_parts(inherited='<w:ilvl w:val="bad"/>')
        del inherited["word/numbering.xml"]
        for source, parts in [
            ("style", inherited),
            ("abstract", word_parts(abstract="bad")),
            ("direct", word_parts(direct='<w:numPr><w:ilvl w:val="bad"/></w:numPr>')),
            ("missing value", word_parts(direct='<w:numPr><w:numId w:val="1"/><w:ilvl/></w:numPr>')),
        ]:
            with self.subTest(source=source):
                doc = convert("steps.docx", package(parts))
                self.assert_text_preserved(doc)
                self.assertEqual(doc["status"], "partial")
                self.assertTrue(any("list level" in w and "body" in w for w in doc["warnings"]), doc["warnings"])
                self.assertEqual(doc["elements"][1]["type"], "paragraph")

    def test_unreadable_word_metadata_preserves_document(self):
        parts = word_parts()
        valid = convert("steps.docx", package(parts))
        self.assertEqual(valid["status"], "complete")
        step = valid["elements"][1]
        self.assertEqual((step["list_id"], step["list_level"], step["list_kind"]), ("4", 1, "ul"))
        for kind in ("styles", "numbering"):
            for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                with self.subTest(kind=kind, compression=compression):
                    doc = convert("steps.docx", corrupt_member(parts, f"word/{kind}.xml", compression))
                    self.assert_text_preserved(doc)
                    self.assertEqual(doc["status"], "partial")
                    self.assertTrue(any(f"Word {kind}" in w for w in doc["warnings"]), doc["warnings"])


class ChartRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stream = io.BytesIO()
        with xlsxwriter.Workbook(stream) as book:
            sheet = book.add_worksheet("Accounts")
            sheet.write_row("A1", ["Month", "Revenue"])
            sheet.write_row("A2", ["January", 100])
            sheet.write_row("A3", ["February", 200])
            for cell in ("D2", "D20"):
                chart = book.add_chart({"type": "column"})
                chart.add_series({"name": "Revenue", "categories": "=Accounts!$A$2:$A$3",
                                  "values": "=Accounts!$B$2:$B$3"})
                sheet.insert_chart(cell, chart)
            book.add_worksheet("After chart").write("B1", "Final sheet")
        with zipfile.ZipFile(stream) as archive:
            cls.parts = {name: archive.read(name) for name in archive.namelist()}

    def assert_sheet_preserved(self, doc, *, sibling=True):
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["elements"][1]["rows"], [["January", "100"]])
        self.assertEqual(doc["elements"][-1]["text"], "Final sheet")
        self.assertIn("Final sheet", doc["document_html"])
        if sibling:
            second, = [e for e in doc["elements"] if e.get("cell") == "D20"]
            self.assertEqual(second["rows"], [["Category", "Revenue"], ["January", "100"], ["February", "200"]])

    def test_bad_cache_index_keeps_other_points_and_sibling_chart(self):
        path = "xl/charts/chart1.xml"
        original = b'<c:pt idx="0"><c:v>January</c:v>'
        self.assertIn(original, self.parts[path])
        for replacement in (b"", b' idx="bad"'):
            with self.subTest(replacement=replacement):
                parts = self.parts.copy()
                parts[path] = parts[path].replace(original, b"<c:pt" + replacement + b"><c:v>January</c:v>")
                doc = convert("accounts.xlsx", package(parts))
                self.assert_sheet_preserved(doc)
                first, = [e for e in doc["elements"] if e.get("cell") == "D2"]
                self.assertEqual(first["rows"], [["Category", "Revenue"], ["", "100"], ["February", "200"]])
                self.assertTrue(any("Accounts" in w and "point index" in w and path in w
                                    for w in doc["warnings"]), doc["warnings"])

    def test_unreadable_chart_or_drawing_preserves_later_worksheet(self):
        for part in ("xl/charts/chart1.xml", "xl/drawings/drawing1.xml"):
            for compression in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                with self.subTest(part=part, compression=compression):
                    doc = convert("accounts.xlsx", corrupt_member(self.parts, part, compression))
                    self.assert_sheet_preserved(doc, sibling="chart" in part)
                    self.assertTrue(any("Accounts" in w and part in w for w in doc["warnings"]), doc["warnings"])
