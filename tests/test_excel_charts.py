"""Chart fallbacks use only bounded local ranges and stored worksheet values."""
import io
import json
import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import xlsxwriter
from bs4 import BeautifulSoup
from jsonschema import validate
from lxml import etree
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.worksheet.hyperlink import Hyperlink
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from test_formats import office_bytes, package

from converter import convert, write_document
from aidocprep.parsers.office import worksheet_nodes

ROWS = [["Month", "Revenue"], ["January", 100], ["February", 200]]
EXPECTED = [["Category", "Revenue"], ["January", "100"], ["February", "200"]]


def insert_chart(view, source, anchor="D2"):
    chart = BarChart()
    chart.add_data(Reference(source, min_col=2, min_row=1, max_row=source.max_row), titles_from_data=True)
    chart.set_categories(Reference(source, min_col=1, min_row=2, max_row=source.max_row))
    if anchor:
        chart.anchor = anchor
    view.add_chart(chart)


def uncached(rows=ROWS):
    book = Workbook()
    sheet = book.active
    sheet.title = "Accounts"
    for row in rows:
        sheet.append(row)
    insert_chart(sheet, sheet)
    return office_bytes(book)


def cached():
    stream = io.BytesIO()
    with xlsxwriter.Workbook(stream) as book:
        sheet = book.add_worksheet("Accounts")
        for row, values in enumerate(ROWS):
            sheet.write_row(row, 0, values)
        chart = book.add_chart({"type": "column"})
        chart.add_series({"name": "=Accounts!$B$1", "categories": "=Accounts!$A$2:$A$3",
                          "values": "=Accounts!$B$2:$B$3"})
        sheet.insert_chart("D2", chart)
    return stream.getvalue()


def parts_of(data):
    with ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def edit_chart(data, *, remove_caches=False, part="xl/charts/chart1.xml", **references):
    parts = parts_of(data)
    root = etree.fromstring(parts[part])
    if remove_caches:
        for kind in ("strCache", "numCache"):
            for cache in root.findall(".//{*}" + kind):
                cache.getparent().remove(cache)
    for key, value in references.items():
        root.find(f".//{{*}}ser/{{*}}{key}//{{*}}f").text = value
    parts[part] = etree.tostring(root)
    return package(parts)


def series(doc):
    return [e for e in doc["elements"] if e.get("part") == "chart_series"]


def refs(doc):
    return {e["axis"]: e["text"] for e in doc["elements"] if e["type"] == "chart_reference"}


def colliding_titles():
    book = Workbook()
    view = book.active
    view.title = "View"
    for title, value, anchor in (("Straße", 100, "D2"), ("Strasse", 200, "D12")):
        sheet = book.create_sheet(title)
        sheet.append(["Product", f"Net {title}"])
        sheet.append([f"Pen {title}", value])
        sheet.append([f"Tape {title}", value + 1])
        insert_chart(view, sheet, anchor)
    insert_chart(book["Straße"], book["Straße"])
    return edit_chart(office_bytes(book), part="xl/charts/chart3.xml", tx="B1", cat="A2:A3", val="B2:B3")


