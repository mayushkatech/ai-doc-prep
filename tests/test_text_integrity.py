import codecs
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from aidocprep import ParseError, cli, convert, create_converter, write_document


class TextIntegrity(unittest.TestCase):
    def test_malformed_utf8_bom_is_never_redecoded(self):
        for name, fmt, prefix in (
            ("names.csv", "csv", "name,qty\nMüller,1\nAna"),
            ("notes.txt", "txt", "Rupee ₹ and euro €\n" + "x" * 8192),
            ("rows.tsv", "tsv", "id\tnote\n001\t" + "a" * 70000),
        ):
            data = prefix.encode("utf-8-sig") + b"\xff"
            for reader in (convert, lambda n, d: write_document(n, d, io.BytesIO())):
                with self.subTest(name=name, reader=reader), self.assertRaises(ParseError) as caught:
                    reader(name, data)
                self.assertEqual((caught.exception.code, caught.exception.fmt), ("damaged", fmt))
                self.assertIn(f"byte offset {len(data) - 1} ", str(caught.exception))
                self.assertNotIn(prefix, str(caught.exception))

    def test_cli_bad_utf8_does_not_publish_a_corrupt_export(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source, dest = root / "data.csv", root / "result.json"
        source.write_bytes("name,qty\nMüller,1\nAna".encode("utf-8-sig") + b"\xff,2\n")
        err = io.StringIO()
        with redirect_stderr(err):
            code = cli.main(["convert", str(source), "-o", str(dest)])
        self.assertEqual(code, 1)
        self.assertIn("byte offset 25 ", err.getvalue())
        self.assertFalse(dest.exists())

    def test_mixed_encoding_without_a_marker_warns_and_keeps_legacy_bytes(self):
        for name, data in (
            ("names.csv", "name,qty\nMüller,1\nAna".encode() + b"\xff,2\n"),
            # The valid UTF-8 sequence starts just before a block boundary.
            ("memo.txt", b"\xff" + b"x" * 65534 + "€".encode()),
        ):
            with self.subTest(name=name):
                doc = convert(name, data, preview=False)
                self.assertEqual(doc["status"], "partial")
                self.assertEqual(len(doc["warnings"]), 1)
                self.assertIn(f"byte offset {data.index(255)} ", doc["warnings"][0])
                self.assertIn("Windows-1252", doc["warnings"][0])
                stream = io.BytesIO()
                write_document(name, data, stream)
                self.assertEqual(json.loads(stream.getvalue()), doc)
                explicit = create_converter(encoding="windows-1252").convert(name, data)
                self.assertEqual((explicit["status"], explicit["warnings"]), ("complete", []))
                self.assertEqual(doc["elements"][0]["text"], explicit["elements"][0]["text"])

    def test_genuine_legacy_and_marked_utf8_inputs_do_not_warn(self):
        for codec in ("cp1252", "utf-8-sig"):
            with self.subTest(codec=codec):
                data = "name,amount\nMüller,€12\nCafé,£24\n".encode(codec)
                doc = convert("orders.csv", data)
                self.assertEqual((doc["status"], doc["warnings"]), ("complete", []))
                self.assertEqual(doc["elements"][0]["rows"],
                                 [["name", "amount"], ["Müller", "€12"], ["Café", "£24"]])

    def test_json_lines_keep_recovery_with_invalid_marked_utf8(self):
        data = codecs.BOM_UTF8 + b'{"n":1}\n{"n":2}\n{"bad":"\xff"}\n{"n":4}'
        for name in ("records.ndjson", "upload"):
            with self.subTest(name=name):
                doc = convert(name, data)
                self.assertEqual((doc["format"], doc["status"]), ("jsonl", "partial"))
                self.assertEqual([e["line"] for e in doc["elements"]], [1, 2, 4])
                self.assertEqual(doc["warnings"], ["Skipped invalid JSON on source line 3."])

    def test_numeric_markdown_links_do_not_force_json(self):
        for name in ("notes.md", "report.markdown"):
            with self.subTest(name=name):
                doc = convert(name, b"[2026 report](report.pdf)\n\n# Terms\nPayment due May 1.")
                self.assertEqual((doc["format"], doc["status"], doc["warnings"]), ("md", "complete", []))
                self.assertEqual(doc["elements"][0]["runs"], [{"text": "2026 report", "href": "report.pdf"}])
                self.assertEqual(doc["elements"][1]["type"], "heading")
                self.assertEqual(doc["elements"][2]["text"], "Payment due May 1.")
                ref = convert(name, b"[1]: https://example.org\n\nSee [terms][1].")
                self.assertEqual(ref["format"], "md")
                self.assertEqual(ref["elements"][0]["runs"][1], {"text": "terms", "href": "https://example.org"})
                self.assertEqual(convert(name, b'[1,2]')["format"], "json")
                self.assertEqual(convert(name, b'[1]\n[2]\n')["format"], "jsonl")
