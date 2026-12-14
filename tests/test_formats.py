import io
import json
import shutil
import unittest
import zipfile
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from struct import pack
from unittest.mock import patch

from bs4 import BeautifulSoup
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from converter import ParseError, convert
from setup_tika import JAR


def package(parts):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, value in parts.items():
            z.writestr(name, value)
    return buffer.getvalue()


def office_bytes(document):
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def scan(word="AIDOCPREP SAMPLE"):
    image = Image.new("RGB", (530, 95), "white")
    draw = ImageDraw.Draw(image)
    draw.text((12, 13), word, fill="black", font=ImageFont.load_default(size=48))
    return image


def image_bytes(fmt, image=None, **opts):
    out = io.BytesIO()
    (image or scan()).save(out, format=fmt, **opts)
    return out.getvalue()


def pdf_bytes(draw, **options):
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=(400, 500), **options)
    draw(c)
    c.save()
    return out.getvalue()


def body(result):
    return "\n".join(e["text"] for e in result["elements"])


class TextFormats(unittest.TestCase):
    def test_text_and_csv_can_start_with_bmp_initials(self):
        for filename in ("notes.txt", "upload", "misnamed.bmp"):
            with self.subTest(filename=filename):
                document = convert(filename, b"BMO project notes")
                self.assertEqual(document["format"], "txt")
                self.assertEqual(body(document), "BMO project notes")

        document = convert("metrics.csv", b"BMI,Height\n24,170\n25,165\n")
        self.assertEqual(document["format"], "csv")
        self.assertEqual(document["elements"][0]["rows"], [["BMI", "Height"], ["24", "170"], ["25", "165"]])

    def test_notebook_joins_a_unicode_pair_split_across_saved_stream_fragments(self):
        cells = [{"cell_type": "code", "source": "saved_example", "execution_count": 1,
                  "outputs": [{"output_type": "stream", "name": "stdout", "text": ["Start \ud83d", "\ude0a done"]}]}]
        data = json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": cells}).encode()
        result = convert("fragments.ipynb", data)
        self.assertEqual(result["elements"][-1]["text"], "Start 😊 done")

    def test_bom_and_legacy_encodings(self):
        for enc in ["utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "utf-32", "cp1252"]:
            with self.subTest(enc=enc):
                self.assertEqual(body(convert("document", "café".encode(enc))), "café")

    def test_utf16_without_bom_retains_zero_width_identifier(self):
        source = "Identifier\tInspection status\r\nA\u200bB\tConfirmed\r\n"
        for codec in ("utf-16-le", "utf-16-be"):
            with self.subTest(codec=codec):
                document = convert("registry.tsv", source.encode(codec))
                self.assertEqual(document["elements"][0]["rows"][-1], ["A\u200bB", "Confirmed"])

    def test_markdown_sections_long_words_and_ids(self):
        r = convert("wrong.pdf", ("# Heading\n\n- one\n\n" + "x"*900).encode())
        self.assertEqual(r["format"], "md")
        self.assertEqual(r["elements"][1]["type"], "list_item")
        self.assertTrue(r["warnings"])
        self.assertEqual([e["id"] for e in r["elements"]], ["e1", "e2", "e3"])
        self.assertEqual(r["elements"][2]["text"], "x"*900)
        self.assertIn("x"*900, r["document_html"])
        self.assertNotIn("chunks", r)

    def test_csv_multiline_ragged_and_trailing_empty(self):
        r = convert("quotes.csv", b'name;note;tax\nMia;"line 1\nline 2";\nBob;paid')
        self.assertEqual(r["elements"][0]["rows"][1], ["Mia", "line 1\nline 2", ""])
        self.assertEqual(r["status"], "complete")
        self.assertTrue(r["warnings"])

    def test_csv_partial_on_damaged_record(self):
        r = convert("data.csv", b'a,b\n1,2\n3,"unterminated')
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["elements"][0]["rows"][-1], ["1", "2"])

    def test_delimited_export_retains_large_quoted_notes_and_later_rows(self):
        note = ("Previous inspection\n" + "X" * 132_000)
        for name, separator in [("ledger.csv", ","), ("ledger.tsv", "\t")]:
            with self.subTest(name=name):
                content = f'ID{separator}Note\n0087{separator}"{note}"\n0088{separator}Approved\n'
                result = convert(name, content.encode())
                self.assertEqual(result["status"], "complete")
                self.assertEqual(result["elements"][0]["rows"], [["ID", "Note"], ["0087", note], ["0088", "Approved"]])

    def test_xml_signature_after_a_comment_and_processing_instruction(self):
        data = b"<!-- intake -->\n<?dispatch audit?>\n<registry><entry>Signed</entry></registry>"
        result = convert("attachment.download", data)
        self.assertEqual(result["format"], "xml")
        self.assertEqual(result["elements"][0]["xml_path"], "/registry[1]/entry[1]")

    def test_indented_txt_paragraphs_keep_tab_stops(self):
        for newline in ("\n", "\r", "\r\n"):
            with self.subTest(newline=repr(newline)):
                lines = ["  Delivery\tQuai été", "\t ", "  Account\t000087"]
                result = convert("dispatch.log", newline.join(lines).encode("cp1252"))
                self.assertEqual(result["format"], "txt")
                self.assertEqual([e["text"] for e in result["elements"]], [lines[0], lines[2]])

    def test_tsv_content_without_suffix(self):
        r = convert("input", b"title\tcount\nhat\t3")
        self.assertEqual(r["format"], "tsv")
        self.assertEqual(r["elements"][0]["rows"][1], ["hat", "3"])

    def test_tsv_vertical_tab_is_cell_content(self):
        r = convert("inventory.tsv", b"note\tcount\r\nCheck\vstock\t47\r\n")
        self.assertEqual(r["format"], "tsv")
        self.assertEqual(r["elements"][0]["rows"], [["note", "count"], ["Check\vstock", "47"]])

    def test_html_nested_table_hidden_content(self):
        r = convert("x.bin", b"<html><script>secret()</script><h1>Title</h1><p>See <b>this</b></p><table><tr><td>Cell</td></tr></table></html>")
        self.assertEqual([e["type"] for e in r["elements"]], ["heading", "paragraph", "table"])
        self.assertNotIn("secret", body(r))
        self.assertIn("See this", body(r))

    def test_html_inline_frame_contents_are_not_in_the_parent_document(self):
        markup = b"<html><iframe><p>Inactive frame text</p></iframe><p>Published heading</p></html>"
        result = convert("notice.html", markup)
        self.assertEqual([e["text"] for e in result["elements"]], ["Published heading"])

    def test_html_retains_one_term_for_all_its_definitions(self):
        markup = b"<html><dl><dt>Route</dt><dd>North</dd><dd>West</dd><dt>Pending</dt></dl></html>"
        result = convert("locations.html", markup)
        self.assertEqual([(e.get("label"), e["text"]) for e in result["elements"]],
                         [("Route", "Route: North"), ("Route", "Route: West"), (None, "Pending")])

    def test_nested_checkbox_does_not_hide_the_parent_control(self):
        data = b"<html><ul><li>Batch<ul><li><input type=checkbox checked>Child</li></ul><input type=checkbox>Owner</li></ul></html>"
        result = convert("check.html", data)
        self.assertEqual([(e["text"], e["checked"]) for e in result["elements"]],
                         [("Batch", False), ("Child", True), ("Owner", False)])

    def test_json_escaped_pointer_and_empty_record(self):
        self.assertEqual(convert("x", b'{"a/b~c":null}')["elements"][0]["pointer"], "/a~1b~0c")
        self.assertEqual(body(convert("x.json", b"[]")), "[]")

    def test_text_note_can_begin_with_a_literal_json_example(self):
        example = b'{"status":"ready"}'
        note = example + b"\nDocument the printed example.\n\nSigned off."
        result = convert("notes.txt", note)
        self.assertEqual(result["format"], "txt")
        self.assertEqual([e["text"] for e in result["elements"]],
                         ['{"status":"ready"}\nDocument the printed example.', "Signed off."])
        self.assertEqual(convert("data.txt", example)["format"], "json")
        with self.assertRaises(ParseError):
            convert("bad.json", b'{"unfinished":')

    def test_xml_namespaces_and_entities(self):
        r = convert("x", b'<r xmlns="urn:x"><field type="int">42</field></r>')
        self.assertEqual(r["elements"][0]["tag"], "{urn:x}field")
        self.assertEqual(r["elements"][0]["attributes"]["type"], "int")
        self.assertEqual(body(convert("entity.xml", b'<!DOCTYPE r [<!ENTITY a "X">]><r>&a;</r>')), "X")
        with self.assertRaises(ParseError):
            convert("entity.xml", b'<!DOCTYPE r [<!ENTITY a SYSTEM "missing.txt">]><r>&a;</r>')

    def test_mixed_xml_whitespace_attributes_and_empty_markers(self):
        r = convert("upload", b'<policy>Use <old/> then <value xml:space="preserve">   </value><signed by="AJ"/></policy>')
        fields = r["elements"]
        self.assertEqual([e["xml_content"] for e in fields], ["text", "empty", "tail", "text", "attributes"])
        self.assertEqual([e["text"] for e in fields[:4]], ["Use ", "", " then ", "   "])
        self.assertEqual(fields[1]["xml_path"], "/policy[1]/old[1]")
        self.assertEqual(fields[-1]["attributes"], {"by": "AJ"})

    def test_notebook_keeps_cell_roles_empty_cells_and_later_outputs(self):
        book = {"nbformat": 4, "cells": [
            {"cell_type": "markdown", "source": "~~old~~ current", "id": "m",
             "attachments": {"caption.txt": {"text/plain": ["Figure A"]}}},
            {"cell_type": "code", "source": "", "execution_count": None, "outputs": [
                {"output_type": "display_data", "data": []},
                {"output_type": "error", "ename": "ValueError", "evalue": "bad value", "traceback": []}]},
            {"cell_type": "raw", "source": ["end\n", "here"]}]}
        result = convert("wrong.doc", json.dumps(book).encode(), preview=False)
        self.assertEqual((result["format"], result["status"]), ("ipynb", "partial"))
        text, attachment, empty, error, raw = result["elements"]
        self.assertEqual(text["runs"][0], {"text": "old", "marks": ["strikethrough"]})
        self.assertEqual((attachment["part"], attachment["attachment"], attachment["text"]), ("cell_attachment", "caption.txt", "Figure A"))
        self.assertEqual((empty["notebook_cell"], empty["text"]), (2, ""))
        self.assertEqual((error["output_index"], error["text"]), (2, "ValueError: bad value"))
        self.assertEqual(raw["text"], "end\nhere")


