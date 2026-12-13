import http.client
import json
import threading
import unittest
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

import app


class BufferedHandler(app.Handler):
    # A small preview cannot reach the client without an explicit flush.
    wbufsize = 64 * 1024

    def log_message(self, *_):
        pass


class WorkspaceStream(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = app.ThreadingHTTPServer(("127.0.0.1", 0), BufferedHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def post(self, payload, query="&progressive=1"):
        client = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        self.addCleanup(client.close)
        client.request("POST", "/api/workspace?name=rows.csv" + query, payload,
                       {"Content-Type": "application/octet-stream"})
        response = client.getresponse()
        self.addCleanup(response.close)
        return response

    def parts(self, response, body, *, progressive, markdown=False):
        self.assertEqual(response.status, 200)
        if progressive:
            self.assertNotIn("Content-Length", response.headers)
            self.assertEqual(response.headers["Connection"], "close")
        else:
            self.assertEqual(int(response.headers["Content-Length"]), len(body))
        mime = b"Content-Type: " + response.headers["Content-Type"].encode() + b"\r\n\r\n"
        message = BytesParser(policy=policy.default).parsebytes(mime + body)
        self.assertFalse(message.defects)
        parts = list(message.iter_parts())
        names = ["preview", "document", "html"]
        types = ["application/json", "application/json", "text/html"]
        if markdown:
            names.append("markdown")
            types.append("text/markdown")
        self.assertEqual([part.get_filename() for part in parts], names)
        self.assertEqual([part.get_param("name", header="Content-Disposition") for part in parts], names)
        self.assertEqual([part.get_content_type() for part in parts], types)
        files = {part.get_filename(): part.get_payload(decode=True) for part in parts}
        if progressive:
            self.assertEqual(int(parts[0]["Content-Length"]), len(files["preview"]))
        else:
            self.assertNotIn("Content-Length", parts[0])
        return files

    def test_partial_preview_flushes_before_full_html_and_reuses_extraction(self):
        payload = 'id,item\n1,தமிழ் 🧾\n2,"unfinished'.encode()
        default = self.post(payload, query="")
        expected = self.parts(default, default.read(), progressive=False)
        started = threading.Event()
        resume = threading.Event()
        original = app.html_parts

        def delayed(*args):
            started.set()
            if not resume.wait(10):
                raise TimeoutError("No preview received")
            yield from original(*args)

        with (
            patch.object(app, "html_parts", delayed),
            patch.object(app, "write_document", wraps=app.write_document) as write,
        ):
            try:
                response = self.post(payload)
                self.assertTrue(started.wait(5))
                boundary = b"--" + response.headers.get_boundary().encode() + b"\r\n"
                self.assertEqual(response.readline(), boundary)
                headers = http.client.parse_headers(response)
                self.assertEqual(headers.get_filename(), "preview")
                preview = response.read(int(headers["Content-Length"]))
                self.assertEqual(preview, expected["preview"])
                self.assertEqual(json.loads(preview)["status"], "partial")
                self.assertEqual(response.read(2), b"\r\n")
            finally:
                resume.set()
            body = boundary + headers.as_bytes(policy=policy.SMTP) + preview + b"\r\n" + response.read()
            self.assertEqual(self.parts(response, body, progressive=True), expected)
            write.assert_called_once()

    def test_large_excerpt_and_exports_match_default(self):
        payload = b"id,description\n" + b"1,Long description\n" * 12000
        for markdown in (False, True):
            with self.subTest(markdown=markdown):
                query = "&include_markdown=1" if markdown else ""
                default = self.post(payload, query=query)
                expected = self.parts(default, default.read(), progressive=False, markdown=markdown)
                response = self.post(payload, query=query + "&progressive=1")
                files = self.parts(response, response.read(), progressive=True, markdown=markdown)
                self.assertEqual(files, expected)
                preview = json.loads(files["preview"])
                self.assertEqual(preview["elements"], [])
                self.assertEqual(preview["excerpt"]["row_count"], 12001)
                self.assertEqual(len(preview["excerpt"]["rows"]), 10)
                if markdown:
                    self.assertEqual(files["markdown"].count(b"Long description"), 12000)

    def test_failed_extraction_still_returns_json(self):
        response = self.post(b"")
        self.assertEqual(response.status, 422)
        self.assertEqual(response.headers.get_content_type(), "application/json")
        self.assertEqual(json.loads(response.read())["code"], "empty")

    def test_failed_transfers_close_files_release_slots_and_allow_retry(self):
        opened = []
        temporary_file = app.tempfile.TemporaryFile

        def track():
            file = temporary_file()
            opened.append(file)
            return file

        payload = b"id,item\n1,Test"
        for target, error in [("app.html_parts", OSError()), ("app.shutil.copyfileobj", BrokenPipeError()),
                              ("app.write_markdown", OSError())]:
            with self.subTest(target=target):
                opened.clear()
                markdown = target == "app.write_markdown"
                query = "&progressive=1" + ("&include_markdown=1" if markdown else "")
                with patch.object(app.tempfile, "TemporaryFile", track), patch(target, side_effect=error):
                    response = self.post(payload, query=query)
                    body = response.read()
                self.assertEqual(response.status, 200)
                self.assertIn(b'name="preview"', body)
                self.assertNotIn(b"HTTP/", body)
                self.assertNotIn(b"--" + response.headers.get_boundary().encode() + b"--", body)
                self.assertEqual(len(opened), 3 if markdown else 2)
                self.assertTrue(all(file.closed for file in opened))
                self.assertTrue(app.SLOTS.acquire(timeout=2))
                try:
                    self.assertTrue(app.SLOTS.acquire(timeout=2))
                    app.SLOTS.release()
                finally:
                    app.SLOTS.release()
                retry = self.post(payload, query=query)
                files = self.parts(retry, retry.read(), progressive=True, markdown=markdown)
                self.assertEqual(json.loads(files["document"])["status"], "complete")
