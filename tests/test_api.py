import http.client
import json
import threading
import unittest
from email import policy
from email.parser import BytesParser
from http.server import ThreadingHTTPServer
from pathlib import Path

from bs4 import BeautifulSoup
from jsonschema import Draft202012Validator

from app import Handler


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

    def workspace(self, name, payload):
        connection = http.client.HTTPConnection(*self.server.server_address)
        try:
            connection.request("POST", "/api/workspace?name=" + name, payload,
                               {"Content-Type":"application/octet-stream"})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            mime = b"Content-Type: " + response.getheader("Content-Type").encode() + b"\r\n\r\n"
            msg = BytesParser(policy=policy.default).parsebytes(mime + response.read())
            return {p.get_filename(): p.get_payload(decode=True) for p in msg.iter_parts()}
        finally:
            connection.close()

    def test_workspace_sample_and_downloads_share_one_conversion(self):
        payload = b'{"index":1}\n' * 130 + b'{"index":131}'
        files = self.workspace("rows.ndjson", payload)
        preview = json.loads(files["preview"])
        self.assertEqual((len(preview["elements"]), preview["element_count"]), (120, 131))
        self.assertNotIn("excerpt", preview)
        _, doc = self.post("rows.ndjson", payload, route="document")
        self.assertEqual(json.loads(files["document"]), doc)
        _, full = self.post("rows.ndjson", payload)
        self.assertEqual(files["html"].decode(), full["document_html"])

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