class OfficeFormats(unittest.TestCase):
    def test_word_lists_inherit_numbering_from_paragraph_styles(self):
        from docx import Document
        from docx.enum.style import WD_STYLE_TYPE

        word = Document()
        style = word.styles.add_style("Action", WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = word.styles["List Number"]
        word.add_paragraph("Prepare", style=style)
        word.add_paragraph("Submit", style="List Number")
        word.add_paragraph("Attachment", style="List Bullet")
        cancelled = word.add_paragraph("Unnumbered", style=style)
        cancelled._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val = 0
        doc = convert("actions.docx", office_bytes(word))
        self.assertEqual(doc["status"], "complete")
        first, second, bullet, plain = doc["elements"]
        self.assertEqual([(e["type"], e["list_kind"], e["list_level"]) for e in (first, second, bullet)],
                         [("list_item", "ol", 0), ("list_item", "ol", 0), ("list_item", "ul", 0)])
        self.assertEqual(first["list_id"], second["list_id"])
        self.assertEqual(plain["type"], "paragraph")
        self.assertEqual([item.text.strip() for item in BeautifulSoup(doc["document_html"], "html.parser").select("ol > li")],
                         ["Prepare", "Submit"])

    def test_word_nested_list_level_uses_style_binding_and_direct_overrides(self):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        styles = f'''<w:styles {ns}><w:style w:type="paragraph" w:styleId="Substep"><w:pPr>
          <w:numPr><w:numId w:val="4"/></w:numPr></w:pPr></w:style></w:styles>'''
        numbering = f'''<w:numbering {ns}><w:abstractNum w:abstractNumId="2">
          <w:lvl w:ilvl="0"><w:numFmt w:val="decimal"/></w:lvl>
          <w:lvl w:ilvl="1"><w:pStyle w:val="Substep"/><w:numFmt w:val="decimal"/></w:lvl>
          </w:abstractNum><w:num w:numId="4"><w:abstractNumId w:val="2"/>
          <w:lvlOverride w:ilvl="1"><w:lvl w:ilvl="1"><w:pStyle w:val="Substep"/>
          <w:numFmt w:val="bullet"/></w:lvl></w:lvlOverride></w:num></w:numbering>'''
        document = f'''<w:document {ns}><w:body>
          <w:p><w:pPr><w:pStyle w:val="Substep"/></w:pPr><w:r><w:t>Check details</w:t></w:r></w:p>
          <w:p><w:pPr><w:pStyle w:val="Substep"/><w:numPr><w:ilvl w:val="0"/></w:numPr></w:pPr>
          <w:r><w:t>Continue</w:t></w:r></w:p></w:body></w:document>'''
        doc = convert("steps.docx", package({"word/document.xml": document, "word/numbering.xml": numbering,
                                             "word/styles.xml": styles}), preview=False)
        self.assertEqual([(e["list_kind"], e["list_level"]) for e in doc["elements"]], [("ul", 1), ("ol", 0)])

    def test_worksheet_embedded_chart_keeps_anchor_titles_and_series(self):
        import xlsxwriter

        stream = io.BytesIO()
        with xlsxwriter.Workbook(stream) as book:
            sheet = book.add_worksheet("Accounts")
            sheet.write_row("A1", ["Month", "Revenue"])
            sheet.write_row("A2", ["January", 100])
            sheet.write_row("A3", ["February", 200])
            chart = book.add_chart({"type": "column"})
            chart.set_title({"name": "Projected revenue, excluding VAT"})
            chart.add_series({"name": "=Accounts!$B$1", "categories": "=Accounts!$A$2:$A$3",
                              "values": "=Accounts!$B$2:$B$3"})
            sheet.insert_chart("D2", chart)
            book.add_worksheet("After chart").write("B1", "Final sheet")

        data = stream.getvalue()
        doc = convert("accounts.xlsx", data)
        self.assertEqual(doc["status"], "complete")
        title, series = [e for e in doc["elements"] if e.get("chart_path")]
        self.assertEqual(title["text"], "Projected revenue, excluding VAT")
        for element in (title, series):
            self.assertEqual((element["sheet"], element["cell"]), ("Accounts", "D2"))
            self.assertIn("end_cell", element)
        self.assertEqual(series["rows"], [["Category", "Revenue"], ["January", "100"], ["February", "200"]])
        self.assertEqual(doc["elements"][-1]["text"], "Final sheet")
        self.assertIn('data-cell="D2"', doc["document_html"])

        with zipfile.ZipFile(io.BytesIO(data)) as z:
            parts = {n: z.read(n) for n in z.namelist() if n != title["chart_path"]}
        partial = convert("broken-chart.xlsx", package(parts), preview=False)
        self.assertEqual(partial["status"], "partial")
        self.assertTrue(any("Accounts" in warning and "chart" in warning for warning in partial["warnings"]))
        self.assertEqual(partial["elements"][-1]["text"], "Final sheet")

    def test_worksheet_embedded_chart_without_cached_values_keeps_references(self):
        from openpyxl.chart import BarChart, Reference

        book = Workbook()
        sheet = book.active
        sheet.title = "Accounts"
        sheet.append(["Month", "Revenue"])
        sheet.append(["January", 100])
        sheet.append(["February", 200])
        chart = BarChart()
        chart.title = "Projected revenue, excluding VAT"
        chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=3), titles_from_data=True)
        chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=3))
        sheet.add_chart(chart, "D2")

        doc = convert("accounts.xlsx", office_bytes(book), preview=False)
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        chart_items = [e for e in doc["elements"] if e.get("cell") == "D2" and e["sheet"] == "Accounts"]
        title, categories, values, series = chart_items
        self.assertEqual(title["text"], "Projected revenue, excluding VAT")
        self.assertEqual((categories["axis"], categories["text"]), ("cat", "'Accounts'!$A$2:$A$3"))
        self.assertEqual((values["axis"], values["text"]), ("val", "'Accounts'!$B$2:$B$3"))
        self.assertEqual(series["series_name_ref"], "'Accounts'!B1")
        self.assertEqual(series["rows"], [["Category", "Revenue"], ["January", "100"], ["February", "200"]])

    def test_word_table_keeps_omitted_grid_slots(self):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        data = package({"word/document.xml": f'''<w:document {ns}><w:body><w:tbl>
          <w:tr><w:trPr><w:gridBefore w:val="1"/><w:tblHeader/></w:trPr>
          <w:tc><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Shift</w:t></w:r></w:p></w:tc></w:tr>
          <w:tr><w:trPr><w:gridAfter w:val="1"/></w:trPr>
          <w:tc><w:p><w:r><w:t>Late</w:t></w:r></w:p></w:tc></w:tr>
          </w:tbl></w:body></w:document>'''})
        table, = convert("shift.docx", data)["elements"]
        self.assertEqual(table["rows"], [["", "Shift"], ["Late", ""]])
        self.assertEqual(table["cell_structure"], [{"row": 0, "column": 1, "header": True}])
        self.assertEqual(table["formatted_cells"][0]["column"], 1)

    def test_filled_picture_placeholder_uses_the_embedded_image_reader(self):
        from pptx.enum.shapes import PP_PLACEHOLDER

        deck = Presentation()
        layout = next(layout for layout in deck.slide_layouts
                      if any(p.placeholder_format.type == PP_PLACEHOLDER.PICTURE for p in layout.placeholders))
        slide = deck.slides.add_slide(layout)
        placeholder = next(p for p in slide.placeholders if p.placeholder_format.type == PP_PLACEHOLDER.PICTURE)
        data = image_bytes("PNG")
        picture = placeholder.insert_picture(io.BytesIO(data))
        with patch("aidocprep.parsers.visual.image_elements", return_value=[{"type":"paragraph", "text":"Caption"}]) as read:
            result = convert("presentation.pptx", office_bytes(deck))
        self.assertEqual(result["status"], "complete")
        self.assertEqual([(e["text"],e["slide"],e["shape"]) for e in result["elements"]],
                         [("Caption",1,picture.name)])
        self.assertEqual(read.call_args.args[0], data)
        self.assertTrue(read.call_args.kwargs["embedded"])

    def test_word_revisions_notes_lists_and_merges(self):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        data = package({"word/document.xml": f'''<w:document {ns}><w:body>
          <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Title</w:t></w:r></w:p>
          <w:ins><w:p><w:pPr><w:numPr><w:ilvl w:val="2"/></w:numPr></w:pPr><w:r><w:t>New</w:t></w:r>
          <w:del><w:r><w:delText>Removed</w:delText></w:r></w:del><w:footnoteReference w:id="4"/></w:p></w:ins>
          <w:tbl><w:tr><w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>wide</w:t></w:r></w:p>
          <w:tbl><w:tr><w:tc><w:p><w:r><w:t>nested</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:tc></w:tr></w:tbl>
          </w:body></w:document>''', "word/footnotes.xml": f'<w:footnotes {ns}><w:footnote w:id="4"><w:p><w:r><w:t>Footnote</w:t></w:r></w:p></w:footnote></w:footnotes>'})
        r = convert("wrong.xlsx", data)
        self.assertEqual(r["format"], "docx")
        self.assertEqual(r["elements"][1]["list_level"], 2)
        self.assertEqual(r["elements"][1]["footnote_ids"], ["4"])
        self.assertIn("deletion", next(run["marks"] for run in r["elements"][1]["runs"] if run["text"] == "Removed"))
        self.assertEqual(r["elements"][2]["spans"][0]["value"], "2")
        self.assertIn("nested", body(r))
        self.assertEqual(r["elements"][-1]["note_id"], "4")

    def test_excel_sparse_coordinates_dates_cached_and_uncached_formulas(self):
        wb = Workbook()
        sheet = wb.active
        sheet.title = "Quotes"
        sheet["A1"], sheet["D1"], sheet["F1"] = "Total", "=2+3", "=2+4"
        sheet["A2"] = datetime(2024, 5, 4)
        sheet.merge_cells("A3:C3")
        sheet["A3"] = "merged"
        wb.create_sheet("Next")["B10"] = "second"
        with zipfile.ZipFile(io.BytesIO(office_bytes(wb))) as z:
            parts = {n: z.read(n) for n in z.namelist()}
        parts["xl/worksheets/sheet1.xml"] = parts["xl/worksheets/sheet1.xml"].replace(b'<f>2+3</f><v></v>', b'<f>2+3</f><v>5</v>')
        r = convert("book", package(parts))
        records = r["elements"]
        self.assertEqual([c["cell"] for c in records[0]["cells"]], ["A1", "D1", "F1"])
        self.assertEqual(records[0]["cells"][1]["cached"], "5")
        self.assertIsNone(records[0]["cells"][2]["cached"])
        dom = BeautifulSoup(r["document_html"], "html.parser")
        computed = dom.select_one('td[data-cell="D1"]')
        self.assertEqual((computed["data-formula"], computed["data-cached"], computed.text), ("2+3", "5", "5"))
        pending = dom.select_one('td[data-cell="F1"]')
        self.assertEqual(pending["data-formula"], "2+4")
        self.assertFalse(pending.has_attr("data-cached"))
        date_cell = dom.select_one('td[data-cell="A2"]')
        self.assertEqual(date_cell["data-number-format"], sheet["A2"].number_format)
        self.assertEqual(date_cell["data-raw-value"], "45416")
        self.assertIn("2024-05-04", records[1]["text"])
        self.assertIn("A3:C3", body(r))
        self.assertEqual(records[-1]["sheet"], "Next")
        parts["xl/worksheets/sheet2.xml"] = b"<broken"
        damaged = convert("book.xlsx", package(parts))
        self.assertEqual(damaged["status"], "partial")
        self.assertIn("Total", body(damaged))

    def test_slide_order_tables_notes_and_picture_text(self):
        deck = Presentation()
        first = deck.slides.add_slide(deck.slide_layouts[6])
        first.shapes.add_textbox(0, 0, Inches(4), Inches(1)).text = "First slide"
        first.notes_slide.notes_text_frame.text = "Remember this"
        second = deck.slides.add_slide(deck.slide_layouts[6])
        second.shapes.add_table(1, 1, 0, 0, Inches(3), Inches(2)).table.cell(0, 0).text = "Cell"
        second.shapes.add_picture(io.BytesIO(image_bytes("PNG")), 0, 0)
        with patch("aidocprep.parsers.visual.read_scan", return_value=[{"type": "paragraph", "text": "Picture text"}]):
            r = convert("deck", office_bytes(deck))
        self.assertEqual([e["slide"] for e in r["elements"]], [1, 1, 2, 2])
        self.assertEqual(r["elements"][1]["type"], "speaker_notes")
        self.assertEqual(r["elements"][2]["rows"], [["Cell"]])
        self.assertEqual(r["elements"][-1]["method"], "ocr")
        self.assertEqual(r["elements"][-1]["text"], "Picture text")


