"""Input mistakes should be actionable without revealing the document."""

import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import aidocprep


class InputDiagnostics(unittest.TestCase):
    def test_arguments_checked_before_any_output(self):
        for sdk in (aidocprep, aidocprep.create_converter("txt")):
            for name, data, hint in (
                (Path("notes.txt"), b"ok", "path.name"),
                (None, b"ok", "path.name"),
                ("notes.txt", "sensitive", "path.read_bytes"),
                ("notes.txt", None, "path.read_bytes"),
            ):
                with self.subTest(sdk=sdk, name=name, kind=type(data)):
                    sink = io.BytesIO()
                    for func, args in ((sdk.convert, ()), (sdk.write_document, (sink,))):
                        with self.assertRaises(TypeError) as err:
                            func(name, data, *args)
                        self.assertIn(hint, str(err.exception))
                        self.assertNotIn("sensitive", str(err.exception))
                    self.assertEqual(sink.getvalue(), b"")
            self.assertEqual(sdk.convert("", b"notes")["format"], "txt")

    def test_safe_json_location_in_reader_and_cli(self):
        data = b'{\r\n"private": 1,\r\n"value": \r\n   }'
        with self.assertRaises(aidocprep.ParseError) as err:
            aidocprep.convert("bad.json", data)
        self.assertEqual((err.exception.code, err.exception.fmt), ("damaged", "json"))
        self.assertEqual(str(err.exception), "Invalid JSON at line 4, column 4.")
        with tempfile.TemporaryDirectory() as home:
            path = Path(home) / "bad.json"
            path.write_bytes(data)
            proc = subprocess.run([sys.executable, "-m", "aidocprep", "convert", str(path)],
                                  capture_output=True)
        self.assertEqual((proc.returncode, proc.stdout), (1, b""))
        self.assertIn(b"line 4, column 4", proc.stderr)
        self.assertNotIn(b"private", proc.stderr)