class ExcelCharts(unittest.TestCase):
    def test_only_consumed_ambiguous_or_missing_link_targets_are_partial(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Links"
        sheet.append(["Report", "Here", "Other"])
        url = "https://example.invalid/remote.xlsx"
        sheet["A1"].hyperlink = Hyperlink(ref="A1", target=url, location="Tab!A1")
        sheet["B1"].hyperlink = Hyperlink(ref="B1", location="Tab!A1")
        sheet["C1"].hyperlink = "https://example.invalid/sibling"
        book.create_sheet("Tab")["A1"] = "After"
        parts = parts_of(office_bytes(book))
        path = "xl/worksheets/_rels/sheet1.xml.rels"
        for mode in ("normal", "identical", "missing", "conflicting", "unused"):
            with self.subTest(mode=mode):
                rels = etree.fromstring(parts[path])
                remote = next(r for r in rels if r.get("Target") == url)
                rid = remote.get("Id")
                if mode == "missing":
                    rels.remove(remote)
                elif mode == "identical":
                    rels.append(deepcopy(remote))
                elif mode in {"conflicting", "unused"}:
                    other = deepcopy(remote)
                    if mode == "unused":
                        other.set("Id", "unused")
                    rels.append(deepcopy(other))
                    other.set("Target", "https://example.invalid/conflict.xlsx")
                    rels.append(other)
                    rels.append(deepcopy(remote))
                data = package({**parts, path: etree.tostring(rels)})
                doc = convert("links.xlsx", data)
                stream = io.BytesIO()
                write_document("links.xlsx", data, stream)
                saved = json.loads(stream.getvalue())
                self.assertEqual(saved["elements"], doc["elements"])
                self.assertEqual(saved["warnings"], doc["warnings"])
                self.assertEqual(doc["elements"][0]["rows"], [["Report", "Here", "Other"]])
                self.assertEqual(doc["elements"][-1]["text"], "After")
                expected = [("B1", "#Tab!A1"), ("C1", "https://example.invalid/sibling")]
                if mode in {"missing", "conflicting"}:
                    self.assertEqual(doc["status"], "partial")
                    warning, = doc["warnings"]
                    for detail in ("hyperlink", mode, "Links!A1", rid):
                        self.assertIn(detail, warning)
                else:
                    self.assertEqual(doc["status"], "complete", doc["warnings"])
                    self.assertEqual(doc["warnings"], [])
                    expected.insert(0, ("A1", url + "#Tab!A1"))
                links = [(e["cell"], e["href"]) for e in doc["elements"] if e["type"] == "hyperlink"]
                self.assertEqual(links, expected)

    def convert_and_check_export(self, source):
        doc = convert("owners.xlsx", source)
        stream = io.BytesIO()
        write_document("owners.xlsx", source, stream)
        self.assertEqual(json.loads(stream.getvalue())["elements"], doc["elements"])
        first = series(doc)[0]
        html = BeautifulSoup(doc["document_html"], "html.parser")
        table = html.select_one(f'table[data-cell="{first["cell"]}"]')
        self.assertEqual([[c.text for c in tr.select("td")] for tr in table.select("tr")], first["rows"])
        return doc

    def test_missing_or_ambiguous_worksheet_cannot_redirect_chart_ranges(self):
        source = colliding_titles()
        for fault in ("missing relationship", "external", "empty target", "duplicate relationship",
                      "duplicate declaration ID", "missing name", "duplicate name", "deleted declaration"):
            with self.subTest(fault=fault):
                parts = parts_of(source)
                book = etree.fromstring(parts["xl/workbook.xml"])
                sheets = book.find("{*}sheets")
                path = "xl/_rels/workbook.xml.rels"
                rels = etree.fromstring(parts[path])
                first = next(r for r in rels if r.get("Target").endswith("/sheet2.xml"))
                if fault == "missing relationship":
                    rels.remove(first)
                elif fault == "external":
                    first.set("TargetMode", "External")
                elif fault == "empty target":
                    del first.attrib["Target"]
                elif fault == "duplicate relationship":
                    duplicate = deepcopy(next(r for r in rels if r.get("Target").endswith("/sheet3.xml")))
                    duplicate.set("Id", first.get("Id"))
                    rels.append(duplicate)
                elif fault == "duplicate declaration ID":
                    sheets.append(deepcopy(sheets[1]))
                    sheets[-1].set("name", "Other")
                elif fault == "missing name":
                    del sheets[1].attrib["name"]
                elif fault == "duplicate name":
                    sheets[2].set("name", "Straße")
                else:
                    sheets.remove(sheets[1])
                parts[path] = etree.tostring(rels)
                parts["xl/workbook.xml"] = etree.tostring(book)
                doc = self.convert_and_check_export(package(parts))
                self.assertEqual(doc["status"], "partial")
                self.assertEqual(series(doc)[0]["rows"], [["Category", "Value"]])
                self.assertEqual({e["axis"] for e in doc["elements"] if e["type"] == "chart_reference"
                                  and e.get("sheet") == "View" and e["cell"] == "D2"}, {"tx", "cat", "val"})
                self.assertTrue(any("Chart series" in w and "Straße" in w for w in doc["warnings"]))
                if fault != "duplicate name":
                    self.assertEqual(series(doc)[1]["rows"][1], ["Pen Strasse", "200"])
                    self.assertTrue(any(e.get("sheet") == "Strasse" and e.get("row") == "3" for e in doc["elements"]))
                if fault == "missing name":
                    self.assertTrue(any("missing worksheet owner" in w for w in doc["warnings"]))

    def test_chart_sheet_still_reserves_its_declared_name(self):
        book = Workbook()
        source = book.create_sheet("Strasse")
        for row in ROWS:
            source.append(row)
        insert_chart(book.active, source)
        insert_chart(book.create_chartsheet("Straße"), source, anchor=None)
        for title in ("Straße", "STRASSE"):
            with self.subTest(title=title):
                data = edit_chart(office_bytes(book), tx=f"'{title}'!B1", cat=f"'{title}'!A2:A3", val=f"'{title}'!B2:B3")
                doc = self.convert_and_check_export(data)
                self.assertEqual(doc["status"], "partial")
                first, second = series(doc)
                self.assertEqual(first["rows"], [["Category", "Value"]])
                self.assertEqual(second["rows"], EXPECTED)

    def test_omitted_row_number_uses_explicit_cell_rows_or_sequential_positions(self):
        for mode in ("sparse", "mixed", "implicit"):
            with self.subTest(mode=mode):
                parts = parts_of(uncached())
                path = "xl/worksheets/sheet1.xml"
                sheet = etree.fromstring(parts[path])
                rows = sheet.find("{*}sheetData")
                if mode == "implicit":
                    for row in rows:
                        del row.attrib["r"]
                        for cell in row:
                            del cell.attrib["r"]
                else:
                    rows.remove(rows[1])
                    del rows[1].attrib["r"]
                    if mode == "mixed":
                        del rows[1][0].attrib["r"]
                parts[path] = etree.tostring(sheet)
                doc = self.convert_and_check_export(package(parts))
                self.assertEqual(doc["status"], "complete", doc["warnings"])
                february, = [e for e in doc["elements"] if e.get("row") == "3"]
                self.assertEqual([c["cell"] for c in february["cells"]], ["A3", "B3"])
                expected = EXPECTED if mode == "implicit" else [EXPECTED[0], ["", ""], EXPECTED[2]]
                self.assertEqual(series(doc)[0]["rows"], expected)

    def test_conflicting_and_duplicate_cells_leave_an_explicit_gap(self):
        for mode in ("conflicting", "duplicate cell", "duplicate last row"):
            with self.subTest(mode=mode):
                parts = parts_of(uncached())
                path = "xl/worksheets/sheet1.xml"
                sheet = etree.fromstring(parts[path])
                rows = sheet.find("{*}sheetData")
                if mode == "conflicting":
                    rows[1][1].set("r", "B8")
                elif mode == "duplicate cell":
                    rows[1].append(deepcopy(rows[1][1]))
                    rows[1][-1].find("{*}v").text = "999"
                else:
                    rows.append(deepcopy(rows[2]))
                    rows[-1][1].find("{*}v").text = "999"
                parts[path] = etree.tostring(sheet)
                doc = self.convert_and_check_export(package(parts))
                self.assertEqual(doc["status"], "partial")
                self.assertTrue(any("Chart series" in w and mode.split()[0] in w for w in doc["warnings"]))
                values = [row[1] for row in series(doc)[0]["rows"][1:]]
                self.assertEqual(values, ["100", ""] if mode == "duplicate last row" else ["", "200"])

    def test_exact_and_unqualified_owners_win_over_colliding_casefolds(self):
        source = colliding_titles()
        stream = io.BytesIO()
        write_document("owners.xlsx", source, stream)
        doc = json.loads(stream.getvalue())
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        first = [["Category", "Net Straße"], ["Pen Straße", "100"], ["Tape Straße", "101"]]
        second = [["Category", "Net Strasse"], ["Pen Strasse", "200"], ["Tape Strasse", "201"]]
        self.assertEqual([(s["sheet"], s["cell"], s["rows"]) for s in series(doc)],
                         [("View", "D2", first), ("View", "D12", second), ("Straße", "D2", first)])
        self.assertEqual(series(doc), series(convert("owners.xlsx", source)))

    def test_ambiguous_case_insensitive_reference_retains_formula_and_stays_unresolved(self):
        source = colliding_titles()
        for key, formula in (("tx", "STRASSE!B1"), ("cat", "'STRASSE'!A2:A3"), ("val", "strasse!B2:B3")):
            with self.subTest(axis=key):
                doc = convert("ambiguous.xlsx", edit_chart(source, **{key: formula}))
                self.assertEqual(doc["status"], "partial")
                self.assertTrue(any("ambiguous worksheet" in w and formula in w for w in doc["warnings"]))
                chart, sibling, local = series(doc)
                observed = {"tx": chart["series_name"], "cat": chart["rows"][1][0], "val": chart["rows"][1][1]}
                self.assertEqual(observed[key], "")
                self.assertEqual(sibling["rows"][1], ["Pen Strasse", "200"])
                self.assertEqual(local["rows"][1], ["Pen Straße", "100"])
                self.assertTrue(any(e["text"] == formula and e.get("axis") == key for e in doc["elements"]))

    def test_producer_parity_and_shared_strings(self):
        for label, source in (("XlsxWriter", cached()), ("openpyxl", uncached()),
                              ("shared strings", edit_chart(cached(), remove_caches=True))):
            with self.subTest(producer=label):
                doc = convert("report.xlsx", source)
                self.assertEqual(doc["status"], "complete", doc["warnings"])
                chart, = series(doc)
                self.assertEqual((chart["sheet"], chart["cell"], chart["series_name"]), ("Accounts", "D2", "Revenue"))
                self.assertEqual(chart["rows"], EXPECTED)
                self.assertEqual(chart["point_indices"], [0, 1])
                self.assertTrue(chart["axis_references"]["val"].endswith("!$B$2:$B$3"))
                self.assertTrue(chart["series_name_ref"].replace("$", "").endswith("!B1"))
                self.assertEqual(refs(doc), {} if label == "XlsxWriter" else chart["axis_references"])
                html = BeautifulSoup(doc["document_html"], "html.parser")
                table = html.select_one('table[data-cell="D2"]')
                self.assertEqual([[c.text for c in r.select("td")] for r in table.select("tr")], EXPECTED)

    def test_forward_sheet_quoted_apostrophe_gaps_sign_zero_and_single_selective_pass(self):
        book = Workbook()
        view = book.active
        view.title = "View"
        data = book.create_sheet("Owner's sheet")
        book.create_sheet("Other")["A1"] = "Untouched"
        for row in [("Week", "Refund"), ("Tue", -15.67), (None, None), ("Thu", 0), ("Fri", 10)]:
            data.append(row)
        insert_chart(view, data, "E7")
        insert_chart(view, data, "H15")
        with patch("aidocprep.parsers.office.worksheet_nodes", wraps=worksheet_nodes) as read:
            stream = io.BytesIO()
            write_document("forward.xlsx", office_bytes(book), stream)
        doc = json.loads(stream.getvalue())
        validate(doc, json.loads((Path(__file__).parents[1] / "web/schemas/aidocprep-document-v1.json").read_bytes()))
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        self.assertEqual(Counter(c.args[1] for c in read.call_args_list),
                         {f"xl/worksheets/sheet{n}.xml": count for n, count in enumerate([1, 2, 1], 1)})
        self.assertEqual([e["cell"] for e in series(doc)], ["E7", "H15"])
        for chart in series(doc):
            self.assertEqual(chart["sheet"], "View")
            self.assertEqual(chart["point_indices"], [0, 1, 2, 3])
            self.assertEqual(chart["rows"], [["Category", "Refund"], ["Tue", "-15.67"], ["", ""],
                                              ["Thu", "0"], ["Fri", "10"]])
        self.assertEqual(doc["elements"][-1]["text"], "Untouched")

    def test_formula_result_is_used_verbatim_or_reported_missing(self):
        source = uncached([ROWS[0], ["January", "=1+2"], ["February", "=10+1"], ["March", 0]])
        parts = parts_of(source)
        path = "xl/worksheets/sheet1.xml"
        sheet = etree.fromstring(parts[path])
        sheet.find('.//{*}c[@r="B2"]/{*}v').text = "42.50"
        parts[path] = etree.tostring(sheet)
        doc = convert("formulas.xlsx", package(parts))
        self.assertEqual(doc["status"], "partial")
        self.assertTrue(any("uncached formula" in w and "B3" in w and "Accounts" in w for w in doc["warnings"]))
        self.assertEqual(series(doc)[0]["rows"][1:], [["January", "42.50"], ["February", ""], ["March", "0"]])
        self.assertEqual(refs(doc)["val"], "'Accounts'!$B$2:$B$4")
        self.assertTrue(any(c.get("formula") == "10+1" for e in doc["elements"] for c in e.get("cells", [])))

    def test_horizontal_and_unqualified_references_on_own_sheet(self):
        rows = [["Month", "Revenue"], ["January", None, "February"], [100, None, 200]]
        doc = convert("local.xlsx", edit_chart(uncached(rows), tx="b1", cat="A2:$C2", val="ACCOUNTS!$A3:C$3"))
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        self.assertEqual(series(doc)[0]["rows"], [EXPECTED[0], EXPECTED[1], ["", ""], EXPECTED[2]])

    def test_unsupported_values_keep_references_and_other_columns(self):
        source = uncached()
        cases = {"Missing!B2:B3": "unavailable", "Accounts!A2:B3": "one-dimensional",
                 "Accounts!B2:B1048576": "exceeds", "Accounts!XFE2:XFE3": "bounds",
                 "'[Remote.xlsx]Sales'!B2:B3": "external", "OFFSET(Accounts!B2,0,0,2)": "dynamic",
                 "INDIRECT(A1)": "dynamic", "Accounts!D2:D3": "no stored values"}
        for formula, reason in cases.items():
            with self.subTest(formula=formula), patch("socket.create_connection", side_effect=AssertionError):
                doc = convert("input.xlsx", edit_chart(source, val=formula))
                self.assertEqual(doc["status"], "partial")
                self.assertEqual(refs(doc)["val"], formula)
                self.assertTrue(any(reason in w and "chart1.xml" in w for w in doc["warnings"]), doc["warnings"])
                self.assertEqual(series(doc)[0]["rows"][1:], [["January", ""], ["February", ""]])

    def test_unresolved_name_retains_reference_and_uses_default_header(self):
        doc = convert("missing.xlsx", edit_chart(uncached(), tx="Missing!B1"))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(refs(doc)["tx"], "Missing!B1")
        self.assertEqual(series(doc)[0]["series_name_ref"], "Missing!B1")
        self.assertEqual(series(doc)[0]["rows"], [["Category", "Value"], *EXPECTED[1:]])

    def test_aggregate_budget_includes_each_axis_and_keeps_other_data(self):
        with patch("aidocprep.parsers.excel_charts.MAX_POINTS", 3):
            doc = convert("limited.xlsx", uncached())
        self.assertEqual(doc["status"], "partial")
        self.assertTrue(any("workbook chart point limit" in w for w in doc["warnings"]))
        self.assertEqual(series(doc)[0]["rows"], [EXPECTED[0], ["January", ""], ["February", ""]])
        self.assertEqual(refs(doc)["val"], "'Accounts'!$B$2:$B$3")

    def test_existing_caches_win_and_ordinary_workbooks_skip_pass(self):
        parts = parts_of(cached())
        path = "xl/worksheets/sheet1.xml"
        parts[path] = parts[path].replace(b"<v>100</v>", b"<v>888</v>")
        plain = Workbook()
        plain.active["A1"] = "Simple"
        with patch("aidocprep.parsers.office.workbook_chart_data", side_effect=AssertionError):
            ordinary = convert("plain.xlsx", office_bytes(plain))
            doc = convert("cached.xlsx", package(parts))
        self.assertEqual(ordinary["status"], "complete")
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        self.assertIn("888", doc["elements"][1]["text"])
        self.assertEqual(series(doc)[0]["rows"], EXPECTED)

    def test_chart_sheet_recovers_data_but_powerpoint_never_reads_worksheets(self):
        book = Workbook()
        data = book.active
        for row in ROWS:
            data.append(row)
        insert_chart(book.create_chartsheet("Chart tab"), data, anchor=None)
        doc = convert("chartsheet.xlsx", office_bytes(book))
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        chart, = series(doc)
        self.assertEqual((chart["sheet"], chart["rows"]), ("Chart tab", EXPECTED))

        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        source = CategoryChartData()
        source.categories = ["January", "February"]
        source.add_series("Revenue", [100, 200])
        slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, 0, 0, Inches(4), Inches(3), source)
        original = office_bytes(deck)
        stripped = edit_chart(original, remove_caches=True, part="ppt/charts/chart1.xml")
        with patch("aidocprep.parsers.office.workbook_chart_data", side_effect=AssertionError):
            self.assertEqual(series(convert("cached.pptx", original))[0]["rows"], EXPECTED)
            missing = convert("missing.pptx", stripped)
        self.assertEqual(missing["status"], "partial")
        self.assertEqual(set(refs(missing)), {"cat", "val"})