class VisualFormats(unittest.TestCase):
    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required for animated scan extraction")
    def test_lossy_webp_restoration_frame_preserves_only_printed_pages(self):
        size = (720, 192)
        font = ImageFont.load_default(size=43)

        def printed(label, ink):
            page = Image.new("RGB", size, (251, 251, 251))
            ImageDraw.Draw(page).text((46, 55), label, font=font, fill=(ink,) * 3)
            return page

        first = printed("STOCK POSTED", 19)
        blank = Image.new("RGB", size, "white")
        last = printed("COUNTER COPY", 140)
        output = io.BytesIO()
        first.save(output, "WEBP", save_all=True, append_images=[blank, last],
                   duration=[105, 150, 200], quality=78, lossless=False, loop=0)
        result = convert("receipt.webp", output.getvalue())
        self.assertEqual(result["status"], "partial")
        self.assertIn("No OCR text on image frame 2.", result["warnings"])
        self.assertEqual([(e["page"], e["text"]) for e in result["elements"]], [(1, "STOCK POSTED"), (3, "COUNTER COPY")])

    def test_apng_default_preview_is_outside_animation(self):
        frames = [Image.new("RGB", (42, 30), color) for color in ("red", "green", "blue")]
        for frame in frames:
            frame.putpixel((1, 1), (255, 255, 255))
        data = image_bytes("PNG", frames[0], save_all=True, append_images=frames[1:], default_image=True)

        def read(image, report, **kwargs):
            return [{"type": "paragraph", "text": str(image.getpixel((0, 0)))}]

        with patch("aidocprep.parsers.visual.read_scan", side_effect=read):
            response = convert("animation.png", data)
        self.assertEqual([(e["page"], e["text"]) for e in response["elements"]],
                         [(1, "(0, 128, 0)"), (2, "(0, 0, 255)")])

    def test_bmp_with_nonzero_reserved_fields_is_detected_without_a_filename(self):
        data = image_bytes("BMP")
        with patch("aidocprep.parsers.visual.read_scan", return_value=[{"type": "paragraph", "text": "Read me"}]):
            document = convert("upload", data[:6] + b"TEST" + data[10:])
        self.assertEqual(document["format"], "bmp")

    def test_packed_bmp_alpha_is_composited_against_white(self):
        header = pack("<2sIHHI", b"BM", 74, 0, 0, 70)
        dib = pack("<IiiHHIIiiII", 56, 2, 1, 1, 16, 3, 4, 0, 0, 0, 0)
        masks = pack("<IIII", 0x0f00, 0x00f0, 0x000f, 0xf000)
        samples = pack("<HH", 0x0f00, 0xf000)
        seen = []

        def recognize(image, report, **options):
            seen.extend(image.getpixel((column, 0)) for column in range(image.width))
            return [{"type": "paragraph", "text": "Recorded mark"}]

        with patch("aidocprep.parsers.visual.read_scan", side_effect=recognize):
            result = convert("overlay.bmp", header + dib + masks + samples)
        self.assertEqual(result["elements"][0]["text"], "Recorded mark")
        self.assertEqual(seen, [(255, 255, 255), (0, 0, 0)])

    def test_pdf_native_form_text_repeats_and_retains_rotation(self):
        data = io.BytesIO()
        doc = canvas.Canvas(data, pagesize=(540, 640))
        doc.beginForm("signature", 0, 0, 135, 26)
        doc.drawString(0, 10, "Checked manifest")
        doc.endForm()
        for left, angle in ((52, 0), (350, 90)):
            doc.saveState()
            doc.translate(left, 400)
            doc.rotate(angle)
            doc.doForm("signature")
            doc.restoreState()
        doc.drawString(50, 210, "Filed copy")
        doc.save()
        result = convert("manifest.pdf", data.getvalue())
        self.assertEqual([e["text"] for e in result["elements"]], ["Checked manifest", "Checked manifest", "Filed copy"])

    def test_pdf_rectangular_clipping_hides_only_the_scoped_glyphs(self):
        data = io.BytesIO()
        doc = canvas.Canvas(data, pagesize=(540, 640))
        doc.saveState()
        clip = doc.beginPath()
        clip.rect(10, 330, 220, 160)
        doc.clipPath(clip, stroke=0, fill=0)
        doc.drawString(20, 410, "Visible within clip")
        doc.drawString(300, 410, "Off-clip text")
        doc.restoreState()
        doc.drawString(300, 300, "Visible outside saved scope")
        doc.save()
        result = convert("clipped.pdf", data.getvalue())
        self.assertEqual([e["text"] for e in result["elements"]],
                         ["Visible within clip", "Visible outside saved scope"])

    def test_pdf_uses_the_default_visibility_of_optional_text_layers(self):
        from pypdf import PdfWriter
        from pypdf.generic import (
            ArrayObject,
            DictionaryObject,
            NameObject,
            TextStringObject,
        )

        source = io.BytesIO()
        doc = canvas.Canvas(source, pagesize=(540, 640))
        doc.drawString(45, 510, "Released record")
        doc.addLiteral("/OC /Draft BDC")
        doc.drawString(45, 400, "Hidden layer text")
        doc.addLiteral("EMC")
        doc.drawString(45, 290, "Closing note")
        doc.save()
        deck = PdfWriter(clone_from=io.BytesIO(source.getvalue()))
        layer = deck._add_object(DictionaryObject({NameObject("/Type"): NameObject("/OCG"),
                                                 NameObject("/Name"): TextStringObject("Draft")}))
        deck.root_object[NameObject("/OCProperties")] = DictionaryObject({NameObject("/OCGs"): ArrayObject([layer]),
            NameObject("/D"): DictionaryObject({NameObject("/OFF"): ArrayObject([layer])})})
        deck.pages[0]["/Resources"][NameObject("/Properties")] = DictionaryObject({NameObject("/Draft"): layer})
        data = io.BytesIO()
        deck.write(data)
        result = convert("layers.pdf", data.getvalue())
        self.assertEqual([e["text"] for e in result["elements"]], ["Released record", "Closing note"])

    def test_big_endian_bigtiff_preserves_physical_page_order(self):
        from io import BytesIO

        import numpy as np
        import tifffile

        first = np.arange(24, dtype=np.uint8).reshape(4, 6)
        second = first + 30
        output = BytesIO()
        with tifffile.TiffWriter(output, bigtiff=True, byteorder=">") as writer:
            for pixels in (first, second):
                writer.write(pixels, photometric="minisblack", metadata=None)

        def recognize(image, *_args, **_kwargs):
            value = str(image.getpixel((0, 0))[0])
            return [{"type": "paragraph", "text": value}]

        with patch("aidocprep.parsers.visual.read_scan", side_effect=recognize):
            result = convert("scans.tiff", output.getvalue())
        self.assertEqual(result["format"], "tiff")
        self.assertEqual([(page["page"], page["text"]) for page in result["elements"]],
                         [(1, "0"), (2, "30")])

    def test_all_images_content_sniffing_and_multiframe(self):
        for fmt in ["PNG", "JPEG", "GIF", "BMP", "WEBP", "TIFF"]:
            with self.subTest(fmt=fmt), patch("aidocprep.parsers.visual.read_scan", return_value=[{"type": "paragraph", "text": "Read me"}]):
                r = convert("wrong.doc", image_bytes(fmt))
                self.assertEqual(r["format"], fmt.lower())
                self.assertEqual(r["elements"][0]["page"], 1)
                self.assertEqual(body(r), "Read me")
        with patch("aidocprep.parsers.visual.read_scan", side_effect=[[{"type": "paragraph", "text": "One"}], []]):
            r = convert("scan", image_bytes("TIFF", save_all=True, append_images=[scan("SECOND")]))
        self.assertEqual(body(r), "One")
        self.assertEqual(r["status"], "partial")
        self.assertIn("frame 2", r["warnings"][0])

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required for end-to-end OCR")
    def test_pdf_mixed_ocr_and_digital_and_scan_only(self):
        def draw(c):
            c.drawString(20, 450, "Digital header")
            c.drawImage(ImageReader(scan("AIDOCPREP SAMPLE")), 25, 170, width=330, height=65)
            c.showPage()
            c.drawImage(ImageReader(scan("SECOND SAMPLE")), 25, 170, width=330, height=65)
        r = convert("report.txt", pdf_bytes(draw))
        self.assertIn("Digital header", body(r))
        self.assertEqual({e["page"] for e in r["elements"] if e.get("method") == "ocr"}, {1, 2})
        self.assertIn("SAMPLE", body(r).upper())

    def test_pdf_blank_page_marker_and_encryption(self):
        def draw(c):
            c.drawString(20, 450, "Keep me")
            c.showPage()
            c.showPage()
        with patch("aidocprep.parsers.visual.ocr", return_value=""):
            doc = convert("doc", pdf_bytes(draw))
            self.assertEqual(doc["status"], "complete")
            self.assertEqual(doc["elements"][-1], {"id":"e2", "type":"page", "text":"", "page":2, "page_status":"blank"})
        with self.assertRaises(ParseError) as e:
            convert("doc", pdf_bytes(draw, encrypt=StandardEncryption("secret")))
        self.assertEqual(e.exception.code, "encrypted")

    def test_pdf_retains_unpainted_ocr_text_only_over_a_raster_image(self):
        def draw(canvas):
            image = Image.new("L", (220, 42), 255)
            ImageDraw.Draw(image).text((4, 6), "Copied invoice", fill=0)
            canvas.drawImage(ImageReader(image), 20, 210, width=260, height=45)
            canvas.setFont("Helvetica", 16)
            canvas.drawString(20, 360, "Visible receipt")
            for text, y in [("Copied invoice", 230), ("Retired version", 150)]:
                hidden = canvas.beginText(24, y)
                hidden.setTextRenderMode(3)
                hidden.textOut(text)
                canvas.drawText(hidden)
        with patch("aidocprep.parsers.visual.ocr", return_value=""):
            result = convert("archive.pdf", pdf_bytes(draw))
        self.assertEqual([e["text"] for e in result["elements"]], ["Visible receipt", "Copied invoice"])

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required for searchable scan comparison")
    def test_pdf_search_overlay_does_not_duplicate_the_same_printed_line(self):
        def draw(canvas):
            image = Image.new("L", (720, 192), 251)
            font = ImageFont.load_default(size=43)
            ImageDraw.Draw(image).text((46, 55), "STOCK POSTED", font=font, fill=19)
            canvas.drawImage(ImageReader(image), 40, 260, width=476, height=127)
            canvas.drawImage(ImageReader(image), 40, 110, width=476, height=127)
            overlay = canvas.beginText(70, 331)
            overlay.setFont("Helvetica-Bold", 22)
            overlay.setTextRenderMode(3)
            overlay.textOut("STOCK POSTED")
            canvas.drawText(overlay)

        result = convert("stock.pdf", pdf_bytes(draw))
        copies = [e for e in result["elements"] if e["text"] == "STOCK POSTED"]
        self.assertEqual([e.get("method") for e in copies], [None, "ocr"])
        self.assertGreater(copies[1]["bbox"][1] - copies[0]["bbox"][1], 100)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract required for image-only table extraction")
    def test_pdf_image_strips_in_unruled_rows(self):
        # The amounts are intentionally identical in separate columns. Paint
        # order is reversed, and no horizontal rule separates the body rows.
        def draw(c):
            for x in (18, 165, 285, 390):
                c.line(x, 200, x, 365)
            for y in (200, 334, 365):
                c.line(18, y, 390, y)
            labels = [(22, 425, "Invoice summary"), (22, 341, "Service"), (170, 341, "Quantity"),
                      (289, 341, "Total"), (22, 305, "Packing"), (170, 305, "7"),
                      (289, 305, "7"), (22, 275, "Delivery"), (289, 275, "12.50"),
                      (22, 145, "End of invoice")]
            for x, y, text in reversed(labels):
                font = ImageFont.load_default(size=42)
                im = Image.new("L", (int(font.getlength(text))+14, 64), 255)
                ImageDraw.Draw(im).text((6, 1), text, font=font, fill=0)
                c.drawImage(ImageReader(im), x, y, im.width/4, im.height/4)
        result = convert("invoice", pdf_bytes(draw))
        elements = result["elements"]
        self.assertEqual([e["type"] for e in elements], ["paragraph", "table", "paragraph"])
        self.assertIn("Invoice summary", elements[0]["text"])
        self.assertIn("End of invoice", elements[-1]["text"])
        self.assertEqual(elements[1]["rows"], [["Service", "Quantity", "Total"],
                                               ["Packing", "7", "7"], ["Delivery", "", "12.50"]])
        self.assertEqual(len(elements[1]["row_bboxes"]), 3)
        self.assertEqual(elements[1]["method"], "ocr")

    def test_pdf_columns_and_table_continuation(self):
        def draw(c):
            for x, text in [(20, "Left"), (230, "Right")]:
                for i in range(3):
                    c.drawString(x, 450 - 18*i, text + str(i))
            for y in [70, 420]:
                for x in [20, 100, 180]:
                    c.line(x, y-40, x, y)
                for yy in [y, y-20, y-40]:
                    c.line(20, yy, 180, yy)
                c.drawString(24, y-14, "Name")
                c.drawString(104, y-14, "Price")
                c.drawString(24, y-34, "Item")
                c.drawString(104, y-34, "42")
                c.showPage()
        r = convert("doc", pdf_bytes(draw))
        self.assertLess(body(r).index("Left2"), body(r).index("Right0"))
        tables = [e for e in r["elements"] if e["type"] == "table"]
        self.assertEqual(tables[1]["possible_continuation_of"], tables[0]["table_ref"])
        self.assertEqual(tables[0]["rows"][1], ["Item", "42"])


