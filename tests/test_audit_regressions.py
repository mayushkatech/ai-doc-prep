"""Source-derived checks for losses identified by the eight Docker audits."""
import io
import json
import unittest
from pathlib import Path
from zipfile import ZipFile

from jsonschema import validate
from lxml import etree
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.defined_name import DefinedName
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from converter import convert, write_document
from test_formats import office_bytes, package, pdf_bytes


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def by_type(doc, kind):
    return [e for e in doc["elements"] if e["type"] == kind]


class AuditRegressions(unittest.TestCase):
    def test_pdf_interactive_content_keeps_page_and_values(self):
        def draw(c):
            c.drawString(20, 430, "Intake")
            c.bookmarkPage("start")
            c.addOutlineEntry("Intake details", "start")
            c.acroForm.textfield(name="department", value="Archives", x=30, y=80)
            c.acroForm.checkbox(name="approved", checked=True, x=20, y=45)
            c.showPage()
            c.drawString(20, 430, "References")
            c.bookmarkPage("references")
            c.addOutlineEntry("References", "references", level=1)
            c.linkURL("https://example.org/manual", (20, 300, 140, 320))
            c.textAnnotation("Reviewer correction", Rect=(30, 350, 110, 370))
        doc = convert("intake.pdf", pdf_bytes(draw), preview=False)
        self.assertEqual({(e["field_name"], e["field_type"], e.get("value"), e["page"])
                          for e in by_type(doc, "form_control")},
                         {("department", "Tx", "Archives", 1), ("approved", "Btn", "/Yes", 1)})
        button = next(e for e in by_type(doc, "form_control") if e["field_type"] == "Btn")
        self.assertEqual((button["control_type"], button["checked"]), ("checkbox", True))
        self.assertEqual([(e["text"], e["page"], e["level"]) for e in by_type(doc, "bookmark")],
                         [("Intake details", 1, 1), ("References", 2, 2)])
        self.assertEqual([(e["href"], e["page"]) for e in by_type(doc, "link")], [("https://example.org/manual", 2)])
        self.assertEqual([(e["text"], e["page"]) for e in by_type(doc, "annotation")], [("Reviewer correction", 2)])

    def test_nonstandard_word_main_part_bookmarks_and_checkbox_states(self):
        content = f'<w:document xmlns:w="{W}" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml"><w:body>'
        content += '<w:p><w:bookmarkStart w:id="7" w:name="Summary"/><w:r><w:t>Decisions</w:t></w:r><w:bookmarkEnd w:id="7"/></w:p>'
        for label, checked in [("Accepted", 1), ("Pending", 0)]:
            content += (f'<w:sdt><w:sdtPr><w:alias w:val="{label}"/><w14:checkbox><w14:checked w14:val="{checked}"/>'
                        '</w14:checkbox></w:sdtPr><w:sdtContent/></w:sdt>')
        blob = package({"[Content_Types].xml": "<Types/>", "_rels/.rels":
                        f'<Relationships xmlns="{PKG}"><Relationship Id="d" Type="{R}/officeDocument" Target="word/other.xml"/></Relationships>',
                        "word/other.xml": content + "</w:body></w:document>"})
        doc = convert("download", blob, preview=False)
        self.assertEqual(doc["format"], "docx")
        self.assertEqual(by_type(doc, "paragraph")[0]["text"], "Decisions")
        self.assertEqual([(e["text"], e["bookmark_id"]) for e in by_type(doc, "bookmark")], [("Summary", "7")])
        self.assertEqual([(e["text"], e["checked"]) for e in by_type(doc, "form_control")], [("Accepted", True), ("Pending", False)])

    def test_workbook_controls_hidden_rows_and_chart_sheet(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Data"
        sheet.append(["Amount", "Link"])
        sheet.append([17, "Manual"])
        sheet["B2"].hyperlink = "https://example.org/manual"
        sheet.row_dimensions[2].hidden = True
        book.defined_names.add(DefinedName("AmountRange", attr_text="Data!$A$2"))
        rule = DataValidation(type="list", formula1='"Open,Closed"')
        sheet.add_data_validation(rule)
        rule.add("C2:C9")
        sheet.conditional_formatting.add("A2:A9", FormulaRule(formula=["A2>15"]))
        chart = BarChart()
        chart.add_data(Reference(sheet, min_col=1, min_row=1, max_row=2), titles_from_data=True)
        book.create_chartsheet("Chart tab").add_chart(chart)
        doc = convert("data.xlsx", office_bytes(book), preview=False)
        self.assertEqual(by_type(doc, "defined_name")[0]["definition"], "Data!$A$2")
        link = by_type(doc, "hyperlink")[0]
        self.assertEqual((link["sheet"], link["cell"], link["href"]), ("Data", "B2", "https://example.org/manual"))
        self.assertEqual([(e["row"], e["row_hidden"]) for e in by_type(doc, "table") if e.get("row_hidden")], [("2", True)])
        validation = by_type(doc, "data_validation")[0]
        self.assertEqual((validation["range"], validation["formula1"]), ("C2:C9", '"Open,Closed"'))
        conditional = by_type(doc, "conditional_format")[0]
        self.assertEqual((conditional["range"], conditional["formulas"]), ("A2:A9", ["A2>15"]))
        self.assertEqual([(e["sheet"], e["text"]) for e in by_type(doc, "chart_reference")], [("Chart tab", "'Data'!$A$2")])

    def test_opendocument_range_and_bookmark(self):
        ns = "urn:oasis:names:tc:opendocument:xmlns:"
        xml = (f'<o:document-content xmlns:o="{ns}office:1.0" xmlns:t="{ns}text:1.0" xmlns:s="{ns}table:1.0">'
               '<o:body><o:spreadsheet><s:named-expressions><s:named-range s:name="Net" s:cell-range-address="$Data.$B$2" '
               's:base-cell-address="$Data.$A$1"/></s:named-expressions><s:table s:name="Data"><s:table-row><s:table-cell>'
               '<t:p><t:bookmark-start t:name="Here"/>Total<t:bookmark-end t:name="Here"/></t:p>'
               '</s:table-cell></s:table-row></s:table></o:spreadsheet></o:body></o:document-content>')
        doc = convert("ledger.ods", package({"content.xml": xml, "mimetype": "application/vnd.oasis.opendocument.spreadsheet"}))
        self.assertEqual([e["text"] for e in by_type(doc, "bookmark")], ["Here"])
        self.assertEqual([(e["name"], e["range"], e["base_cell"]) for e in by_type(doc, "named_range")],
                         [("Net", "$Data.$B$2", "$Data.$A$1")])

    def test_streaming_html_title_nested_headings_and_anchors(self):
        source = (b"<html><head><title>Intake archive</title></head><body><ul><li><h2 id='entry'>Entry</h2>Details</li></ul>"
                  b"<table><tr><td><h3 id='fees'>Fees</h3></td></tr></table></body></html>")
        out = io.BytesIO()
        write_document("index.html", source, out)
        doc = json.loads(out.getvalue())
        schema = Path(__file__).resolve().parents[1] / "web/schemas/aidocprep-document-v1.json"
        validate(doc, json.loads(schema.read_bytes()))
        self.assertEqual(doc["title"], "Intake archive")
        self.assertEqual([(e["level"], e["anchor"], e["text"]) for e in by_type(doc, "heading")],
                         [(2, "entry", "Entry"), (3, "fees", "Fees")])
        self.assertEqual(by_type(doc, "heading")[1]["table_column"], 0)
        self.assertEqual(by_type(doc, "table")[0]["rows"], [["Fees"]])

    def test_punctuation_xml_paths_and_fence_language(self):
        literal = b"# Keep this prefix\n\n**literal**\n"
        text = convert("notes.txt", literal)
        self.assertEqual([e["text"] for e in text["elements"]], ["# Keep this prefix", "**literal**"])
        self.assertEqual(text["format"], "txt")
        xml = convert("notes.xml", b'<r><item><![CDATA[\n# heading]]></item></r>')
        self.assertEqual(xml["elements"][0]["xml_path"], "/r[1]/item[1]")
        xml = convert("terms.xml", b'<!DOCTYPE r [<!ENTITY term "Approved">]><r><code id="7"/><item>&term;</item></r>')
        self.assertEqual([e["attributes"] for e in xml["elements"]], [{"id": "7"}, {}])
        self.assertEqual(xml["elements"][-1]["text"], "Approved")
        code = by_type(convert("recipe.md", b"```python\nprint(42)\n```"), "code")[0]
        self.assertEqual((code["language"], code["text"].rstrip()), ("python", "print(42)"))

    def test_legacy_worksheet_order_and_owned_notebook_representations(self):
        sheets = [{"name": name, "metadata": {}, "cells": [{"cell_type": "raw", "metadata": {}, "source": [value]}]}
                  for name, value in [("First", "Initial"), ("Second", "Final")]]
        doc = convert("old.ipynb", json.dumps({"nbformat": 3, "nbformat_minor": 0, "metadata": {}, "worksheets": sheets}).encode())
        self.assertEqual([(e["worksheet_index"], e["worksheet_name"], e["text"]) for e in doc["elements"]],
                         [(1, "First", "Initial"), (2, "Second", "Final")])
        self.assertTrue(all("cell_id" not in e for e in doc["elements"]))
        cell = {"cell_type": "markdown", "source": "```sh\npwd\n```", "metadata": {"tags": ["review"]},
                "attachments": {"plot.svg": {"image/svg+xml": "<svg><text>Axis A</text></svg>"}}}
        out = {"output_type": "display_data", "data": {"application/vnd.archive+json": {"count": 17}}}
        cells = [cell, {"cell_type": "code", "source": "plot()", "metadata": {}, "outputs": [out]}]
        doc = convert("saved.ipynb", json.dumps({"nbformat": 4, "cells": cells}).encode())
        self.assertEqual(by_type(doc, "code")[0]["language"], "sh")
        picture = by_type(doc, "image")[0]
        self.assertEqual((picture["tags"], picture["attachment"], picture["text"]), (["review"], "plot.svg", "Axis A"))
        record = by_type(doc, "record")[0]
        self.assertEqual((record["notebook_cell"], record["mime_type"], json.loads(record["text"])),
                         (2, "application/vnd.archive+json", {"count": 17}))

    def test_strict_presentation_preserves_hidden_slide_text_and_empty_chart(self):
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide._element.set("show", "0")
        slide.shapes.add_textbox(0, 0, Inches(4), Inches(1)).text = "Draft from source"
        chart = CategoryChartData()
        chart.categories = ["Q1"]
        chart.add_series("Totals", [17])
        slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, 0, 0, Inches(3), Inches(2), chart)
        with ZipFile(io.BytesIO(office_bytes(deck))) as src:
            parts = {n: src.read(n) for n in src.namelist()}
        root = etree.fromstring(parts["ppt/charts/chart1.xml"])
        series = root.find(".//{*}ser")
        series.getparent().remove(series)
        parts["ppt/charts/chart1.xml"] = etree.tostring(root)
        for path, payload in parts.items():
            if path.endswith((".rels", ".xml")):
                for family in ("officeDocument", "drawingml", "presentationml"):
                    payload = payload.replace(f"http://schemas.openxmlformats.org/{family}/2006/".encode(),
                                              f"http://purl.oclc.org/ooxml/{family}/".encode())
                parts[path] = payload
        doc = convert("strict.pptx", package(parts), preview=False)
        self.assertEqual(doc["status"], "complete")
        self.assertEqual(by_type(doc, "paragraph")[0]["text"], "Draft from source")
        self.assertTrue(all(e["slide_hidden"] and e["slide"] == 1 for e in doc["elements"]))
        self.assertEqual([(e["chart_type"], e["series_count"]) for e in by_type(doc, "chart")], [("barChart", 0)])
