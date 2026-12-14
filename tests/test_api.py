import http.client
import json
import os
import threading
import unittest
import zipfile
from email import policy
from email.parser import BytesParser
from http.server import ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup
from jsonschema import Draft202012Validator

from aidocprep import __version__
from app import Handler, write_document


class QuietHandler(Handler):
    def log_message(self, *_):
        pass


class ConversionAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def post(self, name, data, content_type="application/octet-stream", route="convert"):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=20)
        try:
            connection.request("POST", f"/api/{route}?name=" + name, data, {"Content-Type": content_type})
            res = connection.getresponse()
            return res.status, json.loads(res.read())
        finally:
            connection.close()

    def capabilities(self, profile, *, revision=None):
        with patch.dict(os.environ, AIDOCPREP_EDITION=profile):
            connection = http.client.HTTPConnection(*self.server.server_address, timeout=20)
            self.addCleanup(connection.close)
            connection.request("GET", "/api/capabilities")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            data = json.load(response)
            keys = {"version", "edition", "formats"}
            if revision:
                keys.add("revision")
                self.assertEqual(data["revision"], revision)
            self.assertEqual(set(data), keys)
            self.assertEqual(data["version"], __version__)
            return data

    def test_lean_reader_links_only_use_a_valid_build_revision(self):
        with patch.dict(os.environ, AIDOCPREP_REVISION="a" * 40):
            self.capabilities("lean", revision="a" * 40)
            self.capabilities("python")
        with patch.dict(os.environ, AIDOCPREP_REVISION="main"):
            self.capabilities("lean")

    def test_streaming_upload_requires_a_length_and_empty_bytes_stay_empty(self):
        for route in ("convert", "document", "workspace"):
            with self.subTest(route=route):
                code, result = self.post("note.txt", iter([b"hello"]), route=route)
                self.assertEqual((code, result["status"], result["code"]), (411, "failed", "length_required"))
                self.assertIn("Content-Length", result["error"])
                code, result = self.post("note.txt", b"", route=route)
                self.assertEqual((code, result["code"]), (422, "empty"))
        code, result = self.post("note.txt", "Héllo".encode(), route="document")
        self.assertEqual((code, result["elements"][0]["text"]), (200, "Héllo"))

    def test_missing_or_invalid_length_is_rejected_before_conversion(self):
        for headers, status in (([], 411), ([("Content-Length", "abc")], 400),
                                ([("Content-Length", "-1")], 400),
                                ([("Content-Length", "0"), ("Content-Length", "1")], 400),
                                ([("Content-Length", "0"), ("Transfer-Encoding", "chunked")], 400)):
            with self.subTest(headers=headers):
                client = http.client.HTTPConnection(*self.server.server_address, timeout=5)
                self.addCleanup(client.close)
                client.putrequest("POST", "/api/document?name=note.txt")
                client.putheader("Content-Type", "application/octet-stream")
                for key, value in headers:
                    client.putheader(key, value)
                client.endheaders()
                response = client.getresponse()
                self.assertEqual(response.status, status)
                self.assertEqual(json.load(response)["status"], "failed")

    def test_container_reader_profiles_and_minimal_python(self):
        lean = self.capabilities("lean")
        self.assertEqual(lean["edition"], "lean")
        self.assertEqual(lean["formats"], ["TXT", "CSV", "TSV", "JSON", "JSONL", "XML", "basic DOCX"])
        for profile in ("readers", "readers-heic", "full"):
            data = self.capabilities(profile)
            self.assertEqual(data["edition"], profile)
            self.assertIn("PDF", data["formats"])
            self.assertIn("XLSX", data["formats"])
            self.assertEqual("HEIC" in data["formats"], profile != "readers")
        with patch("aidocprep._readers.find_spec", return_value=None):
            data = self.capabilities("unknown")
            self.assertEqual(data["edition"], "python")
            self.assertIn("TXT", data["formats"])
            self.assertNotIn("native PDF", data["formats"])
            self.assertNotIn("XML", data["formats"])

    def test_missing_reader_recovery_matches_the_runtime_and_survives_in_exports(self):
        with patch("aidocprep.parsers.registry.import_module", side_effect=ModuleNotFoundError(name="PIL")):
            for profile, expected in (("lean", "docker buildx bake"), ("python", "aidocprep[pdf]")):
                with patch.dict(os.environ, AIDOCPREP_EDITION=profile):
                    code, result = self.post("report.pdf", b"%PDF-1.7\n")
                    self.assertEqual((code, result["code"]), (422, "dependency"))
                    self.assertIn(expected, result["error"])
        archive = BytesIO()
        with zipfile.ZipFile(archive, "w") as files:
            files.writestr("note.txt", "Keep this")
            files.writestr("missing.pdf", b"%PDF-1.7\n")
        with patch.dict(os.environ, AIDOCPREP_EDITION="lean"), patch.dict("sys.modules", {"pdfplumber": None}):
            code, doc = self.post("two.zip", archive.getvalue())
        self.assertEqual((code, doc["status"]), (200, "partial"))
        self.assertEqual(doc["elements"][0]["text"], "Keep this")
        self.assertIn("missing.pdf (dependency)", doc["warnings"][0])
        self.assertIn("docker buildx bake", doc["warnings"][0])
        self.assertIn("docker buildx bake", doc["document_html"])
        self.assertNotIn("aidocprep[", json.dumps(doc))

    def test_chunk_schema_is_served_separately_from_the_v1_document(self):
        for name in ("aidocprep-document-v1.json", "aidocprep-chunks-v1.json"):
            with self.subTest(name=name):
                connection = http.client.HTTPConnection(*self.server.server_address, timeout=20)
                self.addCleanup(connection.close)
                connection.request("GET", f"/schemas/{name}")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                expected = Path(__file__).resolve().parents[1] / "web" / "schemas" / name
                self.assertEqual(response.read(), expected.read_bytes())

    def test_complete_partial_and_failed(self):
        code, data = self.post("wrong.pdf", b"# Hello\n\nWorld")
        self.assertEqual(code, 200)
        self.assertEqual((data["format"], data["status"]), ("md", "complete"))
        self.assertEqual(data["parser"], "aidocprep-text")
        self.assertNotIn("chunks", data)
        self.assertIn('<h1 data-id="e1">Hello</h1>', data["document_html"])
        self.assertIn('<p data-id="e2">World</p>', data["document_html"])
        code, data = self.post("ragged.csv", b'id,x\n1,"unfinished')
        self.assertEqual((code, data["status"]), (200, "partial"))
        self.assertEqual(data["elements"][0]["rows"], [["id", "x"]])
        dom = BeautifulSoup(data["document_html"], "html.parser")
        self.assertEqual(dom.select_one('meta[name="aidocprep-status"]')["content"], "partial")
        self.assertEqual([m["content"] for m in dom.select('meta[name="aidocprep-warning"]')], data["warnings"])
        for name, content, error in [("file", b"", "empty"), ("bad.png", b"MZ\x00", "unsupported"),
                                     ("broken.zip", b"PK\x03\x04broken", "damaged")]:
            with self.subTest(name=name):
                code, data = self.post(name, content)
                self.assertEqual((code, data["status"], data["code"]), (422, "failed", error))

    def test_encrypted_office_package(self):
        data = (Path(__file__).parent / "fixtures/tika/encrypted.xlsx").read_bytes()
        code, response = self.post("unknown", data)
        self.assertEqual((code, response["code"]), (422, "encrypted"))

    def test_canonical_document_schema_and_partial_records(self):
        code, doc = self.post("records.ndjson", b'{"v":3}\r\ninvalid\r\n\r\n{"v":1.234567890123456789}', route="document")
        self.assertEqual((code, doc["format"], doc["status"]), (200, "jsonl", "partial"))
        self.assertEqual([(e["id"], e["line"], e["text"]) for e in doc["elements"]], [
            ("e1", 1, '{"v":3}'), ("e2", 4, '{"v":1.234567890123456789}')])
        self.assertIn("line 2", doc["warnings"][0])
        connection = http.client.HTTPConnection(*self.server.server_address)
        try:
            connection.request("GET", "/schemas/aidocprep-document-v1.json")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            schema = json.loads(response.read())
            connection.request("GET", "/schemas/folio-document-v1.json")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), schema)
        finally:
            connection.close()
        self.assertEqual(schema["title"], "AIDocPrep document v1")
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(doc)

    def test_invalid_parameters(self):
        code, data = self.post("data.txt&chunk_size=100", b"hello")
        self.assertEqual(code, 200)
        self.assertNotIn("chunk_size", data)
        code, data = self.post("data.txt", b"hello", "text/plain")
        self.assertEqual((code, data["code"]), (415, "invalid_request"))

    def workspace(self, name, payload, *, markdown=False):
        connection = http.client.HTTPConnection(*self.server.server_address)
        try:
            query = "&include_markdown=1" if markdown else ""
            connection.request("POST", "/api/workspace?name=" + name + query, payload,
                               {"Content-Type":"application/octet-stream"})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            mime = b"Content-Type: " + response.getheader("Content-Type").encode() + b"\r\n\r\n"
            body = response.read()
            self.assertEqual(int(response.getheader("Content-Length")), len(body))
            msg = BytesParser(policy=policy.default).parsebytes(mime + body)
            self.assertFalse(msg.defects)
            parts = list(msg.iter_parts())
            expected = [("preview", "application/json"), ("document", "application/json"), ("html", "text/html")]
            if markdown:
                expected.append(("markdown", "text/markdown"))
            self.assertEqual([(p.get_filename(), p.get_content_type()) for p in parts], expected)
            return {p.get_filename(): p.get_payload(decode=True) for p in parts}
        finally:
            connection.close()

    def test_workspace_sample_and_downloads_share_one_conversion(self):
        payload = "\n".join(json.dumps({"index": i, "text": "தமிழ் 🧾"}, ensure_ascii=False)
                            for i in range(1, 132)).encode()
        files = self.workspace("rows.ndjson", payload)
        preview = json.loads(files["preview"])
        self.assertEqual((len(preview["elements"]), preview["element_count"]), (120, 131))
        self.assertNotIn("excerpt", preview)
        _, doc = self.post("rows.ndjson", payload, route="document")
        self.assertEqual(json.loads(files["document"]), doc)
        _, full = self.post("rows.ndjson", payload)
        self.assertEqual(files["html"].decode(), full["document_html"])
        with patch("app.write_document", wraps=write_document) as write:
            extended = self.workspace("rows.ndjson", payload, markdown=True)
            write.assert_called_once()
        markdown = extended.pop("markdown").decode()
        self.assertEqual(extended, files)
        self.assertEqual([json.loads(line) for line in markdown.splitlines() if line.startswith("{")],
                         [{"index": i, "text": "தமிழ் 🧾"} for i in range(1, 132)])

    def test_workspace_markdown_preserves_partial_and_failed_results(self):
        files = self.workspace("rows.csv", b'id,x\n1,"unfinished', markdown=True)
        self.assertEqual(json.loads(files["document"])["status"], "partial")
        self.assertIn(b"**Partial extraction**", files["markdown"])
        self.assertIn(b"| id | x |", files["markdown"])
        code, error = self.post("broken.zip&include_markdown=1", b"PK\x03\x04broken", route="workspace")
        self.assertEqual((code, error["status"], error["code"]), (422, "failed", "damaged"))
        with patch("app.write_markdown", side_effect=OSError("device full")):
            code, error = self.post("notes.txt&include_markdown=1", b"text", route="workspace")
        self.assertEqual((code, error["status"], error["code"]), (500, "failed", "local_io"))

    def test_workspace_markdown_reuses_the_original_ocr_reading(self):
        from PIL import Image

        source = BytesIO()
        image = Image.new("L", (32, 32), 255)
        image.putpixel((1, 1), 0)
        image.save(source, format="PNG")
        block = {"type": "paragraph", "text": "OCR 0015", "bbox": (1, 1, 20, 20)}
        with patch("aidocprep.parsers.visual.read_scan", return_value=[block]) as read:
            files = self.workspace("scan.png", source.getvalue(), markdown=True)
            read.assert_called_once()
        for part in files.values():
            self.assertIn(b"OCR 0015", part)

    def test_workspace_excerpts_large_table_and_keeps_both_exports_complete(self):
        header = ["id", "description"] + [f"column {index}" for index in range(3, 12)]
        row = ["1", "Invoice & payment " * 12] + ["value"] * 9
        payload = (",".join(header) + "\n" + (",".join(row) + "\n") * 11999
                   + "12000,Final invoice," + ",".join(["last"] * 9)).encode()
        files = self.workspace("invoices.csv", payload)
        preview = json.loads(files["preview"])
        self.assertEqual((preview["status"], preview["elements"], preview["element_count"]), ("complete", [], 1))
        excerpt = preview["excerpt"]
        self.assertEqual((excerpt["id"], excerpt["row_count"], len(excerpt["rows"])), ("e1", 12001, 10))
        self.assertEqual(excerpt["rows"][0], header[:10])
        self.assertEqual(excerpt["rows"][1][1], row[1][:159] + "…")
        self.assertIn("10 of 12,001 rows", excerpt["note"])
        table = BeautifulSoup(preview["document_html"], "html.parser").table
        self.assertEqual([c.get_text() for c in table.tr.find_all("td")], header[:10])
        self.assertEqual(len(table.find_all("tr")), 10)

        doc = json.loads(files["document"])
        self.assertNotIn("excerpt", doc)
        self.assertEqual(len(doc["elements"]), 1)
        rows = doc["elements"][0]["rows"]
        self.assertEqual((len(rows), rows[1], rows[-1][1]), (12001, row, "Final invoice"))
        self.assertEqual(files["html"].count(b"<tr>"), 12001)
        self.assertIn(b"Final invoice", files["html"])

    def test_workspace_excerpts_large_first_paragraph_and_preserves_later_elements(self):
        paragraph = "Long paragraph. " * 17000
        payload = (paragraph + "\n\nThe following paragraph.").encode()
        files = self.workspace("notes.txt", payload)
        preview = json.loads(files["preview"])
        self.assertEqual((preview["elements"], preview["element_count"]), ([], 2))
        self.assertEqual(preview["excerpt"]["text"], paragraph[:1999] + "…")
        self.assertIn(preview["excerpt"]["text"], preview["document_html"])
        self.assertNotIn("following paragraph", preview["document_html"])
        elements = json.loads(files["document"])["elements"]
        self.assertEqual([(record["id"], record["text"]) for record in elements],
                         [("e1", paragraph), ("e2", "The following paragraph.")])
