"""Exercise the SDK/HTTP comparison without requiring a Docker daemon."""

import json
import tempfile
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import aidocprep
import app
from quality import lean_parity as parity


class QuietHandler(app.Handler):
    def log_message(self, *_):
        pass


class LeanParity(unittest.TestCase):
    def test_xml_markdown_must_associate_the_right_attributes_and_values(self):
        with self.assertRaisesRegex(ValueError, "unexpected SDK Markdown"):
            parity.sdk_exports(aidocprep, "parts.xml", b'<order><part qty="4">Bolt</part></order>', {
                "expected_markdown": ['`/order[1]/part[1] qty="1"` Bolt']})

    def test_failure_from_another_format_cannot_pass(self):
        with self.assertRaisesRegex(ValueError, "unexpected SDK failure"):
            parity.sdk_exports(aidocprep, "broken.json", b"<root>", {"error": "damaged"})

    def test_shared_wrong_cells_or_missing_offsets_cannot_pass(self):
        with self.assertRaisesRegex(ValueError, "unexpected SDK table rows"):
            parity.sdk_exports(aidocprep, "values.psv", b"001|Doe, Jane|50\n", {
                "format": "csv", "expected_rows": [["001|Doe", " Jane|50"]]})
        with self.assertRaisesRegex(ValueError, "unexpected SDK diagnostic"):
            parity.sdk_exports(aidocprep, "bad.csv", b"\xef\xbb\xbfA,\xff", {
                "format": "csv", "error": "damaged", "error_contains": "byte offset 2 "})

    @classmethod
    def setUpClass(cls):
        cls.server = app.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.addClassCleanup(cls.server.server_close)
        Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)

    def test_all_routes_with_shared_formats_and_recovery(self):
        for name, data, label in parity.examples():
            with self.subTest(name=name):
                expected = parity.sdk_exports(aidocprep, name, data, label)
                actual = parity.http_exports(self.server.server_address, name, data)
                self.assertEqual(actual, expected)

    def test_changed_cells_warning_error_and_output_cannot_pass(self):
        for name, data, changed, label, fields in (
            ("ledger.csv", b"ID,Amount\n001,-1", b"ID,Amount\n001,1", {}, {"document", "workspace", "html", "markdown"}),
            ("lines.jsonl", b'{"x":2}\nerr', b'{"x":2}\n\nerr', {"status": "partial"}, {"convert", "preview"}),
            ("broken.json", b'{"a":}', b"", {"error": "damaged"}, {"convert", "document", "workspace"}),
        ):
            with self.subTest(name=name):
                expected = parity.sdk_exports(aidocprep, name, data, label)
                actual = parity.http_exports(self.server.server_address, name, changed)
                for key in fields:
                    self.assertNotEqual(expected[key], actual[key])

    def test_visible_preview_cannot_change_when_downloads_match(self):
        name = "oversized.txt"
        data = b"ORIGINAL" + b"z" * 300000
        expected = parity.sdk_exports(aidocprep, name, data, {})
        with closing(HTTPConnection(*self.server.server_address, timeout=10)) as client:
            client.request("POST", f"/api/workspace?name={name}&include_markdown=1&progressive=1",
                           data, {"Content-Type": "application/octet-stream"})
            response = client.getresponse()
            head, sep, remainder = response.read().partition(b"\r\n\r\n")
            preview, end, downloads = remainder.partition(b"\r\n")
        self.assertEqual(json.loads(preview)["elements"], [])
        self.assertEqual(preview.count(b"ORIGINAL"), 2)  # excerpt text and its rendered HTML
        first, second = preview.index(b"ORIGINAL"), preview.rindex(b"ORIGINAL")
        for positions in ((first,), (second,), (first, second)):
            with self.subTest(positions=positions):
                changed = bytearray(preview)
                for pos in positions:
                    changed[pos:pos + 8] = b"CHANGEXX"
                actual = parity.workspace_exports(response.headers, head + sep + changed + end + downloads)
                self.assertNotEqual(expected["preview"], actual["preview"])
                for key in ("workspace", "html", "markdown"):
                    self.assertEqual(expected[key], actual[key])

    def test_oversized_table_matches_truncated_rows_columns_and_cells(self):
        data = ((b"cell," * 9 + b"x" * 300 + b",hidden\n") * 1001)
        expected = parity.sdk_exports(aidocprep, "table.csv", data, {})
        actual = parity.http_exports(self.server.server_address, "table.csv", data)
        self.assertEqual(expected, actual)

    def test_critical_uppercase_suffix_and_declared_json_lines_alias_are_compared(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        labels = {}
        for name, data, override in (("ledger.CsV", b"ID,value\nA001,23", {}),
                                     ("stream.NDJSON", b'{"id":1}\n{"id":2}', {"format": "jsonl"})):
            (directory / name).write_bytes(data)
            labels[name] = dict(critical=True, sha256=parity.digest(data), **override)
        with (patch("quality.holdout.load_holdout", return_value=(labels, directory, "seal")),
              patch.object(parity, "examples", return_value=())):
            report = {}
            cases = list(parity.cases(report, True))
            self.assertEqual([key for key, *_ in cases], ["case-001", "case-002"])
            self.assertEqual(report["omitted"], 0)
            for _, name, data, label in cases:
                self.assertEqual(parity.sdk_exports(aidocprep, name, data, label),
                                 parity.http_exports(self.server.server_address, name, data))

    def test_sealed_subset_checks_input_bytes_and_keeps_original_case_numbers(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        labels = {"private.pdf": {}, "scan.docx": {"ocr": True}, "private-title.csv": {"sha256": parity.digest(b"ID,1")}}
        source = directory / "private-title.csv"
        source.write_bytes(b"ID,1")
        with (patch("quality.holdout.load_holdout", return_value=(labels, directory, "seal")),
              patch.object(parity, "examples", return_value=())):
            report = {}
            self.assertEqual([key for key, *_ in parity.cases(report, True)], ["case-003"])
            self.assertEqual(report, {"manifest_sha256": "seal", "omitted": 2})
            source.write_bytes(b"ID,2")
            with self.assertRaisesRegex(ValueError, "checksum"):
                list(parity.cases({}, True))
        self.assertNotIn("private", json.dumps(report))
