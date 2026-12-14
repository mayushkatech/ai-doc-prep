import shutil
import unittest
from email.message import EmailMessage
from pathlib import Path

from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.styles import Font
from pptx import Presentation
from pptx.util import Inches
from test_formats import office_bytes, package

from converter import convert
from aidocprep.parsers.common import table
from aidocprep.parsers.formatting import document_html
from setup_tika import JAR


class SourceFormatting(unittest.TestCase):
    def test_sparse_legacy_cell_attributes_follow_the_displayed_grid(self):
        rows = [["Title", "", "Count"], [], ["", "Lot 0088", "Lot 0088"]]
        cells = [
            {"cell": "A1", "value": "Title"}, {"cell": "C1", "value": "Count"},
            {"cell": "B4", "value": " "},
            {"cell": "B8", "value_type": "number", "value": "88", "raw_value": "88",
             "number_format": '"Lot "0000', "cached": "88"},
            {"cell": "C8", "value_type": "string", "value": "Lot 0088"},
        ]
        grid = table(rows, sheet="Ledger", cells=cells)
        html = BeautifulSoup(document_html("ledger.xls", [grid], "complete", []), "html.parser")
        self.assertEqual([[td.get("data-cell") for td in tr.select("td")] for tr in html.select("tr")],
                         [["A1", None, "C1"], [], [None, "B8", "C8"]])
        item = html.select_one('td[data-cell="B8"]')
        self.assertEqual((item.text, item["data-value-type"], item["data-raw-value"], item["data-cached"],
                          item["data-number-format"]), ("Lot 0088", "number", "88", "88", '"Lot "0000'))
        self.assertEqual(html.select_one('td[data-cell="C8"]')["data-value-type"], "string")

    def test_legacy_cell_attributes_require_unambiguous_alignment(self):
        records = [{"cell": "A2", "value": "east"}, {"cell": "D6", "value": "west"}]
        for rows, expected in (([["east", "west"]], ["A2", "D6"]),  # Flat legacy fallback
                               ([["east"], ["west"]], []),        # Column mismatch
                               ([["east"], ["", "", "", "other"]], [])):
            with self.subTest(rows=rows):
                grid = table(rows, sheet="Ledger", cells=records)
                html = BeautifulSoup(document_html("ledger.xlsb", [grid], "complete", []), "html.parser")
                self.assertEqual([td["data-cell"] for td in html.select("td[data-cell]")], expected)
                self.assertEqual([td.text for td in html.select("td")], [value for row in rows for value in row])

    def test_word_table_content_controls_and_nested_tables(self):
        def control(block):
            return f"<w:sdt><w:sdtContent>{block}</w:sdtContent></w:sdt>"
        def paragraph(text):
            return f"<w:p><w:r><w:rPr><w:strike/></w:rPr><w:t>{text}</w:t></w:r></w:p>"
        def table(block):
            cell = control("<w:tc>" + control(block) + "</w:tc>")
            return "<w:tbl>" + control("<w:tr>" + cell + "</w:tr>") + "</w:tbl>"
        body = table(paragraph("before") + table(paragraph("inside")) + paragraph("after"))
        data = package({"word/document.xml": '<w:document xmlns:w="urn:word"><w:body>' + body + '</w:body></w:document>'})
        result = convert("upload", data)
        self.assertEqual([e["text"] for e in result["elements"]], ["before", "inside", "after"])
        self.assertEqual([e.get("table_depth", 0) for e in result["elements"]], [0, 1, 0])
        self.assertEqual([n.text for n in BeautifulSoup(result["document_html"], "html.parser").select("td s")],
                         ["before", "inside", "after"])

    def test_word_review_context_crosses_paragraphs_and_cells(self):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        drawing = '<w:drawing><wp:docPr id="8" title="Plan" descr="North exit"/></w:drawing>'
        drawing = f'<mc:AlternateContent><mc:Choice Requires="wp">{drawing}</mc:Choice><mc:Fallback><w:pict><w:txbxContent><w:p><w:r><w:t>North exit</w:t></w:r></w:p></w:txbxContent></w:pict></mc:Fallback></mc:AlternateContent>'
        document = f'''<w:document {ns} xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
            xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><w:body>
            <w:p><w:r><w:t>See </w:t>{drawing}</w:r><w:commentRangeStart w:id="7"/><w:r><w:t> first</w:t></w:r></w:p>
            <w:tbl><w:tr><w:trPr><w:tblHeader/></w:trPr><w:tc><w:p><w:del w:author="A &amp; B" w:id="4"
            w:date="2024-05-01T00:00:00Z"><w:r><w:delText>Old</w:delText></w:r></w:del><w:commentRangeEnd w:id="7"/>
            <w:r><w:t> Current</w:t></w:r></w:p></w:tc></w:tr>
            <w:tr><w:trPr><w:tblHeader w:val="false"/></w:trPr><w:tc><w:p><w:r><w:rPr><w:smallCaps/></w:rPr>
            <w:t>Amount</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>'''
        result = convert("upload", package({"word/document.xml": document}))
        para, grid = result["elements"]
        self.assertEqual(para["text"], "See North exit first")
        self.assertEqual(para["runs"][1]["role"], "image_description")
        self.assertEqual(para["runs"][-1]["comment_ids"], ["7"])
        old, current = grid["formatted_cells"][0]["runs"]
        self.assertEqual(old["comment_ids"], ["7"])
        self.assertNotIn("comment_ids", current)
        self.assertEqual(old["revisions"], [{"type": "del", "author": "A & B", "id": "4", "date": "2024-05-01T00:00:00Z"}])
        dom = BeautifulSoup(result["document_html"], "html.parser")
        self.assertEqual(dom.select_one('[data-role="image_description"][data-title="Plan"]').text, "North exit")
        self.assertEqual(dom.select_one('th [data-revision-author="A & B"] del').text, "Old")
        self.assertEqual(dom.select_one('td [data-style="small_caps"]').text, "Amount")

    def test_rtf_group_resets_tables_and_supplementary_text(self):
        source = (br"{\rtf1\ansi{\header Top}{\footer Bottom}\strike Old {\b bold} "
                  br"\strike0 Current{\footnote Note}\par\trowd{\i cell}\cell next\cell\row}")
        result = convert("terms.rtf", source)
        header, para, grid, footer, note = result["elements"]
        self.assertEqual([(e["part"],e["text"]) for e in (header,footer,note)],
                         [("header","Top"), ("footer","Bottom"), ("footnote","Note")])
        self.assertEqual(para["text"], "Old bold Current")
        self.assertIn({"text":"bold","marks":["bold","strikethrough"]},para["runs"])
        self.assertEqual(grid["rows"], [["cell", "next"]])
        self.assertEqual(grid["formatted_cells"][0]["runs"], [{"text":"cell","marks":["italic"]}])
        dom = BeautifulSoup(result["document_html"], "html.parser")
        self.assertTrue(all("Current" not in e.text for e in dom.select("s")))

    def test_nested_word_cells_and_list_continuations(self):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        def paragraph(text):
            return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
        def grid(value):
            return f"<w:tbl><w:tr><w:tc>{value}</w:tc></w:tr></w:tbl>"
        source = grid(paragraph("before")+grid(paragraph("middle"))+paragraph("after"))
        doc = package({"word/document.xml": f"<w:document {ns}><w:body>{source}</w:body></w:document>"})
        self.assertEqual([e["text"] for e in convert("doc",doc)["elements"]], ["before","middle","after"])
        html = b"<html><ol><li>before<ul><li><s>middle</s></li></ul>after</li></ol></html>"
        result = convert("list.html", html)
        self.assertEqual([e["text"] for e in result["elements"]], ["before","middle","after"])
        dom = BeautifulSoup(result["document_html"], "html.parser")
        self.assertEqual(dom.ol.li.p.text, "after")
        self.assertEqual(dom.ol.li.ul.li.s.text, "middle")

    def test_formatted_email_alternative(self):
        mail = EmailMessage()
        mail["Subject"] = "Revision"
        mail.set_content("Payment in 30 days 15 days.")
        mail.add_alternative("<p>Payment in <s>30 days</s> <b>15 days</b>.</p>", subtype="html")
        result = convert("terms.eml", mail.as_bytes())
        dom = BeautifulSoup(result["document_html"], "html.parser")
        self.assertEqual((dom.s.text,dom.strong.text), ("30 days","15 days"))
        self.assertEqual(dom.body.get_text().count("Payment in"), 1)

    def test_word_saved_binary_and_xml(self):
        for suffix in ("doc", "docx"):
            with self.subTest(suffix=suffix):
                if suffix == "doc" and not (JAR.is_file() and shutil.which("java")):
                    self.skipTest("Legacy Word needs the local Tika runtime.")
                root = Path(__file__).resolve().parents[1]
                fixture = "tests/fixtures/synthetic/payment-terms.doc" if suffix == "doc" else "web/samples/payment-terms.docx"
                data = (root / fixture).read_bytes()
                result = convert("upload", data)
                self.assertEqual((result["format"], result["status"]), (suffix, "complete"))
                self.assertNotIn("chunks", result)
                paragraph, table = result["elements"]
                self.assertEqual(paragraph["text"], "Payment due in 30 days 15 days.")
                self.assertEqual("".join(r["text"] for r in paragraph["runs"]), paragraph["text"])
                self.assertEqual([(r["text"], r["marks"]) for r in paragraph["runs"] if "marks" in r],
                                 [("30 days", ["italic", "strikethrough"]), ("15 days", ["bold", "underline"])])
                self.assertEqual(table["formatted_cells"], [
                    {"row": 0, "column": 0, "runs": [{"text": "Withdrawn", "marks": ["strikethrough"]}]}])
                html = BeautifulSoup(result["document_html"], "html.parser")
                self.assertEqual([s.text for s in html.select("s")], ["30 days", "Withdrawn"])
                self.assertEqual(html.select_one("u strong").text, "15 days")
                self.assertEqual(html.select("td")[1].decode_contents(), "Approved")

    def test_word_style_overrides_and_tracked_revisions(self):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        styles = f'''<w:styles {ns}>
          <w:style w:type="character" w:styleId="Old"><w:rPr><w:strike/></w:rPr></w:style>
          <w:style w:type="character" w:styleId="Inherited"><w:basedOn w:val="Old"/></w:style></w:styles>'''
        document = f'''<w:document {ns}><w:body><w:p>
          <w:r><w:rPr><w:rStyle w:val="Inherited"/></w:rPr><w:t>same</w:t></w:r>
          <w:r><w:rPr><w:rStyle w:val="Inherited"/><w:strike w:val="0"/></w:rPr><w:t>same</w:t></w:r>
          <w:del><w:r><w:delText>deleted</w:delText></w:r></w:del>
          <w:ins><w:r><w:t>inserted</w:t></w:r></w:ins>
          <w:r><w:rPr><w:dstrike/></w:rPr><w:t>twice</w:t></w:r>
          <w:hyperlink w:anchor="intro"><w:r><w:rPr><w:highlight w:val="yellow"/>
          <w:vertAlign w:val="superscript"/></w:rPr><w:t>&lt;1&gt;</w:t></w:r></w:hyperlink>
          </w:p></w:body></w:document>'''
        result = convert("revision.docx", package({"word/document.xml": document, "word/styles.xml": styles}))
        runs = result["elements"][0]["runs"]
        self.assertEqual(runs[:2], [{"text": "same", "marks": ["strikethrough"]}, {"text": "same"}])
        html = BeautifulSoup(result["document_html"], "html.parser")
        for selector, expected in [("del", "deleted"), ("ins", "inserted"),
                                   ("s[data-style]", "twice"), ('a[href="#intro"] sup mark', "<1>")]:
            self.assertEqual(html.select_one(selector).text, expected)

    def test_markdown_and_html_keep_exact_mark_boundaries(self):
        for name, source in [("x.md", "# Header\n\n~~same~~ same **yes**"),
                             ("x.html", "<html><h1>Header</h1><p><span style='text-decoration:line-through'>same</span> same <b>yes</b></p></html>")]:
            with self.subTest(name=name):
                html = BeautifulSoup(convert(name, source.encode())["document_html"], "html.parser")
                self.assertEqual(html.p.text, "same same yes")
                self.assertEqual([s.text for s in html.select("s")], ["same"])
                self.assertEqual(html.strong.text, "yes")

    def test_spreadsheet_cell_and_partial_cell_format(self):
        book = Workbook()
        ws = book.active
        ws["A1"] = CellRichText("keep ", TextBlock(InlineFont(strike=True), "old"))
        ws["B1"] = 42
        ws["B1"].font = Font(strike=True)
        html = BeautifulSoup(convert("book.xlsx", office_bytes(book))["document_html"], "html.parser")
        self.assertEqual([s.text for s in html.select("td s")], ["old", "42"])
        self.assertEqual(html.td.text, "keep old")

    def test_spreadsheet_percent_and_elapsed_time(self):
        book = Workbook()
        sheet = book.active
        sheet["A1"] = 0.125
        sheet["A1"].number_format = "0.0%"
        sheet["C1"] = 2.0625
        sheet["C1"].number_format = "[h]:mm:ss"
        result = convert("upload", office_bytes(book))
        percent, elapsed = result["elements"][0]["cells"]
        self.assertEqual((percent["raw_value"], percent["number_format"]), ("0.125", "0.0%"))
        self.assertEqual((elapsed["raw_value"], elapsed["duration_seconds"]), ("2.0625", 178200))
        dom = BeautifulSoup(result["document_html"], "html.parser")
        self.assertEqual(dom.select_one('td[data-cell="A1"]')["data-number-format"], "0.0%")
        self.assertEqual(dom.select_one('td[data-cell="C1"]')["data-duration-seconds"], "178200.0")

    def test_html_hierarchy_line_break_and_spanning_header(self):
        source = b"""<html><p>First<br>Second</p><ol><li>Parent<ul><li><s>Old</s></li></ul></li>
          <li>Next</li></ol><table><tr><th colspan="2">Heading</th></tr><tr><td>A</td><td>B</td></tr></table></html>"""
        html = BeautifulSoup(convert("page.html", source)["document_html"], "html.parser")
        self.assertEqual(html.p.text, "First\nSecond")
        self.assertEqual(html.select_one("ol > li > ul > li > s").text, "Old")
        self.assertEqual(html.select_one("th[colspan='2']").text, "Heading")

    def test_opendocument_embedded_text_style(self):
        ns = " ".join(f'xmlns:{n}="urn:oasis:names:tc:opendocument:xmlns:{n}:1.0"'
                      for n in ("office", "text", "style", "table"))
        ns += ' xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"'
        styles = '<style:style style:family="text" style:name="old"><style:text-properties style:text-line-through-style="solid"/></style:style>'
        paragraph = '<text:p><text:span text:style-name="old">same</text:span> same</text:p>'
        for family, container in [("presentation", "<draw:page>{}</draw:page>"),
                                  ("spreadsheet", "<table:table><table:table-row><table:table-cell>{}</table:table-cell></table:table-row></table:table>")]:
            with self.subTest(family=family):
                content = f'<office:document-content {ns}><office:automatic-styles>{styles}</office:automatic-styles><office:body><office:{family}>{container.format(paragraph)}</office:{family}></office:body></office:document-content>'
                data = package({"content.xml": content, "mimetype": "application/vnd.oasis.opendocument." + family})
                html = BeautifulSoup(convert("upload", data)["document_html"], "html.parser")
                self.assertEqual([s.text for s in html.select("s")], ["same"])
                self.assertIn("same same", html.body.text)

    def test_slide_text_and_table(self):
        deck = Presentation()
        shapes = deck.slides.add_slide(deck.slide_layouts[6]).shapes
        box = shapes.add_textbox(0, 0, Inches(3), Inches(1))
        cell = shapes.add_table(1, 1, 0, Inches(1), Inches(3), Inches(1)).table.cell(0, 0)
        for frame in (box.text_frame, cell.text_frame):
            p = frame.paragraphs[0]
            r = p.add_run()
            r.text = "old"
            r._r.get_or_add_rPr().set("strike", "sngStrike")
            p.add_run().text = " current"
        html = BeautifulSoup(convert("deck.pptx", office_bytes(deck))["document_html"], "html.parser")
        self.assertEqual([s.text for s in html.select("s")], ["old", "old"])
        self.assertEqual(html.td.text, "old current")

    def test_legacy_slide_keeps_cell_formatting_and_note_ownership(self):
        from aidocprep.parsers.textual import html_elements
        markup = """<div class="slide"><div class="slide-content">
            <p>Summary</p><p>Summary</p>
            <table><tr><td>West</td><td><b>East</b></td></tr></table></div>
            <div class="notes-content"><p>Summary</p></div></div>"""
        layout = {1: {"title": "Summary", "tables": [[["", "West", "", "East", ""]]]}}
        first, second, grid, note = html_elements(markup, "ppt", slide_layout=layout)
        self.assertFalse(any("slide_role" in el for el in (first, second)))
        self.assertEqual(grid["rows"], [["", "West", "", "East", ""]])
        self.assertEqual(grid["formatted_cells"][0]["column"], 3)
        self.assertEqual(grid["formatted_cells"][0]["runs"][0]["marks"], ["bold"])
        self.assertEqual((note["slide"], note["part"], note["text"]), (1, "speaker_notes", "Summary"))

        layout[1]["tables"] = [[["West", "", "different source value"]]]
        self.assertEqual(list(html_elements(markup, "ppt", slide_layout=layout))[2]["rows"],
                         [["West", "East"]])

    def test_legacy_notes_distinguish_authored_asterisk_from_slide_number(self):
        from aidocprep.parsers.textual import html_elements
        markup = '<div class="slide"><div class="notes-content"><p>*</p><p>Source</p><p>*</p></div></div>'
        lines = [{"text": "*", "numberField": False}, {"text": "Source", "numberField": False},
                 {"text": "*", "numberField": True}]
        layout = {1: {"noteLines": lines}}
        def notes():
            return [e["text"] for e in html_elements(markup, "ppt", slide_layout=layout)]
        self.assertEqual(notes(), ["*", "Source"])
        lines[1]["text"] = "Different"
        self.assertEqual(notes(), ["*", "Source", "*"])
