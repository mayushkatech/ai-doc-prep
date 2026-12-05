import argparse
import json
import mimetypes
import os
import shutil
import secrets
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit

# Prefer the project environment when launched via the original python app.py entry point.
if __name__ == "__main__" and sys.prefix == sys.base_prefix:
    local_python = Path(__file__).parent / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if local_python.is_file():
        raise SystemExit(subprocess.call([str(local_python), __file__, *sys.argv[1:]]))

from converter import MAX_BYTES, ParseError, convert, saved_elements, write_document
from parsers.formatting import document_html, html_parts


STATIC = Path(__file__).parent / "web"
SLOTS = BoundedSemaphore(2)


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, media):
        self.reply_headers(status, len(content), media)
        self.wfile.write(content)

    def reply_headers(self, status, length, media):
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def as_json(self, status, data):
        self.reply(status, json.dumps(data, ensure_ascii=False).encode("utf-8", "backslashreplace"), "application/json")

    def workspace(self, name, payload):
        # Export files are Blobs in the browser. Only the preview enters the DOM.
        with tempfile.TemporaryFile() as doc, tempfile.TemporaryFile() as html:
            sample = []
            meta, count = write_document(name, payload, doc, preview_elements=sample)
            args = (meta["status"], meta["warnings"])
            preview = document_html(meta["source"], sample, *args)
            summary = dict(meta, elements=sample, element_count=count, document_html=preview)
            doc_size = doc.tell()
            for part in html_parts(meta["source"], saved_elements(doc), *args):
                html.write(part.encode("utf-8", "backslashreplace"))
            boundary = secrets.token_hex(24)
            def part_header(field, media):
                return (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{field}"\r\n'
                        f'Content-Type: {media}\r\n\r\n').encode("ascii")
            summary_data = json.dumps(summary, ensure_ascii=True).encode("ascii")
            parts = [(part_header("preview", "application/json"), summary_data, len(summary_data)),
                     (part_header("document", "application/json"), doc, doc_size),
                     (part_header("html", "text/html"), html, html.tell())]
            end = f'--{boundary}--\r\n'.encode("ascii")
            length = sum(len(header) + size + 2 for header, _, size in parts) + len(end)
            self.reply_headers(200, length, "multipart/form-data; boundary=" + boundary)
            for header, body, _ in parts:
                self.wfile.write(header)
                if isinstance(body, bytes):
                    self.wfile.write(body)
                else:
                    body.seek(0)
                    shutil.copyfileobj(body, self.wfile)
                self.wfile.write(b"\r\n")
            self.wfile.write(end)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/schemas/folio-document-v1.json":
            path = "/schemas/aidocprep-document-v1.json"
        if path not in {"/", "/style.css", "/workspace.js", "/samples/payment-terms.docx", "/schemas/aidocprep-document-v1.json"}:
            return self.send_error(404)
        file = STATIC / ("index.html" if path == "/" else path[1:])
        self.reply(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "text/plain")

    def do_POST(self):
        request = urlsplit(self.path)
        if request.path not in {"/api/convert", "/api/document", "/api/workspace"}:
            return self.send_error(404)
        if self.headers.get_content_type() != "application/octet-stream":
            return self.as_json(415, {"error": "Send the document as application/octet-stream.", "status": "failed", "code": "invalid_request"})
        if not SLOTS.acquire(blocking=False):
            return self.as_json(429, {"error": "Conversion is busy. Try again shortly.", "status": "failed", "code": "busy"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > MAX_BYTES:
                return self.as_json(413, {"error": "Choose a file up to 256 MB.", "code": "limit", "status": "failed"})
            query = parse_qs(request.query)
            payload = self.rfile.read(length)
            if len(payload) != length:
                raise ParseError("damaged", "The upload ended before all bytes arrived.")
            name = query.get("name", [""])[0]
            if request.path == "/api/workspace":
                return self.workspace(name, payload)
            if request.path == "/api/document":
                with tempfile.TemporaryFile() as output:
                    write_document(name, payload, output)
                    self.reply_headers(200, output.tell(), "application/json")
                    output.seek(0)
                    shutil.copyfileobj(output, self.wfile)
                return
            result = convert(name, payload)
        except ParseError as exc:
            return self.as_json(422, {"error": str(exc), "code": exc.code, "format": exc.fmt, "status": "failed"})
        except ValueError as exc:
            return self.as_json(400, {"error": str(exc), "status": "failed", "code": "invalid_request"})
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            return
        except OSError:
            return self.as_json(500, {"error": "Unable to read or process the file locally.", "status": "failed", "code": "local_io"})
        finally:
            SLOTS.release()
        self.as_json(200, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start the local document workspace.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Document workspace: http://127.0.0.1:{args.port}", flush=True)
        server.serve_forever()