class ContainersAndErrors(unittest.TestCase):
    def test_delivery_status_preserves_separate_recipient_blocks(self):
        message = b"""From: postmaster@example.org
Subject: Delivery report
MIME-Version: 1.0
Content-Type: multipart/report; report-type=delivery-status; boundary=report

--report
Content-Type: text/plain

Two recipients
--report
Content-Type: message/delivery-status

Reporting-MTA: dns; mail.example.org

Final-Recipient: rfc822; first@example.org
Action: delivered

Final-Recipient: rfc822; second@example.org
Action: delayed
--report--
"""
        result = convert("delivery.eml", message)
        reports = [e for e in result["elements"] if e.get("report_type") == "message/delivery-status"]
        self.assertEqual([(e["report_block"], e["text"]) for e in reports], [
            (1, "Reporting-MTA: dns; mail.example.org"),
            (2, "Final-Recipient: rfc822; first@example.org\nAction: delivered"),
            (3, "Final-Recipient: rfc822; second@example.org\nAction: delayed"),
        ])

    def test_placeholder_email_uses_unstyled_html_and_keeps_attachments(self):
        for placeholder in ("View in an HTML client.", "Please read this message in an HTML-capable viewer.",
                            "This email is in HTML format."):
            for html in ("<p>Payment due $562.93</p>", "<p><strong>Payment due</strong> $562.93</p>"):
                mail = EmailMessage()
                mail.set_content(placeholder)
                mail.add_alternative(html, subtype="html")
                mail.get_payload()[1].add_related("Inline", filename="memo.txt")
                mail.add_attachment("End", filename="end.txt")
                with self.subTest(placeholder=placeholder, html=html):
                    result = convert("invoice.eml", mail.as_bytes())
                    self.assertEqual(result["status"], "complete")
                    self.assertEqual(result["warnings"], [])
                    self.assertEqual([e["text"] for e in result["elements"]],
                                     ["Payment due $562.93", "Inline", "End"])

    def test_placeholder_only_fallback_reports_missing_email_details(self):
        mail = EmailMessage()
        mail.set_content("View in an HTML client.")
        mail.add_alternative("<p>Payment due $562.93</p>", subtype="html")
        mail.add_attachment("End", filename="note.txt")
        with patch.dict("sys.modules", {"bs4": None}):
            result = convert("invoice.eml", mail.as_bytes())
        self.assertEqual(result["status"], "partial")
        self.assertIn("aidocprep[full]", result["warnings"][0])
        self.assertEqual(result["elements"][-1]["text"], "End")

    def test_email_alternatives_expose_differences_without_duplicate_output(self):
        for plain, html, expected, warning in (
            ("Payment   due\n$562.93", "<p>Payment due $562.93</p>", "Payment   due\n$562.93", False),
            ("Invoice", "<p>Invoice 123</p>", "Invoice 123", True),
            ("Invoice 123", "<b>Invoice</b>", "Invoice 123", True),
            ("Amount 12", "<p>Amount 32</p>", "Amount 32", True),
            ("Amount 12", "<p>View in an HTML client.</p>", "Amount 12", False),
        ):
            mail = EmailMessage()
            mail.set_content(plain)
            mail.add_alternative(html, subtype="html")
            with self.subTest(plain=plain, html=html):
                result = convert("invoice.eml", mail.as_bytes())
                self.assertEqual([e["text"] for e in result["elements"]], [expected])
                self.assertEqual(bool(result["warnings"]), warning)
                if warning:
                    self.assertIn("alternatives differ", result["warnings"][0])
                    self.assertNotIn(expected, result["warnings"][0])

    def test_short_html_alternative_keeps_detailed_plain_body(self):
        mail = EmailMessage()
        mail.set_content("Hello\n\nPlease pay invoice R100 this Friday.\n\nThank you.")
        mail.add_alternative("<p>HTML summary</p>", subtype="html")
        mail.add_attachment("note", filename="note.txt")
        result = convert("statement.eml", mail.as_bytes())
        self.assertEqual([e["text"] for e in result["elements"]],
                         ["Hello", "Please pay invoice R100 this Friday.", "Thank you.", "note"])
        self.assertIn("alternatives differ", result["warnings"][0])

    def test_missing_html_reader_preserves_plain_body_and_sibling_attachments(self):
        mail = EmailMessage()
        mail["Subject"] = "Statement"
        mail.set_content("Latest answer\n> previous answer")
        mail.add_alternative("<p><b>Rich answer</b></p>", subtype="html")
        mail.get_payload()[1].add_related("Inline note", filename="note.txt")
        mail.add_attachment("Name,Qty\nBob,2", subtype="csv", filename="items.csv")
        with patch.dict("sys.modules", {"bs4": None}):
            result = convert("message.eml", mail.as_bytes())
        self.assertEqual(result["status"], "complete")
        self.assertEqual(len(result["warnings"]), 1)
        self.assertIn("plain-text", result["warnings"][0])
        _, answer, quote, inline, table = result["elements"]
        self.assertEqual(answer["text"], "Latest answer")
        self.assertEqual((quote["type"], quote["text"]), ("quoted_reply", "> previous answer"))
        self.assertEqual((inline["text"], inline["source_path"]), ("Inline note", ["note.txt"]))
        self.assertEqual((table["rows"][1], table["source_path"]), (["Bob", "2"], ["items.csv"]))

    def test_skipped_html_body_preserves_nested_and_later_attachments(self):
        for blank_plain in (False, True):
            inner = EmailMessage()
            if blank_plain:
                inner.set_content("\n")
                inner.add_alternative("<p>HTML only</p>", subtype="html")
            else:
                inner.set_content("<p>HTML only</p>", subtype="html")
            inner.add_attachment("Nested", filename="part.txt")
            mail = EmailMessage()
            mail.set_content("Cover")
            mail.add_attachment(inner, filename="forwarded.eml")
            mail.add_attachment("End", filename="end.txt")
            with self.subTest(blank_plain=blank_plain), patch.dict("sys.modules", {"bs4": None}):
                result = convert("forward.eml", mail.as_bytes())
                self.assertEqual(result["status"], "partial")
                self.assertEqual([e["text"] for e in result["elements"]], ["Cover", "Nested", "End"])
                self.assertEqual(result["elements"][1]["source_path"], ["forwarded.eml", "part.txt"])
                self.assertIn("forwarded.eml: Skipped the HTML", result["warnings"][0])
                self.assertIn("aidocprep[full]", result["warnings"][0])

    def test_damaged_html_probe_keeps_complete_plain_alternative(self):
        def damaged_html(text):
            yield {"type": "heading", "text": "Incomplete header"}
            raise ValueError("Private contents")

        mail = EmailMessage()
        mail.set_content("Complete answer")
        mail.add_alternative("<h1>Heading</h1>", subtype="html")
        mail.add_attachment("End", filename="end.txt")
        with patch("aidocprep.parsers.textual.html_elements", damaged_html):
            result = convert("message.eml", mail.as_bytes())
        self.assertEqual(result["status"], "partial")
        self.assertEqual([e["text"] for e in result["elements"]], ["Complete answer", "End"])
        self.assertIn("text/html", result["warnings"][0])
        self.assertNotIn("Private contents", str(result["warnings"]))

    def test_unsupported_transfer_falls_back_to_other_email_body(self):
        for index, expected in ((0, "Rich answer"), (1, "Plain answer")):
            mail = EmailMessage()
            mail.set_content("Plain answer")
            mail.add_alternative("<p><b>Rich answer</b></p>", subtype="html")
            mail.get_payload()[index].replace_header("Content-Transfer-Encoding", "x-historical")
            mail.add_attachment("End", filename="end.txt")
            with self.subTest(index=index):
                result = convert("message.eml", mail.as_bytes())
                self.assertEqual(result["status"], "partial")
                self.assertEqual([e["text"] for e in result["elements"]], [expected, "End"])
                self.assertIn("x-historical", result["warnings"][0])

    def test_email_alternatives_inline_images_attachment_and_quotes(self):
        mail = EmailMessage()
        mail["Subject"], mail["From"] = "Quote", "sender@example.org"
        mail.set_content("Latest answer\n> previous answer")
        mail.add_alternative("<p>Duplicate alternative</p>", subtype="html")
        mail.get_payload()[1].add_related(image_bytes("PNG"), maintype="image", subtype="png", cid="<fig>")
        mail.add_attachment(b"Name,Qty\nBob,2", maintype="application", subtype="octet-stream", filename="items.csv")
        mail.add_attachment(b"MZ\x00", maintype="application", subtype="octet-stream", filename="unknown.exe")
        with patch("aidocprep.parsers.visual.read_scan", return_value=[{"type": "paragraph", "text": "Picture"}]):
            r = convert("message.bin", mail.as_bytes())
        self.assertEqual(r["format"], "eml")
        self.assertEqual(r["status"], "partial")
        self.assertNotIn("Duplicate alternative", body(r))
        self.assertIn("Picture", body(r))
        self.assertIn("quoted_reply", [e["type"] for e in r["elements"]])
        self.assertEqual(r["elements"][-1]["source_path"], ["items.csv"])
        self.assertTrue(any("unknown.exe" in w for w in r["warnings"]))

    def test_mime_related_start_and_unreadable_attachment_keep_separate_owners(self):
        mail = EmailMessage()
        mail["Subject"] = "Work order"
        mail.make_mixed()
        related = EmailMessage()
        related.make_related()
        related.set_param("start", "<latest>")
        for content_id, text in [("<earlier>", "Archived label"), ("<latest>", "Open work order")]:
            part = EmailMessage()
            part.set_content(text)
            part["Content-ID"] = content_id
            related.attach(part)
        mail.attach(related)
        mail.add_attachment(b"Opaque data", maintype="text", subtype="plain", filename="opaque.txt")
        mail.get_payload()[-1].replace_header("Content-Transfer-Encoding", "x-historical")
        mail.add_attachment(b"Signed by depot", maintype="text", subtype="plain", filename="signed.txt")
        result = convert("order.eml", mail.as_bytes())
        self.assertEqual(result["status"], "partial")
        self.assertEqual([e["text"] for e in result["elements"] if e["type"] == "paragraph"],
                         ["Open work order", "Signed by depot"])
        self.assertEqual(result["elements"][-1]["source_path"], ["signed.txt"])
        self.assertTrue(any("opaque.txt" in warning for warning in result["warnings"]))

    def test_zip_nested_provenance_and_limits(self):
        data = package({"more.zip": package({"a.md": "# Hello"}), "unreadable.bin": b"MZ\0"})
        r = convert("no-extension", data)
        self.assertEqual(r["elements"][0]["source_path"], ["more.zip", "a.md"])
        self.assertEqual(r["status"], "partial")
        limited = package({str(i): "one" for i in range(105)})
        self.assertEqual(convert("archive", limited)["status"], "partial")

    def test_invalid_files_are_structured_failures(self):
        for name, data, code in [("a", b"", "empty"), ("a.txt", b"MZ\0", "unsupported"),
                                 ("a", b"PK\x03\x04bad", "damaged"), ("a.pdf", b"%PDF-broken", "damaged"),
                                 ("a.png", b"\x89PNG\r\n\x1a\nbad", "damaged"),
                                 ("blank.txt", b"  ", "no_content")]:
            with self.subTest(name=name, data=data), self.assertRaises(ParseError) as ctx:
                convert(name, data)
            self.assertEqual(ctx.exception.code, code)


