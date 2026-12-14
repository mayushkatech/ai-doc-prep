import argparse
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import chain, islice
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit

# Prefer the project environment when launched via the original python app.py entry point.
if __name__ == "__main__" and sys.prefix == sys.base_prefix:
    local_python = Path(__file__).parent / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if local_python.is_file():
        raise SystemExit(subprocess.call([str(local_python), __file__, *sys.argv[1:]]))

from aidocprep import __version__
from aidocprep._readers import available_formats, edition
from aidocprep.converter import MAX_BYTES, ParseError, convert, saved_elements, write_document
from aidocprep.parsers.formatting import document_html, html_parts
from aidocprep.parsers.markdown_export import write_markdown, write_markdown_elements

STATIC = Path(__file__).parent / "web"
SLOTS = BoundedSemaphore(2)


def preview_excerpt(element):
    """Return a bounded plain-text view when the first whole element cannot fit."""
    def shorten(value, limit):
        return value if len(value) <= limit else value[:limit - 1] + "…"

    if element["type"] == "table":
        rows = element["rows"]
        first = list(islice(rows, 10))
        shown = [[shorten(cell, 160) for cell in row[:10]] for row in first]
        unit = "row" if len(rows) == 1 else "rows"
        note = f"Showing {len(shown):,} of {len(rows):,} {unit}."
        if any(len(row) > 10 for row in first):
            note += " Showing up to 10 columns."
        if any(len(cell) > 160 for row in first for cell in row[:10]):
            note += " Long cell values are shortened."
        return {"id": element["id"], "type": "table", "rows": shown,
                "row_count": len(rows), "note": note}
    return {"id": element["id"], "type": "paragraph", "text": shorten(element["text"], 2000),
            "note": "Showing a plain-text excerpt."}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, media):
        self.reply_headers(status, len(content), media)
        self.wfile.write(content)

    def reply_headers(self, status, length, media):
        self.send_response(status)
        self.send_header("Content-Type", media)
        if length is None:
            # Progressive HTTP/1.0 responses end when this connection closes.
            self.close_connection = True
            self.send_header("Connection", "close")
        else:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def as_json(self, status, data):
        self.reply(status, json.dumps(data, ensure_ascii=False).encode("utf-8", "backslashreplace"), "application/json")

    def reject_framing(self, status, code, message):
        self.close_connection = True
        self.as_json(status, {"error": message, "status": "failed", "code": code})
        # Closing with unread bytes can reset a Windows client before it sees
        # the error. Finish the reply and discard only a bounded in-flight prefix.
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(0.05)
            for _ in range(4):
                if not self.rfile.read1(16384):
                    break
        except OSError:
            pass

    def workspace(self, name, payload, *, progressive=False, include_markdown=False):
        # Export files are Blobs in the browser. Only the preview enters the DOM.
        with (
            tempfile.TemporaryFile() as doc,
            tempfile.TemporaryFile() as html,
            (tempfile.TemporaryFile() if include_markdown else nullcontext()) as markdown,
        ):
            sample, tables = [], []
            meta, count = write_document(name, payload, doc, preview_elements=sample, _render_tables=tables)
            args = (meta["status"], meta["warnings"])
            doc_size = doc.tell()
            # Replaying a single giant JSON line would materialize all its rows.
            elements = iter(tables) if tables else saved_elements(doc)
            summary = dict(meta, elements=sample, element_count=count)
            preview = sample
            if count and not sample:
                first = next(elements)
                excerpt = preview_excerpt(first)
                summary["excerpt"] = excerpt
                # Only complete canonical elements receive data-id in document_html.
                preview = [{k: v for k, v in excerpt.items() if k != "id"}]
                elements = chain((first,), elements)
                del first
            summary["document_html"] = document_html(meta["source"], preview, *args)
            summary_data = json.dumps(summary, ensure_ascii=True).encode("ascii")
            boundary = secrets.token_hex(24)

            def part_header(field, media, size=None):
                length = f"Content-Length: {size}\r\n" if size is not None else ""
                return (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{field}"\r\n'
                        f'Content-Type: {media}\r\n{length}\r\n').encode("ascii")

            def render_exports():
                for part in html_parts(meta["source"], elements, *args):
                    html.write(part.encode("utf-8", "backslashreplace"))
                if markdown is not None:
                    if tables:
                        write_markdown_elements(tables, meta, markdown)
                    else:
                        write_markdown(doc, meta, markdown)

            first_header = part_header("preview", "application/json", len(summary_data) if progressive else None)
            exports = [(part_header("document", "application/json"), doc),
                       (part_header("html", "text/html"), html)]
            if markdown is not None:
                exports.append((part_header("markdown", "text/markdown"), markdown))
            end = f'--{boundary}--\r\n'.encode("ascii")
            length = None
            if not progressive:
                render_exports()
                length = (len(first_header) + len(summary_data) + 2 + doc_size + html.tell() +
                          (markdown.tell() if markdown is not None else 0) +
                          sum(len(header) + 2 for header, _ in exports) + len(end))
            try:
                self.reply_headers(200, length, "multipart/form-data; boundary=" + boundary)
                self.wfile.write(first_header)
                self.wfile.write(summary_data)
                self.wfile.write(b"\r\n")
                if progressive:
                    self.wfile.flush()
                    render_exports()
                for header, body in exports:
                    self.wfile.write(header)
                    body.seek(0)
                    shutil.copyfileobj(body, self.wfile)
                    self.wfile.write(b"\r\n")
                self.wfile.write(end)
            except (OSError, ValueError):
                # Headers have gone out. Leave the multipart body incomplete
                # instead of appending a second HTTP response on failure.
                self.close_connection = True

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/capabilities":
            profile = edition()
            data = {"version": __version__, "edition": profile, "formats": available_formats(profile)}
            revision = os.environ.get("AIDOCPREP_REVISION", "")
            if profile == "lean" and re.fullmatch(r"[0-9a-f]{40}", revision):
                data["revision"] = revision
            return self.as_json(200, data)
        if path == "/schemas/folio-document-v1.json":
            path = "/schemas/aidocprep-document-v1.json"
        if path not in {"/", "/style.css", "/workspace.js", "/samples/payment-terms.docx",
                        "/schemas/aidocprep-document-v1.json", "/schemas/aidocprep-chunks-v1.json"}:
            return self.send_error(404)
        file = STATIC / ("index.html" if path == "/" else path[1:])
        if not file.is_file():
            return self.send_error(404)
        self.reply(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "text/plain")

    def do_POST(self):
        request = urlsplit(self.path)
        if request.path not in {"/api/convert", "/api/document", "/api/workspace"}:
            return self.send_error(404)
        if self.headers.get_content_type() != "application/octet-stream":
            return self.as_json(415, {"error": "Send the document as application/octet-stream.", "status": "failed", "code": "invalid_request"})
        lengths = self.headers.get_all("Content-Length", [])
        if not lengths:
            return self.reject_framing(411, "length_required",
                                       "Send buffered bytes with Content-Length. Chunked uploads are unsupported.")
        if (len(lengths) != 1 or "Transfer-Encoding" in self.headers
                or not lengths[0].isascii() or not lengths[0].isdecimal()):
            return self.reject_framing(400, "invalid_request",
                                       "Send one decimal Content-Length without Transfer-Encoding.")
        if not SLOTS.acquire(blocking=False):
            return self.as_json(429, {"error": "Conversion is busy. Try again shortly.", "status": "failed", "code": "busy"})
        try:
            length = int(lengths[0])
            if length > MAX_BYTES:
                return self.as_json(413, {"error": "Choose a file up to 256 MB.", "code": "limit", "status": "failed"})
            query = parse_qs(request.query)
            payload = self.rfile.read(length)
            if len(payload) != length:
                raise ParseError("damaged", "The upload ended before all bytes arrived.")
            name = query.get("name", [""])[0]
            if request.path == "/api/workspace":
                return self.workspace(name, payload, progressive=query.get("progressive") == ["1"],
                                      include_markdown=query.get("include_markdown") == ["1"])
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
    parser.add_argument("--container", action="store_true",
                        help="Listen on container interfaces. Publish the port on host loopback only.")
    args = parser.parse_args()
    host = "0.0.0.0" if args.container else "127.0.0.1"
    with ThreadingHTTPServer((host, args.port), Handler) as server:
        print(f"Document workspace: http://{host}:{args.port}", flush=True)
        server.serve_forever()
