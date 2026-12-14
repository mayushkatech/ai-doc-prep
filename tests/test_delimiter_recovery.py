"""Regression cases for delimited exports with competing hints or ragged records."""

import csv
import io
import tracemalloc
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from aidocprep import convert, create_converter, saved_elements, write_document
from aidocprep.parsers.common import Report, delimiter
from aidocprep.parsers.textual import _csv_delimiter, padded_quoted_fields


class DelimiterRecoveryTests(unittest.TestCase):
    def test_ragged_delimiter_probe_and_malformed_records_use_bounded_memory(self):
        # Allocate inputs before measuring. A full list of lines would use
        # over 10 MiB, even before opening the first row in the CSV reader.
        ragged = "ID,Amount\n" + "A,9\nABC\n" * 100_000
        broken = 'A,"9"\n' * 50_000 + 'B,"' + 'x' * 150_000
        tracing = tracemalloc.is_tracing()
        if not tracing:
            tracemalloc.start()
        try:
            baseline = tracemalloc.get_traced_memory()[1]
            self.assertEqual(_csv_delimiter(ragged, Report()), ",")
            self.assertIs(padded_quoted_fields(broken, ","), broken)
            self.assertLess(tracemalloc.get_traced_memory()[1] - baseline, 2 * 1024 * 1024)
        finally:
            if not tracing:
                tracemalloc.stop()

    def test_first_nonempty_record_preserves_blank_cells_and_wide_fields(self):
        # Blank lines can extend beyond the sniffing sample.
        with patch("csv.Sniffer.sniff", side_effect=csv.Error):
            self.assertEqual(delimiter(" \r\n" * 5000 + "\t\tA,B\rnext;row"), "\t")
            self.assertEqual(delimiter(" \u2028" + "X" * 9000 + "|count\nA,1"), "|")
            self.assertEqual(delimiter(" \t\r\n" * 1024, ";"), ";")
        self.assertEqual(padded_quoted_fields('A, "one\n""two""" \nB,"3"', ","),
                         'A,"one\n""two"""\nB,"3"')

    def test_psv_prefers_pipes_only_for_ambiguous_exports(self):
        data = b"001|Doe, Jane|12.50\n002|Smith, Alex|35.00\n"
        expected = [["001", "Doe, Jane", "12.50"], ["002", "Smith, Alex", "35.00"]]
        reader = create_converter()
        for name in ("contacts.psv", "contacts.PsV"):
            with self.subTest(name=name):
                doc = reader.convert(name, data)
                self.assertEqual(doc["format"], "csv")
                self.assertEqual(doc["elements"][0]["rows"], expected)
                self.assertIn("Ambiguous CSV delimiter. Used '|'", doc["warnings"][0])
        self.assertEqual(reader.convert("contacts.csv", data)["elements"][0]["delimiter"], ",")
        for raw in (b"ID,Name\nA,Foo|Bar\n", b'ID,Name|Note\nA,"Foo|Bar"\n'):
            table = reader.convert("contacts.psv", raw)["elements"][0]
            self.assertEqual(table["rows"][1], ["A", "Foo|Bar"])
        self.assertEqual(reader.convert("contacts.psv", b"sep=,\n" + data)["elements"][0]["delimiter"], ",")
        explicit = create_converter(delimiter=",").convert("contacts.psv", b"sep=|\n" + data)
        self.assertEqual(explicit["elements"][0]["delimiter"], ",")
        self.assertIn("selected delimiter", explicit["warnings"][0])

    def test_psv_hint_is_local_to_each_attachment_and_stream(self):
        data = b"ID|Last, First\n001|Smith, Jane\n002|Garcia, Luis\n"
        buf = io.BytesIO()
        with ZipFile(buf, "w") as archive:
            archive.writestr("people/list.psv", data)
            archive.writestr("people/list.csv", data)
        entries = convert("lists.zip", buf.getvalue())["elements"]
        self.assertEqual({e["source_path"][0]: e["delimiter"] for e in entries},
                         {"people/list.psv": "|", "people/list.csv": ","})
        output = io.BytesIO()
        write_document("list.PSV", data * 1500, output)
        table = next(saved_elements(output))
        self.assertEqual(table["rows"][-1], ["002", "Garcia, Luis"])
        self.assertEqual(len(table["rows"]), 4500)

    def test_optional_comment_does_not_split_decimal_comma_amounts(self):
        first = [["ID", "Amount", "Comment"], ["A", "3,50", "hello"], ["B", "4,50"],
                 ["C", "7,50", "world"]]
        for sep in (";", "|", "\t"):
            for count in (22, 23, 24, 1000):
                with self.subTest(separator=sep, count=count):
                    expected = first + [["D", "4,00", "text"]] * (count - len(first))
                    data = "".join(sep.join(row) + "\n" for row in expected).encode()
                    doc = convert("ledger.csv", data, preview=False)
                    self.assertEqual(doc["status"], "complete")
                    table = doc["elements"][0]
                    self.assertEqual(table["delimiter"], sep)
                    self.assertEqual(table["rows"], expected)
                    self.assertTrue(any("different cell counts" in w for w in doc["warnings"]))

    def test_headerless_ragged_ledger_preserves_signs_and_grouped_amounts(self):
        records = [["A", "-1.234,00", "credit"], ["B", "+10,50"], ["C", "2 001,99", "debit"]]
        for rows in (records, [records[1], records[0], records[2]]):
            data = "\r\n".join(";".join(row) for row in rows).encode()
            doc = convert("amounts.csv", data, preview=False)
            self.assertEqual(doc["elements"][0]["rows"], rows)
            self.assertIn("Ambiguous CSV delimiter", doc["warnings"][0])
            self.assertIn("different cell counts", doc["warnings"][1])

    def test_explicit_comma_overrides_amount_inference(self):
        data = b"A;3,50;hello\nB;4,50\nC;7,50;world"
        for reader, raw in ((create_converter(), b"sep=,\n" + data), (create_converter(delimiter=","), data)):
            doc = reader.convert("fields.csv", raw)
            expected = [["A;3", "50;hello"], ["B;4", "50"], ["C;7", "50;world"]]
            self.assertEqual(doc["elements"][0]["rows"], expected)
            self.assertEqual(doc["warnings"], [])

    def test_quoted_fields_and_isolated_decimal_lookalikes_keep_the_comma_separator(self):
        quoted = b'ID,Text,Note\nA,"ref;3,50;fees",x\nB,"ref;4,50"\nC,"ref;7,50;fees",y'
        doc = convert("items.csv", quoted, preview=False)
        self.assertEqual(doc["elements"][0]["rows"][1:3], [["A", "ref;3,50;fees", "x"], ["B", "ref;4,50"]])
        # A single pair of numeric fragments is weak evidence against a consistent CSV.
        data = b"tag;name,value;unit\nA;3,50;fees\nB,other"
        doc = convert("items.csv", data, preview=False)
        self.assertEqual(doc["elements"][0]["rows"][1], ["A;3", "50;fees"])
        self.assertEqual(doc["warnings"], [])

    def test_real_comma_header_wins_over_repeated_semicolons_in_cell_values(self):
        data = b"ID,Amount\nA;3,50;text\nB;4,50;note\nC;7,50;world"
        doc = convert("ledger.csv", data, preview=False)
        self.assertEqual(doc["elements"][0]["rows"][1], ["A;3", "50;text"])
        self.assertEqual(doc["warnings"], [])

    def test_damaged_final_comment_does_not_turn_amounts_into_complete_comma_csv(self):
        data = (b"ID;Amount;Comment\nA;3,50;hello\nB;4,50\nC;7,50;world\n"
                + b"D;4,00;text\n" * 20 + b'E;4,50;"unfinished')
        doc = convert("ledger.csv", data, preview=False)
        self.assertEqual(doc["status"], "partial")
        rows = doc["elements"][0]["rows"]
        self.assertEqual(len(rows), 24)
        self.assertEqual(rows[-1], ["D", "4,00", "text"])
        self.assertTrue(any("line 25" in warning for warning in doc["warnings"]))
