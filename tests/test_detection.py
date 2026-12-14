import io
import shutil
import unittest
import zipfile
from unittest.mock import patch

from PIL import Image

from converter import ParseError, create_converter
from aidocprep.parsers.detect import detect


def package(**files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return output.getvalue()


def bitmap():
    image = Image.new("RGB", (2, 1), "white")
    image.putpixel((0, 0), (0, 0, 0))
    output = io.BytesIO()
    image.save(output, "BMP")
    return output.getvalue()


class DetectionTests(unittest.TestCase):
    def setUp(self):
        self.reader = create_converter(ocr="off")

    def test_headerless_wordperfect_needs_settings_and_formatted_text(self):
        settings = bytes.fromhex("c20ac2ca4aca")
        body = b"\x9dCapital account\x9c P-0004\nDebit 21.07\n"
        for prefix in (settings, bytes.fromhex("c00549094ac0"), bytes.fromhex("cb0a01f601cb")):
            self.assertEqual(detect("unknown", prefix + body), "application/vnd.wordperfect; version=4.2")
        self.assertEqual(detect("note.wpd", b"Ordinary text"), "txt")
        with patch("aidocprep.parsers.detect.detect_binary", return_value="other"):
            for data in (settings + body.replace(b"\x9c", b""), body, b"\xc2\x01\xcb" + body):
                self.assertNotEqual(detect("receipt.wpd", data), "application/vnd.wordperfect; version=4.2")
        with patch("aidocprep.parsers.legacy.shutil.which", return_value=None), self.assertRaises(ParseError) as raised:
            self.reader.convert("unknown", settings + body)
        self.assertEqual(raised.exception.code, "dependency")
        with self.assertRaises(ParseError) as raised:
            create_converter("txt").convert("note.txt", settings + body)
        self.assertEqual(raised.exception.code, "unsupported")

    @unittest.skipUnless(shutil.which("wpd2text"), "Requires libwpd")
    def test_headerless_wordperfect_keeps_visible_text_without_formatting_bytes(self):
        data = bytes.fromhex("c20ac2ca4aca") + b"\x9dCapital account\x9c P-0004\nDebit 21.07\n"
        doc = self.reader.convert("receipt.wpd", data)
        self.assertEqual((doc["status"], doc["parser"]), ("complete", "libwpd"))
        words = " ".join(el["text"] for el in doc["elements"]).split()
        self.assertEqual(words, "Capital account P-0004 Debit 21.07".split())

    def test_initials_in_text_and_delimited_data(self):
        for encoding in ("utf-8", "cp1252", "utf-16", "utf-16-le", "utf-16-be"):
            with self.subTest(encoding=encoding):
                note = "MZ café rates changed."
                doc = self.reader.convert("memo", note.encode(encoding))
                self.assertEqual((doc["format"], doc["status"], doc["warnings"]), ("txt", "complete", []))
                self.assertEqual(doc["elements"][0]["text"], note)

                source = "BM id,net\n001,-9.50\n002,1.05"
                doc = self.reader.convert("inventory.bmp", source.encode(encoding))
                self.assertEqual((doc["format"], doc["status"]), ("csv", "complete"))
                self.assertEqual(doc["warnings"], ["Detected CSV content in a file named .bmp."])
                self.assertEqual(doc["elements"][0]["rows"], [["BM id", "net"], ["001", "-9.50"], ["002", "1.05"]])

    def test_spaced_commas_in_text_paragraphs_are_not_a_table(self):
        paragraphs = ["Hi, team.", "Release A, Jan 1.", 'She said, "thanks."', "The fee is $5,500.", "Thanks, Alex."]
        for newline in ("\n", "\r\n", "\r"):
            data = (newline * 2).join(paragraphs).encode()
            for reader in (self.reader, create_converter("txt")):
                with self.subTest(newline=newline, reader=reader):
                    doc = reader.convert("message.txt", data)
                    self.assertEqual((doc["format"], doc["status"], doc["warnings"]), ("txt", "complete", []))
                    self.assertEqual([e["text"] for e in doc["elements"]], paragraphs)

    def test_delimiter_evidence_and_explicit_table_suffixes_still_win(self):
        for name, source, fmt in [
            ("rates.csv", b"item, price\n\nbook, 12", "csv"),
            ("upload", b"item, price\n\nbook, 12", "csv"),
            ("rates.txt", b"item,price\n\nbook,12", "csv"),
            ("rates.txt", b'"item", price\n\n"book", 12', "csv"),
            ("rates.txt", b"item, price\nbook, 12", "csv"),
            ("rates.txt", b"item\tprice\n\nbook\t12", "tsv"),
            ("rates.tsv", b"item\tprice\n\nbook\t12", "tsv"),
        ]:
            with self.subTest(name=name, source=source):
                doc = self.reader.convert(name, source)
                self.assertEqual(doc["format"], fmt)
                self.assertEqual(doc["elements"][0]["rows"][-1][1].strip(), "12")

    def test_ambiguous_csv_preserves_decimal_comma_amounts_and_reports_the_choice(self):
        rows = [["2026-12-14", "123,45", "USD"], ["2026-12-15", "-1.033,20", "EUR"]]
        for newline in ("\n", "\r\n", "\r"):
            for repeat in (1, 250):  # The sample can end inside a record.
                with self.subTest(newline=newline, repeat=repeat):
                    data = newline.join(";".join(row) for row in rows * repeat)
                    doc = self.reader.convert("payments.csv", data.encode())
                    self.assertEqual(doc["status"], "complete")
                    table = doc["elements"][0]
                    self.assertEqual((table["delimiter"], table["rows"]), (";", rows * repeat))
                    self.assertIn("Ambiguous CSV delimiter", doc["warnings"][0])
                    self.assertIn("sep=;", doc["warnings"][0])

    def test_ambiguous_csv_can_be_overridden_without_changing_quoted_or_tsv_cells(self):
        for name, data, sep, first in (
            ("a.csv", b"sep=,\nA;123,45;USD\nB;33,20;EUR", ",", ["A;123", "45;USD"]),
            ("a.csv", b"sep=;\nA;123,45;USD\nB;33,20;EUR", ";", ["A", "123,45", "USD"]),
            ("a.csv", b'A,"123;45",USD\nB,"33;20",EUR', ",", ["A", "123;45", "USD"]),
            ("a.csv", b'A;"123,45";USD\nB;"33,20";EUR', ";", ["A", "123,45", "USD"]),
            ("a.csv", b"ID;Total;Unit\nA;123,45;USD\nB;33,20;EUR", ";", ["ID", "Total", "Unit"]),
            ("a.tsv", b"A;123,45\tUSD\nB;33,20\tEUR", "\t", ["A;123,45", "USD"]),
        ):
            with self.subTest(data=data):
                doc = self.reader.convert(name, data)
                table = doc["elements"][0]
                self.assertEqual((table["delimiter"], table["rows"][0]), (sep, first))
                self.assertEqual(doc["warnings"], [])
        doc = self.reader.convert("regions.csv", b"A,B;C\nD,E;F")
        self.assertEqual(doc["elements"][0]["rows"], [["A", "B;C"], ["D", "E;F"]])
        self.assertIn("Ambiguous CSV delimiter", doc["warnings"][0])

    def test_competing_delimiter_does_not_disguise_an_unterminated_quote(self):
        doc = self.reader.convert("notes.csv", b'A;B,C\nX;Y,"unclosed')
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["elements"][0]["rows"], [["A;B", "C"]])
        self.assertIn("line 2", doc["warnings"][0])

    def test_even_cell_counts_do_not_override_quotes_in_ragged_csv(self):
        for data, sep, rows in (
            (b'ID,Date;Period,Total\n01,"Jan;Feb"', ",", [["ID", "Date;Period", "Total"], ["01", "Jan;Feb"]]),
            (b'Item;Total,EUR\n28;"123,45";Tax', ";", [["Item", "Total,EUR"], ["28", "123,45", "Tax"]]),
        ):
            with self.subTest(data=data):
                doc = self.reader.convert("rates.csv", data)
                table = doc["elements"][0]
                self.assertEqual((table["delimiter"], table["rows"]), (sep, rows))
                self.assertIn("different cell counts", doc["warnings"][0])

    def test_bracketed_text_and_table_cells_do_not_require_json(self):
        for name, data, expected in (
            ("notes.txt", b"[2026-12-14 09:00:00] received 001", "[2026-12-14 09:00:00] received 001"),
            ("activity.log", b'[123] First event', "[123] First event"),
            ("events.tsv", b"[001]\tTotal\n[002]\t300", [["[001]", "Total"], ["[002]", "300"]]),
            ("events.csv", b"[1],Total\n[2],300", [["[1]", "Total"], ["[2]", "300"]]),
        ):
            with self.subTest(name=name):
                doc = self.reader.convert(name, data)
                self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
                self.assertEqual(doc["elements"][0].get("rows", doc["elements"][0]["text"]), expected)

    def test_json_and_json_lines_still_override_ambiguous_text_suffixes(self):
        for name in ("notes.txt", "items.csv", "items.tsv"):
            with self.subTest(name=name):
                self.assertEqual(detect(name, b'[\n{"item": "001"},\n{"item": "002"}\n]'), "json")
                self.assertEqual(detect(name, b'[1]\n[2]\n'), "jsonl")
        with self.assertRaises(ParseError) as caught:
            self.reader.convert("broken.json", b"[001]\tTotal")
        self.assertEqual((caught.exception.code, caught.exception.fmt), ("damaged", "json"))

    def test_renamed_and_truncated_bitmaps(self):
        bmp = bitmap()
        for data in (bmp, bmp[:6] + b"TEST" + bmp[10:]):
            with self.subTest(reserved=data[6:10]):
                doc = self.reader.convert("report.csv", data)
                self.assertEqual(doc["format"], "bmp")
                self.assertIn("Detected BMP content in a file named .csv.", doc["warnings"])
                self.assertEqual(doc["elements"][0]["pixel_size"], [2, 1])
                with self.assertRaises(ParseError) as caught:
                    self.reader.convert("report", data[:18])
                self.assertEqual((caught.exception.code, caught.exception.fmt), ("damaged", "bmp"))

    def test_binary_inputs_never_fall_back_to_text(self):
        for data, code in ((b"MZ", "unsupported"), (b"MZ\x90", "unsupported"),
                           (b"MZ\0", "unsupported"), (b"MZ\x90\0" + bytes(128), "unsupported"),
                           (b"PK\x03\x04", "damaged"), (b"%PDF-1.5", "damaged"),
                           (b"\x89PNG\r\n\x1a\n", "damaged")):
            with self.subTest(prefix=data[:8]), self.assertRaises(ParseError) as caught:
                self.reader.convert("note.txt", data)
            self.assertEqual(caught.exception.code, code)

    def test_plain_headings_and_renamed_message(self):
        for name in ("notes.txt", "notes"):
            for separator in ("\n", "\n\n"):
                with self.subTest(name=name, separator=separator):
                    memo = "From: Inventory\nSubject: Backlog" + separator + "Pending review"
                    doc = self.reader.convert(name, memo.encode())
                    self.assertEqual((doc["format"], doc["status"], doc["warnings"]), ("txt", "complete", []))
                    self.assertEqual("\n\n".join(e["text"] for e in doc["elements"]), memo)

        message = b"From: stock@example.org\r\nSubject: Inventory\r\n backlog\r\n\r\nPending review"
        doc = self.reader.convert("notes.txt", message)
        self.assertEqual((doc["format"], doc["status"]), ("eml", "complete"))
        self.assertEqual(doc["warnings"], ["Detected EML content in a file named .txt."])
        self.assertEqual(doc["elements"][0]["headers"]["Subject"], "Inventory backlog")
        self.assertEqual(doc["elements"][1]["text"], "Pending review")

        for encoding in ("utf-16", "utf-16-le", "utf-16-be"):
            with self.subTest(encoding=encoding):
                note = message.decode().encode(encoding)
                doc = self.reader.convert("notes", note)
                self.assertEqual((doc["format"], doc["status"]), ("txt", "complete"))
                self.assertEqual("\r\n\r\n".join(e["text"] for e in doc["elements"]), message.decode())

    def test_markdown_alignment_row_distinguishes_pipe_tables(self):
        for data in (b"| Item | Refund |\n|---|---:|\n| A10 | 40 |",
                     b"Item | Refund\n:--- | :---:\nA10 | 40"):
            with self.subTest(data=data):
                doc = self.reader.convert("upload", data)
                self.assertEqual((doc["format"], doc["status"], doc["warnings"]), ("md", "complete", []))
                self.assertEqual(doc["elements"][0]["rows"], [["Item", "Refund"], ["A10", "40"]])

        for name, row in (("upload", "A10|40"), ("upload", "---|40"), ("upload", "- | -"), ("data.csv", "---|---:")):
            with self.subTest(name=name, row=row):
                doc = self.reader.convert(name, f"Item|Refund\n{row}".encode())
                self.assertEqual(doc["format"], "csv")
                self.assertEqual(doc["elements"][0]["rows"], [["Item", "Refund"], row.split("|")])

    def test_json_lines_preserve_records_and_line_numbers(self):
        for newline in ("\n", "\r\n", "\r"):
            with self.subTest(newline=newline):
                records = ['{"id":"001","net":-1.40}', '{"id":"002","net":1.04}']
                doc = self.reader.convert("upload", (newline * 2).join(records).encode())
                self.assertEqual((doc["format"], doc["status"], doc["warnings"]), ("jsonl", "complete", []))
                self.assertEqual([(e["line"], e["text"]) for e in doc["elements"]],
                                 [(1, records[0]), (3, records[1])])

    def test_json_lines_bad_bytes_do_not_recode_the_other_records(self):
        first = '  {"name":"Café"}'
        last = '{"amount":"€50","note":"日本"}\t'
        for newline in (b"\n", b"\r\n", b"\r"):
            for bad in (b"bad\xed", b'{"key":"\x81"}', b'{"key":"\xff"}', b'{"key":"\x01"}'):
                with self.subTest(newline=newline, bad=bad):
                    data = newline.join((first.encode(), bad, b"", last.encode()))
                    doc = self.reader.convert("records.ndjson", data)
                    self.assertEqual((doc["format"], doc["status"]), ("jsonl", "partial"))
                    self.assertEqual(doc["warnings"], ["Skipped invalid JSON on source line 2."])
                    self.assertEqual([(e["line"], e["text"]) for e in doc["elements"]], [(1, first), (4, last)])
        # Encoding evidence can follow the damaged line, or be an explicit BOM.
        for data in (b'{"bad":"\xff"}\n' + last.encode(), b'\xef\xbb\xbf{"bad":"\xed"}\n{}'):
            doc = self.reader.convert("bad.jsonl", data)
            self.assertEqual(doc["status"], "partial")
            self.assertEqual([(e["line"], e["text"]) for e in doc["elements"]],
                             [(2, data.split(b"\n")[1].decode())])
        doc = self.reader.convert("upload", b'{}\n[]\ninvalid\x81\n' + last.encode())
        self.assertEqual((doc["format"], doc["status"]), ("jsonl", "partial"))
        self.assertEqual(doc["elements"][-1]["text"], last)

    def test_json_lines_preserve_consistent_legacy_encodings(self):
        lines = ['{"name":"Café"}', '{"value":"€50"}']
        for codec in ("utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "utf-32", "cp1252"):
            with self.subTest(codec=codec):
                result = self.reader.convert("events.jsonl", "\r\n".join(lines).encode(codec))
                self.assertEqual(result["status"], "complete")
                self.assertEqual([e["text"] for e in result["elements"]], lines)

    def test_markup_shaped_fields_and_invalid_json_lines(self):
        for tag in ("<available>", "<p>", "<status/>"):
            for fmt, sep in (("tsv", "\t"), ("csv", ",")):
                rows = [[tag, "qty"], ["<true>", "3"], ["<false>", "8"]]
                with self.subTest(tag=tag, fmt=fmt):
                    body = "\r\n".join(sep.join(row) for row in rows).encode()
                    doc = self.reader.convert("values." + fmt, body)
                    self.assertEqual((doc["format"], doc["status"]), (fmt, "complete"))
                    self.assertEqual(doc["elements"][0]["rows"], rows)
        for prefix in ("<missing>", "<!doctype html><html><body>error</body></html>"):
            with self.subTest(prefix=prefix):
                data = (prefix + '\n{"id":"001"}\n{"id":"002"}').encode()
                doc = self.reader.convert("records.jsonl", data)
                self.assertEqual((doc["format"], doc["status"]), ("jsonl", "partial"))
                self.assertEqual(doc["warnings"], ["Skipped invalid JSON on source line 1."])
                self.assertEqual([e["line"] for e in doc["elements"]], [2, 3])

    def test_complete_markup_still_wins_over_misleading_suffixes(self):
        for name in ("entries.ndjson", "entries.tsv", "entries.csv"):
            with self.subTest(name=name):
                self.assertEqual(detect(name, b'<orders>\n{"id":1}\n</orders>'), "xml")
                self.assertEqual(detect(name, b'<html>\n{"id":1}\n</html>'), "html")
                self.assertEqual(detect(name, b"<root>\t1\n<value/>\t2</root>"), "xml")

    def test_disabled_formats_cannot_be_read_as_plain_text(self):
        reader = create_converter("txt")
        for fmt, data in (("bmp", bitmap()), ("csv", b"BM item,count\nA,1"),
                          ("md", b"Item|Cost\n---|---\nA|1"), ("jsonl", b'{"x":1}\n{"x":2}')):
            with self.subTest(fmt=fmt), self.assertRaises(ParseError) as caught:
                reader.convert("notes.txt", data)
            self.assertEqual((caught.exception.code, caught.exception.fmt), ("unsupported", fmt))

    def test_zip_children_retain_formats_paths_and_limits(self):
        nested = package(memo="MZ beyond the depth limit")
        for _ in range(3):
            nested = package(child=nested)
        data = package(**{"data.bmp": "BM id,count\nA,1", "deep": nested,
                          "disabled": bitmap(), "memo": "MZ notes"})
        doc = create_converter(["zip", "txt", "csv"]).convert("batch", data)
        self.assertEqual((doc["format"], doc["status"]), ("zip", "partial"))
        self.assertEqual([(e["id"], e["source_path"], e["source_format"], e["text"]) for e in doc["elements"]],
                         [("e1", ["data.bmp"], "csv", "BM id | count\nA | 1"),
                          ("e2", ["memo"], "txt", "MZ notes")])
        self.assertIn("data.bmp: Detected CSV content in a file named .bmp.", doc["warnings"])
        self.assertTrue(any("disabled (unsupported)" in w for w in doc["warnings"]))
        self.assertTrue(any("memo (limit)" in w for w in doc["warnings"]))