class PublicationFormats(unittest.TestCase):
    def test_wordperfect_joins_only_fragments_of_the_same_native_run(self):
        from aidocprep.parsers.wordperfect import restore_split_paragraphs

        prefix = b"\xffWPC" + pack("<I", 16) + bytes(8)
        first, last = "R" * 4096, "tail"
        text = [{"type": "paragraph", "text": first}, {"type": "paragraph", "text": last}]
        combined = prefix + (first + last).encode() + b"\xcc"
        separated = prefix + first.encode() + b"\xcc" + last.encode() + b"\xcc"
        self.assertEqual(restore_split_paragraphs(combined, text), [{"type": "paragraph", "text": first + last}])
        self.assertEqual(restore_split_paragraphs(separated, text), text)

    def test_rtf_unicode_alternatives_keep_the_chosen_destination(self):
        data = br"{\rtf1\ansi Before {\upr{Retired {\upr{Other}{\*\ud Hidden}}}{\*\ud \uc1\u937? Released}} after}"
        self.assertEqual([e["text"] for e in convert("alternate.rtf", data)["elements"]], ["Before Ω Released after"])

    def test_epub_fallback_chain_keeps_spine_position(self):
        data = package({"mimetype": "application/epub+zip",
            "META-INF/container.xml": '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>',
            "book.opf": '<package><manifest><item id="a" href="a.bin" media-type="application/octet-stream" fallback="b"/>'
                        '<item id="b" href="b.bin" media-type="application/octet-stream" fallback="c"/>'
                        '<item id="c" href="c.xhtml" media-type="application/xhtml+xml"/>'
                        '</manifest><spine><itemref idref="a"/></spine></package>',
            "c.xhtml": '<html><body><p>Published item</p></body></html>'})
        result = convert("alternate.epub", data)
        self.assertEqual(result["status"], "complete")
        self.assertEqual([(e["text"], e["part"], e["spine_index"]) for e in result["elements"]],
                         [("Published item", "c.xhtml", 1)])

    def test_epub_xhtml_table_respects_xml_encoding(self):
        for declaration, codec in [("", "utf-8"), ('<?xml version="1.0" encoding="windows-1250"?>', "cp1250"),
                                   ('<?xml version="1.0" encoding="UTF-16"?>', "utf-16")]:
            with self.subTest(codec=codec):
                data = package({"mimetype": "application/epub+zip",
                    "META-INF/container.xml": '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>',
                    "book.opf": '<package><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>'
                                '</manifest><spine><itemref idref="a"/></spine></package>',
                    "a.xhtml": (declaration + '<html xmlns="http://www.w3.org/1999/xhtml"><body>'
                                '<table><caption>Příjem</caption><tr><td>Žďár</td></tr></table></body></html>').encode(codec)})
                result = convert("dispatch.epub", data)
                self.assertEqual([e["text"] for e in result["elements"]], ["Příjem", "Žďár"])

    def test_odt_omits_revision_storage_and_orders_nested_table(self):
        ns = ' '.join(f'xmlns:{name}="urn:oasis:names:tc:opendocument:xmlns:{name}:1.0"'
                      for name in ('office', 'text', 'table'))
        content = f'''<office:document-content {ns}><office:body><office:text>
          <text:tracked-changes><text:changed-region><text:deletion><text:p>Withdrawn path</text:p>
          </text:deletion></text:changed-region></text:tracked-changes>
          <table:table><table:table-row><table:table-cell><text:p>First check</text:p>
          <table:table><table:table-row><table:table-cell><text:p>Inner check</text:p></table:table-cell>
          </table:table-row></table:table><text:p>Last check</text:p></table:table-cell></table:table-row></table:table>
          </office:text></office:body></office:document-content>'''
        result = convert("dispatch.odt", package({"mimetype": "application/vnd.oasis.opendocument.text", "content.xml": content}))
        self.assertEqual([(e["text"], e["table_depth"]) for e in result["elements"]],
                         [("First check", 0), ("Inner check", 1), ("Last check", 0)])

    def test_org_saved_source_result_remains_visible(self):
        data = b"#+BEGIN_SRC text\nSubmitted form\n#+END_SRC\n\n#+RESULTS:\n: Printed receipt\n"
        self.assertEqual([(e["type"], e["text"]) for e in convert("result.org", data)["elements"]],
                         [("code", "Submitted form\n"), ("code", "Printed receipt\n")])

    def test_rst_figure_legend_stays_separate_from_the_caption(self):
        data = b".. figure:: scan.svg\n   :alt: Panel\n\n   Filed diagram\n\n   Printed legend\n"
        self.assertEqual([(e["type"], e["text"]) for e in convert("filing.rst", data)["elements"]],
                         [("paragraph", "Panel"), ("caption", "Filed diagram"), ("paragraph", "Printed legend")])


