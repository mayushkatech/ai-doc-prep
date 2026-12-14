"""Regression cases for CSV amounts in ledgers with optional fields."""

import unittest

from aidocprep import convert, create_converter


class DelimiterRecoveryTests(unittest.TestCase):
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
