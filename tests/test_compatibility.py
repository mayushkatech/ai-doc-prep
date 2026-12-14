"""Compatibility checks against a bounded set of reviewed 0.3.0 outputs."""

import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from jsonschema import Draft202012Validator

from aidocprep import (
    Converter, ParseError, ParserSpec, convert, create_converter, document_html,
    iter_chunks, saved_elements, write_chunks, write_document, write_markdown,
)
from aidocprep.tokenizer import load_tokenizer
from app import Handler
from compatibility.beta_client import (
    CHUNK_SCHEMA, DOCUMENT_SCHEMA, FROZEN, ElementIDs, cases, check_document, check_server, frozen_json,
)
from compatibility.contracts import check_custom_reader, check_ocr_provider

ROOT = Path(__file__).resolve().parents[1]


class CompatibilityTests(unittest.TestCase):
    def test_upgrade_rejects_unreviewed_baseline_before_installing(self):
        script = ROOT / "tests" / "compatibility" / "rehearse_upgrade.py"
        with tempfile.TemporaryDirectory() as temp:
            candidate = Path(temp) / "candidate.whl"
            candidate.touch()
            for version, message in (("0.3.0", "Baseline SHA-256"), ("1.0.0", "Baseline SHA-256"),
                                     ("1.0.1", "Baseline SHA-256"), ("0.9.9", "Expected a reviewed")):
                with self.subTest(version=version):
                    baseline = Path(temp) / f"aidocprep-{version}-py3-none-any.whl"
                    baseline.write_bytes(b"unreviewed")
                    result = subprocess.run(
                        [sys.executable, script, baseline, candidate], cwd=temp,
                        capture_output=True, text=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(message, result.stderr)

    def test_reviewed_documents_with_current_public_sdk(self):
        import converter

        for symbol in (
            Converter, ParseError, ParserSpec, convert, create_converter,
            document_html, saved_elements, write_document,
        ):
            self.assertIs(symbol, getattr(converter, symbol.__name__))

        schemas = self.schemas(DOCUMENT_SCHEMA)
        for outcome, (name, payload) in cases().items():
            with self.subTest(outcome=outcome):
                expected = frozen_json(outcome + ".json")
                if outcome == "failed":
                    with self.assertRaises(ParseError) as caught:
                        convert(name, payload)
                    self.assertEqual((caught.exception.code, caught.exception.fmt),
                                     (expected["code"], expected["format"]))
                    for schema in schemas:
                        self.assertFalse(schema.is_valid(expected))
                    continue

                stream = io.BytesIO()
                _, count = write_document(name, payload, stream)
                current = json.loads(stream.getvalue())
                check_document(current, expected)
                self.assertEqual(count, len(expected["elements"]))
                for schema in schemas:
                    schema.validate(expected)
                    schema.validate(current)
                preview = convert(name, payload)
                html = preview.pop("document_html")
                self.assertEqual(preview, current)
                ids = [element["id"] for element in expected["elements"]]
                self.assertEqual(ElementIDs(html).ids, ids)

                old_stream = io.BytesIO((FROZEN / (outcome + ".json")).read_bytes())
                self.assertEqual(list(saved_elements(old_stream)), current["elements"])
                markdown = io.BytesIO()
                metadata = {key: value for key, value in expected.items() if key != "elements"}
                write_markdown(old_stream, metadata, markdown)
                text = markdown.getvalue().decode()
                for element in expected["elements"]:
                    self.assertIn(element["text"], text)
                    for source in element.get("source_path", ()):
                        self.assertIn(source, text)

    def test_reviewed_chunk_schema_and_source_spans(self):
        schemas = self.schemas(CHUNK_SCHEMA)
        document = frozen_json("partial.json")
        elements = {element["id"]: element for element in document["elements"]}
        seen = set()
        for chunk in self.frozen_chunks():
            for schema in schemas:
                schema.validate(chunk)
            self.assertEqual((chunk["status"], chunk["source"]), (document["status"], document["source"]))
            self.assertNotIn(chunk["chunk_id"], seen)
            seen.add(chunk["chunk_id"])
            for span in chunk["spans"]:
                element = elements[span["element_id"]]
                self.assertEqual(span["source_path"], element["source_path"])
                self.assertEqual(span["source_format"], element["source_format"])
                self.assertEqual(chunk["text"][span["chunk_start"]:span["chunk_end"]],
                                 element["text"][span["start"]:span["end"]])
        self.assertEqual(len(seen), 2)

    def test_current_chunk_writer_accepts_reviewed_document(self):
        try:
            load_tokenizer()
        except RuntimeError as error:
            self.skipTest(str(error))
        document = frozen_json("partial.json")
        expected = self.frozen_chunks()
        current = list(iter_chunks(document, limit=32, overlap=0, tokenizer="o200k_base"))
        self.assertEqual(current, expected)
        stream = io.BytesIO()
        self.assertEqual(write_chunks(document, stream, limit=32, overlap=0), len(expected))
        self.assertEqual([json.loads(line) for line in stream.getvalue().splitlines()], expected)

    def test_custom_reader_and_ocr_provider(self):
        documents = (check_custom_reader(), check_ocr_provider())
        for schema in self.schemas(DOCUMENT_SCHEMA):
            for document in documents:
                schema.validate(document)

    def test_beta_http_client_accepts_candidate(self):
        class QuietHandler(Handler):
            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
            thread.start()
            try:
                check_server(server.server_address)
            finally:
                server.shutdown()
                thread.join()

    def test_beta_cli_flags_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as temporary:
            for outcome, (name, payload) in cases().items():
                with self.subTest(outcome=outcome):
                    source = Path(temporary) / name
                    source.write_bytes(payload)
                    process = subprocess.run(
                        [sys.executable, "-m", "aidocprep", "convert", source,
                         "--format", "json", "-o", "-", "--ocr", "off"],
                        cwd=ROOT, capture_output=True, timeout=20,
                    )
                    self.assertEqual(process.returncode, {"complete": 0, "failed": 1, "partial": 3}[outcome])
                    expected = frozen_json(outcome + ".json")
                    if outcome == "failed":
                        self.assertEqual(process.stdout, b"")
                        self.assertIn(expected["code"].encode(), process.stderr)
                    else:
                        check_document(json.loads(process.stdout), expected)
                    if outcome == "partial":
                        self.assertIn(b"empty.txt (empty)", process.stderr)

    @staticmethod
    def schemas(name):
        for data in (frozen_json(name), json.loads((ROOT / "web" / "schemas" / name).read_bytes())):
            Draft202012Validator.check_schema(data)
            yield Draft202012Validator(data)

    @staticmethod
    def frozen_chunks():
        return [json.loads(line) for line in (FROZEN / "partial.chunks.jsonl").read_bytes().splitlines()]