requires_tika = unittest.skipUnless(JAR.is_file() and shutil.which("java"), "Install the Apache Tika compatibility runtime")


class CompatibilityFormats(unittest.TestCase):
    @requires_tika
    def test_real_binary_office_and_outlook_documents(self):
        for name in ["testWORD.doc", "testPPT.ppt", "testEXCEL.xls", "testEXCEL.xlsb", "testMSG.msg"]:
            file = Path(__file__).parent / "fixtures/tika" / name
            with self.subTest(name=file.name):
                fmt = file.suffix[1:]
                r = convert("renamed.bin", file.read_bytes())
                self.assertEqual(r["format"], fmt)
                self.assertEqual(r["parser"], "apache-tika")
                self.assertGreater(len(body(r)), 10)

    @requires_tika
    def test_binary_fallback_identifies_extensionless_wordperfect(self):
        file = Path(__file__).parent / "fixtures/tika/wordperfect.wpd"
        r = convert("upload", file.read_bytes())
        self.assertIn("wordperfect", r["format"])
        self.assertIn("APPENDIX", body(r))

    def test_rtf_unicode(self):
        r = convert("wrong.txt", br"{\rtf1\ansi Caf\u233? AIDocPrep\par Second paragraph}")
        self.assertIn("Café", body(r))
        self.assertIn("Second paragraph", body(r))

    def test_opendocument_types_and_epub(self):
        for fmt, kind, content in [
            ("odt", "text", "<text:p>AIDocPrep sample</text:p>"),
            ("odp", "presentation", "<draw:page><draw:frame><draw:text-box><text:p>AIDocPrep sample</text:p></draw:text-box></draw:frame></draw:page>"),
            ("ods", "spreadsheet", "<table:table><table:table-row><table:table-cell><text:p>AIDocPrep sample</text:p></table:table-cell></table:table-row></table:table>")]:
            with self.subTest(fmt=fmt):
                attrs = " ".join(f'xmlns:{p}="urn:oasis:names:tc:opendocument:xmlns:{uri}:1.0"' for p,uri in
                                 [("text","text"),("office","office"),("draw","drawing"),("table","table")])
                doc = f"<office:document-content {attrs}><office:body><office:{kind}>{content}</office:{kind}></office:body></office:document-content>"
                r = convert("input", package({"mimetype": "application/vnd.oasis.opendocument."+kind, "content.xml": doc}))
                self.assertEqual(r["format"], fmt)
                self.assertIn("AIDocPrep sample", body(r))
        epub = package({"mimetype": "application/epub+zip",
            "META-INF/container.xml": '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
            "book.opf": '<package xmlns="http://www.idpf.org/2007/opf" version="2.0"><metadata/><manifest><item id="p" href="p.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="p"/></spine></package>',
            "p.xhtml": '<html xmlns="http://www.w3.org/1999/xhtml"><body><p>AIDocPrep chapter</p></body></html>'})
        self.assertIn("AIDocPrep chapter", body(convert("input", epub)))
