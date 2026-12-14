"""Reader presets and strict top-level text options."""

import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr
from pathlib import Path

from aidocprep import ParseError, cli, create_converter


class ProfileTests(unittest.TestCase):
    def test_presets_are_isolated_allowlists(self):
        expected = {
            "text": {"csv", "tsv", "json", "jsonl", "txt"},
            "tables": {"csv", "tsv", "xlsx", "ods"},
            "lean": {"csv", "tsv", "json", "jsonl", "txt", "xml", "docx"},
        }
        for profile, formats in expected.items():
            self.assertEqual(set(create_converter(profile=profile).registry.entries), formats)
        reader = create_converter(profile="tables")
        with self.assertRaisesRegex(ParseError, "No enabled parser"):
            reader.convert("data.csv", b'{"tax":2}')
        self.assertEqual(create_converter().convert("note.txt", b"note")["format"], "txt")

    def test_explicit_overrides_win_and_streaming_matches(self):
        raw = "sep=;\r\nitem|total\r\nÇay|12,50".encode("windows-1254")
        reader = create_converter(profile="tables", encoding="windows-1254", delimiter="|", preview=False)
        doc = reader.convert("bill.csv", raw)
        table = doc["elements"][0]
        self.assertEqual(table["rows"], [["item", "total"], ["Çay", "12,50"]])
        self.assertEqual((table["encoding"], table["delimiter"]), ("cp1254", "|"))
        self.assertIn("sep=", doc["warnings"][0])
        out = io.BytesIO()
        reader.write_document("bill.csv", raw, out)
        self.assertEqual(json.loads(out.getvalue()), doc)
        self.assertEqual(create_converter().convert("bill.csv", raw)["elements"][0]["delimiter"], ";")

    def test_encoding_applies_during_detection_and_content_decoding(self):
        reader = create_converter(profile="text", encoding="shift-jis")
        for name, text in (("note.txt", "明細"), ("rows.ndjson", '{"key":"明細"}'), ("", "明細")):
            with self.subTest(name=name):
                self.assertEqual(reader.convert(name, text.encode("shift_jis"))["elements"][0]["text"], text)
        utf = create_converter(encoding="utf-16-be", delimiter=",")
        table = utf.convert("file.tsv", "金額,合計\n一,二".encode("utf-16-be"))["elements"][0]
        self.assertEqual(table["rows"], [["金額", "合計"], ["一", "二"]])

    def test_tag_shaped_first_cell_uses_the_selected_separator(self):
        for name, separator in (("rows.csv", None), ("rows.csv", "\t"),
                                ("rows.tsv", "|"), ("rows.tsv", ";"), ("rows.tsv", ",")):
            with self.subTest(name=name, separator=separator):
                sep = separator or "\t"
                raw = f"<order>{sep}amount\nA100{sep}20".encode()
                reader = create_converter(profile="tables", delimiter=separator)
                doc = reader.convert(name, raw)
                self.assertEqual(doc["format"], name[-3:])
                self.assertEqual(doc["elements"][0]["rows"], [["<order>", "amount"], ["A100", "20"]])

    def test_selected_separator_does_not_override_markup_wrapping_rows(self):
        reader = create_converter(profile="tables", delimiter="|")
        for expected, raw in (("xml", b"<order>|amount\nA100|20</order>"),
                              ("html", b"<html>|amount\nA100|20</html>")):
            with self.subTest(expected=expected), self.assertRaises(ParseError) as result:
                reader.convert("rows.tsv", raw)
            self.assertEqual(result.exception.fmt, expected)

    def test_invalid_bytes_and_options_do_not_silently_fall_back(self):
        for options in ({"profile": "bad"}, {"profile": "lean", "formats": ["txt"]},
                        {"delimiter": "\n"}, {"delimiter": ""}, {"encoding": "hex"},
                        {"encoding": "unicode_escape"}, {"encoding": "invalid"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                create_converter(**options)
        with self.assertRaisesRegex(ParseError, "Cannot decode input as utf-8"):
            create_converter(encoding="utf8").convert("data.csv", b"private,\xff")
        with self.assertRaises(ParseError):
            create_converter(encoding="latin-1").convert("bad.txt", b"first\x00second")

    def test_nested_sources_keep_their_own_settings(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("values.csv", "café,2".encode("utf8"))
        doc = create_converter(encoding="cp1252", delimiter="|").convert("notes.zip", buf.getvalue())
        self.assertEqual(doc["elements"][0]["rows"], [["café", "2"]])

    def test_cli_aliases_cache_invalidation_and_invalid_usage(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source, dest = root / "data", root / "out"
        source.mkdir()
        (source / "rows.csv").write_bytes("café|1,2".encode("cp1252"))

        def run(*extra, code=0):
            err = io.StringIO()
            with redirect_stderr(err):
                rc = cli.main(["batch", str(source), "-o", str(dest), "--incremental", *extra])
            self.assertEqual(rc, code, err.getvalue())
            return err.getvalue()

        args = ["--profile", "tables", "--encoding", "windows-1252"]
        run(*args, "--delimiter", "pipe")
        self.assertIn("1 reused", run(*args, "--delimiter", "|"))
        self.assertIn("1 written", run(*args, "--delimiter", "comma"))
        table = json.loads((dest / "rows.csv.json").read_bytes())["elements"][0]
        self.assertEqual(table["rows"], [["café|1", "2"]])
        self.assertIn("1 written", run("--encoding", "latin-1", "--delimiter", ","))
        for option in ("--encoding", "--delimiter", "--profile"):
            self.assertIn("usage:", run(option, "bogus", code=2))
