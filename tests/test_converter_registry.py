import io
import json
import subprocess
import sys
import unittest
import zipfile
from unittest.mock import Mock

from converter import ParseError, ParserSpec, convert, create_converter


def loader(label):
    def read(data, context):
        yield {"type": "paragraph", "text": label + context.format}
    return Mock(return_value=read)


class RegistryTests(unittest.TestCase):
    def test_text_in_isolated_python(self):
        script = """
from converter import create_converter, ParseError
import sys
reader = create_converter(formats=['txt', 'pdf'])
doc = reader.convert('note.txt', b'  hello\\n\\n  world')
assert [el['text'] for el in doc['elements']] == ['  hello', '  world']
assert 'document_html' in doc
assert not {'pdfplumber', 'openpyxl', 'pptx', 'bs4', 'PIL', 'zxingcpp'} & sys.modules.keys()
try:
    reader.convert('sample.pdf', b'%PDF-1.3 test')
except ParseError as exc:
    assert exc.code == 'dependency', exc
else:
    raise AssertionError('Expected missing PDF dependencies')
"""
        subprocess.run([sys.executable, "-S", "-c", script], check=True)

    def test_host_csv_settings_survive_text_reader_imports_and_concurrent_conversions(self):
        script = r"""
import csv
from concurrent.futures import ThreadPoolExecutor

csv.field_size_limit(8)
from aidocprep import ParseError, convert
convert("config.json", b'{"qty":1}')
assert csv.field_size_limit() == 8

def read(index):
    name, sep = ("memo.csv", ",") if index % 2 else ("memo.tsv", "\t")
    note = f'Long memo {index}{sep} "approved"\r\nnext line'
    quoted = '"' + note.replace('"', '""') + '"'
    data = f'id{sep}note\r\n{index}{sep}{quoted}\r\n2{sep}\n\n3{sep}end'
    result = convert(name, data.encode(), preview=False)
    assert result["status"] == "complete"
    assert result["elements"][0]["rows"] == [["id", "note"], [str(index), note], ["2", ""], [], ["3", "end"]]
    assert csv.field_size_limit() == 8

with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(read, range(16)))
partial = convert("bad.csv", b'id,note\n2,long field\n3,"broken\r\nrecord')
assert partial["status"] == "partial" and "line 4" in partial["warnings"][0]
try:
    convert("bad.csv", b'"long record"unexpected')
except ParseError as exc:
    assert exc.code == "damaged"
else:
    raise AssertionError("Invalid quoted field was accepted")
assert csv.field_size_limit() == 8
"""
        subprocess.run([sys.executable, "-S", "-c", script], check=True)

    def test_native_csv_and_docx_leave_unrelated_libraries_unloaded(self):
        script = """
from pathlib import Path
import sys
from converter import create_converter
csv = create_converter('csv').convert('a.csv', b'a,b\\n1,2')
assert csv['elements'][0]['rows'][1] == ['1', '2']
assert not {'bs4', 'lxml', 'markdown_it', 'striprtf'} & sys.modules.keys()
doc = create_converter('docx').convert('example.docx', Path('web/samples/payment-terms.docx').read_bytes())
assert doc['elements']
assert not {'openpyxl', 'pptx', 'pdfplumber', 'PIL'} & sys.modules.keys()
"""
        subprocess.run([sys.executable, "-c", script], check=True)

    def test_falsey_preview_preserves_legacy_call_behavior(self):
        self.assertNotIn("document_html", convert("a.txt", b"x", preview=None))

    def test_disabled_encrypted_opendocument(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as arc:
            arc.writestr("mimetype", "application/vnd.oasis.opendocument.text")
            arc.writestr("META-INF/manifest.xml", b"<encryption-data/>")
        for fmt, expected in (("txt", "unsupported"), ("odt", "encrypted")):
            with self.assertRaises(ParseError) as caught:
                create_converter(fmt).convert("input", out.getvalue())
            self.assertEqual(caught.exception.code, expected)

    def test_override_and_streaming(self):
        pdf = loader("unused")
        registry = {"txt": ParserSpec("replacement", loader("read-")), "pdf": ParserSpec("pdf", pdf)}
        reader = create_converter(parsers=registry, preview=False)
        registry.clear()
        doc = reader.convert("x.txt", b"example")
        self.assertEqual(doc["elements"], [{"id": "e1", "type": "paragraph", "text": "read-txt"}])
        self.assertEqual(doc["parser"], "replacement")
        out = io.BytesIO()
        reader.write_document("x.txt", b"example", out)
        self.assertEqual(doc, json.loads(out.getvalue()))
        pdf.assert_not_called()

    def test_custom_detector_and_disable_inside_zip(self):
        custom = ParserSpec("sample-reader", loader("read-"))
        reader = create_converter(["zip", "txt", "sample"], parsers={"sample": custom},
                                  detectors=[("sample", lambda name, data: data.startswith(b"XYZ!"))])
        self.assertEqual(reader.convert("anonymous", b"XYZ!")["parser"], "sample-reader")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as arc:
            arc.writestr("sample", b"XYZ!")
            arc.writestr("excluded.txt", b"%PDF-1.5")
            arc.writestr("after.txt", b"after")
        doc = reader.convert("archive", buf.getvalue())
        self.assertEqual(doc["status"], "partial")
        self.assertTrue(any("excluded.txt" in w and "unsupported" in w for w in doc["warnings"]))
        self.assertEqual([(e["id"], e["source_path"], e["text"]) for e in doc["elements"]],
                         [("e1", ["sample"], "read-sample"), ("e2", ["after.txt"], "after")])

    def test_config_and_scope(self):
        with self.assertRaises(ValueError):
            create_converter(["unknown"])
        with self.assertRaises(ValueError):
            create_converter(parsers={"jpeg": ParserSpec("a", loader("")), "jpg": ParserSpec("b", loader(""))})
        other = loader("other")
        reader = create_converter("text", parsers={"pdf": ParserSpec("other", other)})
        for data in (b"%PDF-1.4", bytes.fromhex("d0cf11e0a1b11ae1"), b"MZ"):
            with self.assertRaises(ParseError) as caught:
                reader.convert("note.txt", data)
            self.assertEqual(caught.exception.code, "unsupported")
        other.assert_not_called()
