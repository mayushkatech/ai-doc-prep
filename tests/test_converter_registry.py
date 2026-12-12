import io
import json
import subprocess
import sys
import unittest
import zipfile
from unittest.mock import Mock

from converter import ParseError, ParserSpec, create_converter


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
