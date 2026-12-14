"""Repeated context across the compact row elements emitted by XLSX and ODS."""

import io
import json
import unittest
from email.message import EmailMessage
from xml.sax.saxutils import escape
from zipfile import ZipFile

from openpyxl import Workbook

from aidocprep import CitationResolver, cite_chunk, convert, iter_chunks
from aidocprep.tokenizer import load_tokenizer


def xlsx_bytes(sheets):
    stream = io.BytesIO()
    book = Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    book.save(stream)
    book.close()
    return stream.getvalue()


def xlsx(sheets):
    return convert("ledger.xlsx", xlsx_bytes(sheets), preview=False)


def ods_bytes(rows, *, repeat_second=1):
    stream = io.BytesIO()
    body = []
    for index, row in enumerate(rows):
        repeat = repeat_second if index == 1 else 1
        body.append(f'<table:table-row table:number-rows-repeated="{repeat}">')
        for cell in row:
            body.append(f"<table:table-cell><text:p>{escape(cell)}</text:p></table:table-cell>")
        body.append("</table:table-row>")
    xml = """<office:document-content
        xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
        xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
        xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">
        <office:body><office:spreadsheet><table:table table:name="Ledger">
        """ + "".join(body) + """
        </table:table></office:spreadsheet></office:body></office:document-content>"""
    with ZipFile(stream, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        archive.writestr("content.xml", xml)
    return stream.getvalue()


def ods(rows, *, repeat_second=1):
    return convert("ledger.ods", ods_bytes(rows, repeat_second=repeat_second), preview=False)


class WorksheetHeaders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.encoder = load_tokenizer()
        except RuntimeError as exc:
            raise unittest.SkipTest(str(exc)) from exc

    def verified(self, doc, *, limit=13, overlap=0, **options):
        self.assertEqual(doc["status"], "complete")
        chunks = list(iter_chunks(doc, limit=limit, overlap=overlap, **options))
        self.assertTrue(chunks)
        recovered = {}
        resolver = CitationResolver(doc)
        for chunk in chunks:
            self.assertEqual(chunk["token_count"], len(self.encoder.encode_ordinary(chunk["text"])))
            self.assertLessEqual(chunk["token_count"], limit)
            citations = cite_chunk(doc, chunk, include_context=True)
            self.assertEqual(citations, resolver.cite(chunk, include_context=True))
            self.assertTrue(any(c["role"] == "content" for c in citations))
            for citation in citations:
                if citation["role"] == "content":
                    key = citation["element_id"]
                    recovered[key] = recovered.get(key, "") + citation["quote"]
        self.assertEqual(recovered, {e["id"]: e["text"] for e in doc["elements"] if e["text"]})
        return chunks

    def test_both_readers_keep_the_original_header_and_physical_coordinates(self):
        rows = [["Product", "Amount"], *[[f"Item{i}", str(10 * i)] for i in range(1, 7)]]
        for doc in (xlsx({"Ledger": rows}), ods(rows)):
            for mode in ("first", "auto", "none"):
                with self.subTest(reader=doc["format"], mode=mode):
                    chunks = self.verified(doc, table_headers=mode)
                    self.assertGreater(len(chunks), 1)
                    for chunk in chunks[1:]:
                        if mode == "none":
                            self.assertNotIn("Product", chunk["text"])
                            continue
                        self.assertTrue(chunk["text"].startswith("Product | Amount\n"))
                        first = chunk["spans"][0]
                        self.assertEqual((first["role"], first["element_id"], first["sheet"],
                                          first["row"], first["cells"]),
                                         ("context", "e1", "Ledger", "1", ["A1", "B1"]))

    def test_numeric_transactions_need_explicit_first(self):
        rows = [[str(1000 + i), str(i * 10)] for i in range(8)]
        doc = xlsx({"Ledger": rows})
        plain = self.verified(doc, table_headers="none")
        self.assertEqual(self.verified(doc, table_headers="auto"), plain)
        forced = self.verified(doc, table_headers="first")
        self.assertEqual(forced[1]["spans"][0]["role"], "context")
        self.assertEqual(forced[1]["spans"][0]["cells"], ["A1", "B1"])
        doc["elements"][0]["cell_structure"] = [{"row": 0, "column": 0, "header": True}]
        marked = self.verified(doc, table_headers="auto")
        self.assertEqual(marked[1]["spans"][0]["cells"], ["A1", "B1"])
        self.assertEqual(marked[1]["spans"][0]["role"], "context")

    def test_currency_amounts_are_data_in_delimited_and_worksheet_rows(self):
        for form in ("USD {i}0.00", "({i}0,50 EUR)", " inr -{i}0.00 ", "−¥{i}0",
                     "SEK {i}0.00", "({i}0,50 KWD)", "−KRW {i}0"):
            rows = [[f"INV-{i:02d}", form.format(i=i)] for i in range(1, 5)]
            data = "\n".join(f'{invoice},"{amount}"' for invoice, amount in rows).encode()
            for doc in (convert("ledger.csv", data, preview=False), xlsx({"Ledger": rows}), ods(rows)):
                with self.subTest(reader=doc["format"], form=form):
                    options = dict(limit=23 if form.startswith(("USD", "SEK")) else 30)
                    chunks = self.verified(doc, **options)
                    self.assertGreater(len(chunks), 1)
                    self.assertEqual(chunks, self.verified(doc, table_headers="none", **options))
                    self.assertEqual(sum("INV-01" in c["text"] for c in chunks), 1)
                    forced = self.verified(doc, table_headers="first", **options)
                    self.assertEqual(forced[1]["spans"][0]["role"], "context")
            labelled = convert("ledger.csv", b"Invoice,Amount (USD)\n" + data, preview=False)
            chunks = self.verified(labelled, limit=30)
            self.assertTrue(all(c["text"].startswith("Invoice | Amount (USD)") for c in chunks))

    def test_three_letter_amount_codes_do_not_hide_quantity_headings(self):
        for heading in ("Qty 2026", "QTY 2026"):
            rows = [["Item", heading], *[[f"SKU-{i}", str(i * 10)] for i in range(6)]]
            doc = xlsx({"Ledger": rows})
            chunks = self.verified(doc, limit=18)
            self.assertGreater(len(chunks), 1)
            self.assertEqual(chunks, self.verified(doc, limit=18, table_headers="first"))

    def test_nested_worksheets_keep_headers_with_duplicate_paths(self):
        rows = [["Product", "Amount"], *[[f"Item{i}", str(10 * i)] for i in range(1, 7)]]

        def package(offset):
            # The second workbook starts on the very next physical row. A
            # shared path, sheet name and contiguous row numbers are ambiguous.
            buf = io.BytesIO()
            with ZipFile(buf, "w") as nested:
                nested.writestr("ledger.xlsx", xlsx_bytes({"Ledger": [[]] * offset + rows}))
            return buf.getvalue()

        stream = io.BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("bundle.zip", package(0))
            with self.assertWarns(UserWarning):
                archive.writestr("bundle.zip", package(len(rows)))
        email = EmailMessage()
        attachment = ods_bytes(rows)
        for _ in range(2):
            email.add_attachment(attachment, maintype="application", subtype="octet-stream",
                                 filename="ledger.ods")
        for name, data, path in (("export.zip", stream.getvalue(), ["bundle.zip", "ledger.xlsx"]),
                                 ("export.eml", email.as_bytes(), ["ledger.ods"])):
            with self.subTest(source=name):
                doc = convert(name, data, preview=False)
                restored = json.loads(json.dumps(doc))
                self.assertEqual(len(restored["elements"]), 2 * len(rows))
                by_entry = {}
                for element in restored["elements"]:
                    self.assertEqual(element["source_path"], path)
                    by_entry.setdefault(element["source_entry"], []).append(element["id"])
                self.assertEqual([len(ids) for ids in by_entry.values()], [len(rows)] * 2)
                for mode in ("first", "auto"):
                    repeated = set()
                    for chunk in self.verified(restored, table_headers=mode):
                        quotes = cite_chunk(restored, chunk, include_context=True)
                        header = quotes[0]
                        entry = header["source_entry"]
                        self.assertEqual({quote["source_entry"] for quote in quotes}, {entry})
                        self.assertEqual(header["element_id"], by_entry[entry][0])
                        self.assertEqual(header["quote"], "Product | Amount")
                        if header["role"] == "context":
                            repeated.add(entry)
                    self.assertEqual(repeated, set(by_entry))

                # Prior v1 exports lack member IDs. Keep their original
                # element boundaries even when identical paths are adjacent.
                for element in restored["elements"]:
                    del element["source_entry"]
                self.assertEqual(len(self.verified(restored, limit=512)), 2 * len(rows))

    def test_row_gap_and_sheet_change_reset_context_and_overlap(self):
        values = [[f"Item{i}", str(i)] for i in range(6)]
        doc = xlsx({
            "West": [["A", "B"], *values, [], ["C", "D"], *values],
            "East": [["E", "F"], *values],
        })
        chunks = self.verified(doc, table_headers="first", overlap=3)
        headers = set()
        for chunk in chunks:
            spans = chunk["spans"]
            self.assertEqual(len({s["sheet"] for s in spans}), 1)
            source = spans[-1]
            expected = "9" if source["sheet"] == "West" and int(source["row"]) >= 9 else "1"
            self.assertEqual(spans[0]["row"], expected)
            headers.add((source["sheet"], expected))
        self.assertEqual(headers, {("West", "1"), ("West", "9"), ("East", "1")})

    def test_explicit_table_change_splits_adjacent_rows(self):
        rows = [["Key", "Value"], ["a", "b"], ["Code", "Count"], ["c", "d"]]
        doc = xlsx({"Ledger": rows})
        for index, element in enumerate(doc["elements"]):
            element["table_ref"] = "A1:B2" if index < 2 else "A3:B4"
        chunks = self.verified(doc, limit=60, overlap=10, table_headers="first")
        self.assertEqual([chunk["text"] for chunk in chunks],
                         ["Key | Value\na | b", "Code | Count\nc | d"])

    def test_repeated_ods_rows_continue_using_the_same_header(self):
        doc = ods([["Key", "Cost"], ["a", "1"], ["b", "2"], ["c", "3"]], repeat_second=10)
        chunks = self.verified(doc, limit=9, table_headers="first")
        self.assertEqual(chunks[-1]["spans"][-1]["row"], "13")
        self.assertEqual(chunks[-1]["spans"][0]["cells"], ["A1", "B1"])

    def test_sparse_cells_fragments_and_tight_budgets(self):
        doc = xlsx({"Ledger": [[], [None, "ID", None, "Memo"],
                               [None, "018", None, "Repeat this long phrase. " * 5]]})
        for strategy in ("balanced", "paragraph", "sentence"):
            with self.subTest(strategy=strategy):
                chunks = self.verified(doc, table_headers="first", strategy=strategy,
                                       limit=14, overlap=2)
                self.assertGreater(len(chunks), 2)
                for chunk in chunks[1:]:
                    self.assertEqual(chunk["spans"][0]["cells"], ["B2", "D2"])
                    self.assertEqual(chunk["spans"][0]["role"], "context")
                    self.assertEqual(chunk["spans"][-1]["row"], "3")
                tight = self.verified(doc, table_headers="first", strategy=strategy, limit=2, overlap=1)
                self.assertFalse(any(s["role"] == "context" for c in tight for s in c["spans"]))
