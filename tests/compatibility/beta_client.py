"""Small HTTP consumer for the reviewed 0.3.0 wire contract."""

import http.client
import io
import json
import sys
import zipfile
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

FROZEN = Path(__file__).resolve().parent / "v0.3.0"
DOCUMENT_SCHEMA = "aidocprep-document-v1.json"
CHUNK_SCHEMA = "aidocprep-chunks-v1.json"
LEGACY_SCHEMA = "folio-document-v1.json"


def cases():
    nested = io.BytesIO()
    with zipfile.ZipFile(nested, "w") as archive:
        archive.writestr("invoice.txt", "Invoice A001 — ₹42")
    partial = io.BytesIO()
    with zipfile.ZipFile(partial, "w") as archive:
        archive.writestr("first.txt", "Dispatch D007")
        archive.writestr("empty.txt", b"")
        archive.writestr("nested.zip", nested.getvalue())
    return {
        "complete": ("notes.txt", "Résumé A001\n\nPaid ₹42".encode()),
        "partial": ("bundle.zip", partial.getvalue()),
        "failed": ("broken.zip", b"PK\x03\x04broken"),
    }


def frozen_json(name):
    return json.loads((FROZEN / name).read_bytes())


def check_document(document, expected):
    assert set(document) == set(expected), document
    for key in expected.keys() - {"warnings"}:
        assert document[key] == expected[key], (key, document[key])
    warnings = document["warnings"]
    assert isinstance(warnings, list) and all(isinstance(item, str) for item in warnings), warnings
    if expected["status"] == "partial":
        assert any("empty.txt" in warning for warning in warnings), warnings


class ElementIDs(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.ids.extend(value for key, value in attrs if key == "data-id")


def request(address, method, target, payload=None):
    headers = {"Content-Type": "application/octet-stream"} if payload is not None else {}
    connection = http.client.HTTPConnection(*address, timeout=10)
    try:
        connection.request(method, target, payload, headers)
        response = connection.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()
    finally:
        connection.close()


def check_server(address):
    for status, (name, payload) in cases().items():
        query = "?name=" + quote(name)
        code, media, body = request(address, "POST", "/api/document" + query, payload)
        expected = frozen_json(status + ".json")
        assert code == (422 if status == "failed" else 200), (status, code, body)
        assert media == "application/json", (status, media)
        data = json.loads(body)
        if status == "failed":
            assert all(data[key] == expected[key] for key in ("status", "code", "format")), data
            assert isinstance(data["error"], str) and data["error"], data
            continue

        check_document(data, expected)
        ids = [element["id"] for element in data["elements"]]
        code, media, body = request(address, "POST", "/api/convert" + query, payload)
        assert (code, media) == (200, "application/json"), (status, code, media)
        response = json.loads(body)
        assert ElementIDs(response.pop("document_html")).ids == ids
        assert response == data, (status, response)

    name, payload = cases()["partial"]
    code, media, body = request(
        address, "POST", f"/api/workspace?name={quote(name)}&progressive=1&include_markdown=1", payload
    )
    assert code == 200 and media.startswith("multipart/form-data;"), (code, media)
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: " + media.encode("ascii") + b"\r\n\r\n" + body
    )
    assert not message.defects, message.defects
    parts = list(message.iter_parts())
    assert [(part.get_filename(), part.get_content_type()) for part in parts] == [
        ("preview", "application/json"), ("document", "application/json"),
        ("html", "text/html"), ("markdown", "text/markdown"),
    ]
    preview, document, html, markdown = [part.get_payload(decode=True) for part in parts]
    assert int(parts[0]["Content-Length"]) == len(preview)
    document = json.loads(document)
    check_document(document, frozen_json("partial.json"))
    preview = json.loads(preview)
    ids = [element["id"] for element in document["elements"]]
    assert ElementIDs(preview.pop("document_html")).ids == ElementIDs(html.decode()).ids == ids
    assert preview.pop("element_count") == len(ids)
    assert preview == document, preview
    for text in ("Partial extraction", "first.txt", "nested.zip", "invoice.txt", "Invoice A001"):
        assert text in markdown.decode(), (text, markdown)

    schemas = {}
    for name in (LEGACY_SCHEMA, DOCUMENT_SCHEMA, CHUNK_SCHEMA):
        code, media, body = request(address, "GET", "/schemas/" + name)
        assert (code, media) == (200, "application/json"), (name, code, media)
        schemas[name] = json.loads(body)
    assert schemas[LEGACY_SCHEMA] == schemas[DOCUMENT_SCHEMA], schemas
    assert schemas[LEGACY_SCHEMA]["properties"]["schema_version"]["const"] == "1.0"
    assert schemas[CHUNK_SCHEMA]["properties"]["schema_version"]["const"] == "1.0"


if __name__ == "__main__":
    check_server(("127.0.0.1", int(sys.argv[1])))
