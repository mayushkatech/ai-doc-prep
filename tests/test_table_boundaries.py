"""Check source boundaries before table values reach exports or citations."""

import io
import tracemalloc
import unittest
from email.message import EmailMessage

from aidocprep import cite_chunk, convert, create_converter, iter_chunks, saved_elements, write_document
from aidocprep.parsers.common import Report
from aidocprep.parsers.textual import _csv_delimiter
from aidocprep.tokenizer import load_tokenizer


class HtmlTableBoundaries(unittest.TestCase):
    def test_html_email_and_citations_preserve_separate_quantities(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        html = ("<table><tr><th>Invoice</th><th>Qty</th></tr>"
                "<tr><td>INV-10</td><td><div>3</div><div>4</div></td></tr></table>")
        mail = EmailMessage()
        mail["Subject"] = "Invoice"
        mail.set_content("Qty 3, 4")
        mail.add_alternative(html, subtype="html")
        for name, data in (("table.html", html.encode()), ("table.eml", mail.as_bytes())):
            with self.subTest(name=name):
                doc = convert(name, data)
                table, = [el for el in doc["elements"] if el["type"] == "table"]
                self.assertEqual(table["rows"][1], ["INV-10", "3 4"])
                quotes = [q["quote"] for chunk in iter_chunks(doc) for q in cite_chunk(doc, chunk)]
                self.assertIn("INV-10 | 3 4", quotes)

    def test_formatted_blocks_keep_boundaries_without_splitting_inline_runs(self):
        html = b"""<table><tr>
            <td>A<section><b>3</b><i>4</i></section>B</td>
            <td><div>3</div><div>3</div></td>
            <td><span>1</span><span>0</span><br>9</td>
            <td><div style="display:inline">3</div><span>4</span></td>
            <td>1<span style="display:block">2</span>3</td>
            </tr></table>"""
        table, = convert("formatted.html", html)["elements"]
        self.assertEqual(table["rows"], [["A 34 B", "3 3", "10\n9", "34", "1 2 3"]])
        cell, = table["formatted_cells"]
        self.assertEqual("".join(r["text"] for r in cell["runs"]), "A 34 B")
        self.assertEqual([(r["text"], r["marks"]) for r in cell["runs"] if "marks" in r],
                         [("3", ["bold"]), ("4", ["italic"])])


class PipeTableBoundaries(unittest.TestCase):
    def check_export(self, data, expected, status="complete"):
        doc = convert("contacts.psv", data, preview=False)
        self.assertEqual(doc["status"], status)
        table, = doc["elements"]
        self.assertEqual(table["delimiter"], "|")
        self.assertEqual(table["rows"], expected)
        stream = io.BytesIO()
        meta, count = write_document("contacts.psv", data, stream)
        self.assertEqual(count, 1)
        self.assertEqual(meta["status"], status)
        self.assertEqual(meta["warnings"], doc["warnings"])
        self.assertEqual(list(saved_elements(stream)), [table])
        return doc["warnings"]

    def test_psv_ragged_and_unfinished_records_keep_pipe_columns(self):
        header = b"ID|Last, First|Note\n"
        first = b"001|Doe, Jane|Hello\n"
        expected = [["ID", "Last, First", "Note"], ["001", "Doe, Jane", "Hello"]]
        records = header + first + b"002|Smith, Alex\n003|Bon, Rob|Hi\n"
        warnings = self.check_export(records, expected + [["002", "Smith, Alex"], ["003", "Bon, Rob", "Hi"]])
        self.assertTrue(any("different cell counts" in message for message in warnings))
        self.check_export(header + b"002|Smith, Alex", [expected[0], ["002", "Smith, Alex"]])
        damaged = header + first + b'002|Smith, Alex|"unfinished'
        warnings = self.check_export(damaged, expected, "partial")
        self.assertTrue(any("line 3" in message for message in warnings))
        override = create_converter(delimiter=",")
        for reader, data in ((override, records), (create_converter(), b"sep=,\n" + records)):
            self.assertEqual(reader.convert("people.psv", data)["elements"][0]["delimiter"], ",")

    def test_psv_oversized_first_record_preserves_names_and_quoted_fields(self):
        wide = "A" * 70000
        note = 'a,"b"\r\n' * 10000
        for raw, expected in [
            (f"1|Doe, Jane|{wide}", ["1", "Doe, Jane", wide]),
            (f"{wide}|Doe, Jane|end", [wide, "Doe, Jane", "end"]),
            ("1|Doe, Jane|" + "a,b," * 20000, ["1", "Doe, Jane", "a,b," * 20000]),
            ('1|Doe, Jane|"' + note.replace('"', '""') + '"', ["1", "Doe, Jane", note]),
        ]:
            data = (raw + "\r\n2|Bon, Rob|done\r\n").encode()
            self.check_export(data, [expected, ["2", "Bon, Rob", "done"]])
        # Actual CSVs still win on header and quote evidence.
        for raw in (f"Name,Note\nA,{wide}|B\n", f'ID,Info|Extra\nA,"{wide}|B"\n'):
            grid, = convert("people.psv", raw.encode())["elements"]
            self.assertEqual(grid["rows"][1], ["A", wide + "|B"])
        for sep, other in (("|", ","), (",", "|")):
            body = ("a" + other + "b" + other) * 20000
            raw = f'"{body}"{sep}done\n2{sep}ok\n'
            grid, = convert("people.psv", raw.encode())["elements"]
            self.assertEqual(grid["rows"], [[body, "done"], ["2", "ok"]])

    def test_wide_psv_probe_does_not_copy_the_record(self):
        text = "1|Doe, Jane|" + "A" * 3_000_000 + "\n2|Bon, Rob|done\n"
        tracing = tracemalloc.is_tracing()
        if not tracing:
            tracemalloc.start()
        try:
            baseline = tracemalloc.get_traced_memory()[1]
            self.assertEqual(_csv_delimiter(text, Report(), psv=True), "|")
            self.assertLess(tracemalloc.get_traced_memory()[1] - baseline, 2 * 1024 * 1024)
        finally:
            if not tracing:
                tracemalloc.stop()
