"""The streaming writer must preserve the single-table v1 representation."""

import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from aidocprep import ParseError, create_converter, saved_elements, write_document, write_markdown
from aidocprep.cli import main
from aidocprep.converter import _row_batches
from aidocprep.parsers.common import StreamedRows


class DelimitedStreamTests(unittest.TestCase):
    def compare(self, name, data, **kwargs):
        converter = create_converter(profile="tables", preview=False, **kwargs)
        expected = converter.convert(name, data)
        elements = expected.pop("elements")
        sample, output = [], io.BytesIO()
        meta, count = converter.write_document(name, data, output, preview_elements=sample)
        self.assertEqual((meta, count), (expected, 1))
        self.assertEqual(list(saved_elements(output, expected_meta=meta)), elements)

        def encode(value):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()

        prefix = b'{"elements":[\n' + encode(elements[0])
        self.assertEqual(output.getvalue(), prefix + b"\n]," + encode(meta)[1:])
        self.assertEqual(sample, elements if len(prefix) <= 256 * 1024 else [])
        return expected, elements[0]

    def test_record_boundaries_and_recovery_match_v1_bytes(self):
        for name, record, ending in [
            ("data.csv", '"one\r\ntwo","a""b,\u2028c",\v\n', 'end,2,"unfinished'),
            ("data.csv", 'x,"y" ,1\r', 'last,"valid",2'),
            ("data.tsv", 'a\t"தமிழ்\t𝄞"\tb\r\n', "last\tshort"),
            ("data.csv", 'a,b,c\n\n', 'last,"bad"x'),
        ]:
            with self.subTest(name=name, record=record):
                self.compare(name, (record * 11000 + ending).encode())

    def test_mixed_endings_and_wide_fields_preserve_physical_error_line(self):
        original = csv.field_size_limit()
        data = (b'sep=;\r\nkey;value\r\n' + b'1;two\n' * 12000 +
                b'2;"' + b'A' * 170000 + b'""\r' + b'B' * 160000 + b'"\r\n3;"bad')
        meta, element = self.compare("wide.csv", data)
        self.assertEqual(meta["status"], "partial")
        self.assertIn("line 12005", meta["warnings"][-1])
        self.assertEqual(len(element["rows"]), 12002)
        self.assertEqual(csv.field_size_limit(), original)

    def test_explicit_legacy_encoding_and_complete_preview(self):
        data = ("sep=;\n" + "見本" * 18000 + "|10").encode("shift-jis")
        meta, element = self.compare("export.psv", data, encoding="shift-jis", delimiter="|")
        self.assertIn("selected delimiter", meta["warnings"][0])
        self.assertEqual(element["rows"][0][-1], "10")

    def test_no_content_stays_empty_but_delimiters_retain_empty_fields(self):
        with self.assertRaises(ParseError) as raised:
            write_document("spaces.csv", b"   \n" * 20000, io.BytesIO())
        self.assertEqual(raised.exception.code, "no_content")
        self.compare("empty-fields.csv", b",\n" * 33000)

    def test_large_csv_streams_validated_prefix_in_bounded_batches(self):
        data = b"a,b,c,d,e\n" * 100000 + b'last,"unfinished'
        tables, sample = [], []
        with patch("aidocprep.parsers.textual.table", side_effect=AssertionError("materialized table")):
            meta, count = write_document("rows.csv", data, io.BytesIO(),
                                         preview_elements=sample, _render_tables=tables)
        self.assertEqual((meta["status"], count, sample), ("partial", 1, []))
        rows = tables[0]["rows"]
        self.assertIsInstance(rows, StreamedRows)
        self.assertEqual(len(rows), 100000)
        self.assertEqual(sum(len(batch) for batch in _row_batches(rows)), len(rows))
        self.assertLessEqual(max(len(batch) for batch in _row_batches(rows)), 2048)

    def test_cli_renders_without_reloading_large_json_line(self):
        data = b'id,description\n' + b'1,"<&|text>"\n' * 6000 + b'last,END'
        document, markdown = io.BytesIO(), io.BytesIO()
        meta, _ = write_document("input.csv", data, document)
        write_markdown(document, meta, markdown)
        html = create_converter().convert("input.csv", data)["document_html"].encode()
        with TemporaryDirectory() as work:
            source = Path(work) / "input.csv"
            source.write_bytes(data)
            for fmt, expected in [("html", html), ("md", markdown.getvalue())]:
                with (
                    self.subTest(fmt=fmt),
                    patch("aidocprep.cli.saved_elements", side_effect=AssertionError),
                    patch("aidocprep.cli.write_markdown", side_effect=AssertionError),
                ):
                    target = source.with_suffix("." + fmt)
                    self.assertEqual(main(["convert", str(source), "-o", str(target), "--format", fmt]), 0)
                    self.assertEqual(target.read_bytes(), expected)
