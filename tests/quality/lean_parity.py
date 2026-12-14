"""Compare a checksummed SDK wheel with the HTTP endpoints of a local lean image.

Run the independent scorer separately to assess correctness against original documents.
"""

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from contextlib import closing
from email import policy
from email.parser import BytesParser
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode
from zipfile import ZipFile, ZipInfo

FORMATS = ("txt", "csv", "tsv", "json", "jsonl", "xml", "docx")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return digest(json.dumps(obj, sort_keys=True, allow_nan=False).encode("ascii"))


def expected_excerpt(element):
    """Build the expected visible content directly from the SDK's full first element."""
    def clip(text, limit):
        return text[:limit - 1] + "…" if len(text) > limit else text

    if element["type"] != "table":
        return dict(type="paragraph", text=clip(element["text"], 2000), note="Showing a plain-text excerpt.")
    rows = element["rows"]
    visible = [row[:10] for row in rows[:10]]
    count = len(rows)
    note = f"Showing {len(visible)} of {count:,} {'row' if count == 1 else 'rows'}."
    if any(len(row) > 10 for row in rows[:10]):
        note += " Showing up to 10 columns."
    if any(len(value) > 160 for row in visible for value in row):
        note += " Long cell values are shortened."
    return dict(type="table", rows=[[clip(value, 160) for value in row] for row in visible],
                row_count=count, note=note)


def sdk_exports(sdk, name, data, label):
    from quality.holdout import matches_format

    try:
        doc = sdk.convert(name, data)
    except sdk.ParseError as exc:
        if exc.code != label.get("error") or not matches_format(name, label, exc.fmt):
            raise ValueError("unexpected SDK failure") from None
        if "error_contains" in label and label["error_contains"] not in str(exc):
            raise ValueError("unexpected SDK diagnostic") from None
        error = canonical([422, dict(status="failed", code=exc.code, format=exc.fmt, error=str(exc))])
        return {route: error for route in ("convert", "document", "workspace")}
    if ("error" in label or not matches_format(name, label, doc["format"])
            or doc["status"] != label.get("status", "complete")):
        raise ValueError("unexpected SDK status or format")
    if doc["status"] == "partial" and not doc["warnings"]:
        raise ValueError("unexplained partial")
    if "warnings" in label and label["warnings"] != doc["warnings"]:
        raise ValueError("unexpected SDK warnings")
    if "expected_rows" in label and [e.get("rows") for e in doc["elements"]] != [label["expected_rows"]]:
        raise ValueError("unexpected SDK table rows")
    if "expected_text" in label and [e.get("text") for e in doc["elements"]] != label["expected_text"]:
        raise ValueError("unexpected SDK text")
    output, markdown, sample = io.BytesIO(), io.BytesIO(), []
    meta, count = sdk.write_document(name, data, output, preview_elements=sample)
    if canonical(json.loads(output.getvalue())) != canonical({k: v for k, v in doc.items() if k != "document_html"}):
        raise ValueError("SDK streaming and in-memory documents disagree")
    sdk.write_markdown(output, meta, markdown)
    if any(fragment.encode("utf-8") not in markdown.getvalue() for fragment in label.get("expected_markdown", ())):
        raise ValueError("unexpected SDK Markdown")
    document = digest(output.getvalue())
    summary = dict(meta, elements=sample, element_count=count)
    visible = sample
    if count and not sample:
        first = doc["elements"][0]
        excerpt = expected_excerpt(first)
        summary["excerpt"] = dict(excerpt, id=first["id"])
        visible = [excerpt]  # A shortened excerpt cannot claim a whole element's data-id.
    summary["document_html"] = sdk.document_html(meta["source"], visible, meta["status"], meta["warnings"])
    return {"convert": canonical([200, doc]), "document": document, "workspace": document,
            "preview": canonical(summary),
            "html": digest(doc["document_html"].encode("utf-8", "backslashreplace")),
            "markdown": digest(markdown.getvalue())}


def workspace_exports(headers, body):
    mime = b"Content-Type: " + headers["Content-Type"].encode("ascii") + b"\r\n\r\n"
    message = BytesParser(policy=policy.default).parsebytes(mime + body)
    parts = list(message.iter_parts())
    if message.defects or [p.get_filename() for p in parts] != ["preview", "document", "html", "markdown"]:
        raise ValueError("incomplete workspace")
    preview, doc, html, markdown = [p.get_payload(decode=True) for p in parts]
    if int(parts[0]["Content-Length"]) != len(preview):
        raise ValueError("wrong preview length")
    return {"preview": canonical(json.loads(preview)), "workspace": digest(doc),
            "html": digest(html), "markdown": digest(markdown)}


def http_exports(address, name, data):
    result = {}
    for route in ("convert", "document", "workspace"):
        path = "/api/" + route + "?" + urlencode({"name": name})
        if route == "workspace":
            path += "&include_markdown=1&progressive=1"
        with closing(HTTPConnection(*address, timeout=90)) as client:
            client.request("POST", path, data, {"Content-Type": "application/octet-stream"})
            response = client.getresponse()
            body = response.read()
            if response.status == 422:
                result[route] = canonical([response.status, json.loads(body)])
            elif response.status != 200:
                raise ValueError("unexpected HTTP status")
            elif route == "workspace":
                result.update(workspace_exports(response.headers, body))
            elif route == "convert":
                result[route] = canonical([response.status, json.loads(body)])
            else:
                result[route] = digest(body)
    return result


def worker():
    """Run on container loopback. Return hashes only, never document contents."""
    from app import Handler, ThreadingHTTPServer

    class Quiet(Handler):
        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with closing(HTTPConnection(*server.server_address, timeout=10)) as client:
                client.request("GET", "/api/capabilities")
                print(json.dumps(json.load(client.getresponse())), flush=True)
            stream = sys.stdin.buffer
            while line := stream.readline():
                name, length = json.loads(line)
                data = stream.read(length)
                if len(data) != length:
                    raise ValueError("incomplete input")
                print(json.dumps(http_exports(server.server_address, name, data)), flush=True)
        finally:
            server.shutdown()


def revised_terms(*, fragment=False):
    prefix, old, new = ("3", "0", "5") if fragment else ("", "30", "15")
    source = io.BytesIO()
    with ZipFile(source, "w") as doc:
        doc.writestr(ZipInfo("word/document.xml"), f"""<w:document
          xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p>
          <w:r><w:t>Payment due within {prefix}</w:t></w:r>
          <w:del w:id="1"><w:r><w:delText>{old}</w:delText></w:r></w:del>
          <w:ins w:id="2"><w:r><w:t>{new}</w:t></w:r></w:ins>
          <w:r><w:t> days.</w:t></w:r></w:p></w:body></w:document>""")
    return source.getvalue()


def examples():
    sample = Path(__file__).resolve().parents[2] / "web/samples/payment-terms.docx"
    yield "note + 1.txt", "First & second.\n\nதமிழ் 🧾".encode(), {}
    yield "oversized.txt", b"ORIGINAL" + b"z" * 300000, {}
    yield "log.txt", b"[2026-12-14 09:00:00] received 001", {"warnings": []}
    yield "order.csv", b'Ref,Net,Note\r\n001,-12.30,"one, two"\r\n002,0.00,"multi\nline"\r\n', {}
    yield "decimal.csv", b"2026-12-14;123,45;USD\n2026-12-15;33,20;EUR", {
        "warnings": ["Ambiguous CSV delimiter. Used ';'. Check the columns or set the first line to "
                     "'sep=;' with the intended delimiter."]}
    yield "cells.tsv", b"Ref\tRegion\tQty\n0001\t\t12,50\n", {}
    yield "record.json", b'{"id":"0002","n":-12.30,"a":[null,true]}', {}
    yield "lines.jsonl", b'{"a":1}\n{"b":2}\n', {}
    yield "order.xml", b'<order id="002">item<qty>2</qty> &amp; tax</order>', {}
    yield "parts.xml", b'<order><part qty="4">Bolt</part><part qty="1">Nut</part><paid/></order>', {
        "warnings": [], "expected_text": ["Bolt", "Nut", ""],
        "expected_markdown": ['`/order[1]/part[1] qty="4"` Bolt', '`/order[1]/part[2] qty="1"` Nut',
                              '`/order[1]/paid[1] (empty)`']}
    yield "prices.csv", b'INV-01,USD 10.00\nINV-02,USD 20.00\nINV-03,"(30,50 EUR)"', {
        "warnings": [], "expected_rows": [["INV-01", "USD 10.00"], ["INV-02", "USD 20.00"], ["INV-03", "(30,50 EUR)"]]}
    for codec, value in (("windows-1251", "Россия"), ("shift_jis", "「日本語」"), ("gb18030", "计算机𠀀")):
        xml = f'<?xml version="1.0" encoding="{codec}"?><item>{value}</item>'
        yield f"{codec}.xml", xml.encode(codec), {"warnings": [], "expected_text": [value]}
    yield sample.name, sample.read_bytes(), {}
    yield "revised-terms.docx", revised_terms(), {
        "expected_text": ["Payment due within 30 → 15 days."],
        "expected_markdown": ["<del>30</del> → <ins>15</ins>"]}
    yield "revised-digit.docx", revised_terms(fragment=True), {
        "expected_text": ["Payment due within 3[deleted 0][inserted 5] days."]}
    yield "recover.jsonl", b'{"a":1}\nnot json\n{"b":2}\n', {
        "status": "partial", "warnings": ["Skipped invalid JSON on source line 2."]}
    yield "broken.json", b'{"a":\n}', {"error": "damaged"}
    yield "codes.tsv", b"<available>\tqty\n<true>\t3\n<false>\t8", {"warnings": []}
    yield "tags.csv", b"<p>,message\nA001,<strong>Paid</strong>", {"warnings": []}
    yield "base.csv", b"<_order>,message\nA100,<b>paid</b>", {"warnings": []}
    mixed = "name,qty\nMüller,1\nAna".encode() + b"\xff,2\n"
    yield "marked.csv", b"\xef\xbb\xbf" + mixed, {
        "format": "csv", "error": "damaged", "error_contains": "byte offset 25 "}
    # With no marker, retain the fallback interpretation and flag ambiguity.
    legacy_name = "Müller".encode().decode("cp1252")
    yield "mixed.csv", mixed, {
        "status": "partial", "expected_rows": [["name", "qty"], [legacy_name, "1"], ["Anaÿ", "2"]],
        "warnings": ["Mixed encoding signals. Invalid UTF-8 at byte offset 22 (zero-based). "
                     "Used Windows-1252. Some text may be incorrect. Verify the source encoding "
                     "and select it explicitly or export the file as UTF-8."]}
    pipe_warning = ("Ambiguous CSV delimiter. Used '|'. Check the columns or set the "
                    "first line to 'sep=|' with the intended delimiter.")
    uneven = "Rows have different cell counts. Original row lengths were retained."
    yield "contacts.psv", b"001|Doe, Jane|12.50\n002|Smith, Alex|35.00\n", {
        "format": "csv", "warnings": [pipe_warning],
        "expected_rows": [["001", "Doe, Jane", "12.50"], ["002", "Smith, Alex", "35.00"]]}
    prefix = b"ID|Last, First|Note\n001|Doe, Jane|Hello\n"
    rows = [["ID", "Last, First", "Note"], ["001", "Doe, Jane", "Hello"]]
    yield "uneven.psv", prefix + b"002|Smith, Alex\n003|Bon, Rob|Hi\n", {
        "format": "csv", "warnings": [pipe_warning, uneven],
        "expected_rows": rows + [["002", "Smith, Alex"], ["003", "Bon, Rob", "Hi"]]}
    yield "truncated.psv", prefix + b'002|Smith, Alex|"unfinished\n', {
        "format": "csv", "status": "partial", "expected_rows": rows,
        "warnings": ["Stopped at malformed record ending on line 3: unexpected end of data."]}
    wide = "A" * 70000
    yield "wide.psv", f"1|Doe, Jane|{wide}\r\n2|Bon, Rob|done\r\n".encode(), {
        "format": "csv", "warnings": [pipe_warning],
        "expected_rows": [["1", "Doe, Jane", wide], ["2", "Bon, Rob", "done"]]}
    yield "ragged.csv", b"ID,Amount\n" + b"A,9\nABC\n" * 9500, {
        "warnings": [uneven]}
    yield "stream.tsv", (b"ID\tAmount\tComment\r\n" + b'001\t3,50\t"one\r\ntwo & three"\r\n' * 6000
                         + b"002\t4,00\tlast\r\n"), {"warnings": []}
    yield "envelope.jsonl", b'<_order>\n{"id":1}\n</_order>', {"format": "xml"}
    yield "fragments.jsonl", b'<html>timeout</html>\n{"ok":42}\n<html>end</html>', {
        "status": "partial", "warnings": ["Skipped invalid JSON on source line 1.",
                                            "Skipped invalid JSON on source line 3."]}
    yield "ledger.csv", (b"ID;Amount;Comment\nA;3,50;hello\nB;4,50\nC;7,50;world\n"
                         + b"D;4,00;text\n" * 20), {}
    yield "encoding.jsonl", '{"name":"Café"}\n'.encode() + b'bad\xed\n' + '{"amount":"€50"}'.encode(), {
        "status": "partial", "warnings": ["Skipped invalid JSON on source line 2."]}


def eligible(name, label):
    """Select sealed cases shared by the SDK and the lightweight readers."""
    from quality.holdout import expected_format

    return expected_format(name, label) in FORMATS and not label.get("ocr")


def cases(report, holdout):
    for name, payload, label in examples():
        yield name, name, payload, label
    if holdout:
        from quality.holdout import load_holdout

        labels, sources, report["manifest_sha256"] = load_holdout()
        if len({Path(name).stem.casefold() for name in labels}) != len(labels):
            raise ValueError("use one encoding per source")
        report["omitted"] = 0
        for number, (name, label) in enumerate(labels.items(), 1):
            if not eligible(name, label):
                report["omitted"] += 1
                continue
            data = (sources / name).read_bytes()
            if digest(data) != label["sha256"]:
                raise ValueError("holdout source checksum mismatch")
            yield f"case-{number:03}", name, data, label
        if report["omitted"] == len(labels):
            raise ValueError("no lean holdout cases")


def compare(wheel, image, holdout, ci_image_id=None):
    from quality.compare_wheels import checked_wheel

    if ci_image_id:
        if holdout:
            raise ValueError("CI accepts synthetic cases only")
        import tomllib
        project = Path(__file__).resolve().parents[2] / "pyproject.toml"
        version = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
        identity = {"tag": f"aidocprep:{version}-lean", "manifest": ci_image_id,
                    "commit": os.environ["GITHUB_SHA"]}
    else:
        identity = json.loads(image.read_bytes())
    tag = re.fullmatch(r"aidocprep:(\d+\.\d+\.\d+)-lean", identity["tag"])
    manifest = identity["manifest"]
    if (not tag or not re.fullmatch("sha256:[0-9a-f]{64}", manifest)
            or not re.fullmatch("[0-9a-f]{40}", identity["commit"])):
        raise ValueError("invalid image identity")
    wheel, checksum = checked_wheel(wheel, tag[1])
    sys.path.insert(0, str(wheel))
    import aidocprep as sdk

    if sdk.__version__ != tag[1] or not Path(sdk.__file__).is_relative_to(wheel):
        raise ValueError("wrong SDK import")
    host = os.environ.get("DOCKER_HOST") or subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], text=True).strip()
    if not host.startswith(("unix:///", "npipe:////./pipe/")):
        raise ValueError("use a local Docker socket")
    command = ["docker", "--host", host, "run", "--pull=never", "--network=none", "--read-only",
               "--tmpfs", "/tmp", "--log-driver=none", "--rm", "-i", manifest,
               "python", "-B", "-c", Path(__file__).read_text(encoding="utf-8"), "--worker"]
    report = {"version": sdk.__version__, "wheel_sha256": checksum, "image": manifest,
              "revision": identity["commit"], "cases": {}}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as child:
        profile = child.stdout.readline()
        if not profile:
            raise ValueError("lean worker unavailable, load the verified image locally by manifest digest")
        profile = json.loads(profile)
        if (profile.get("version") != sdk.__version__ or profile.get("edition") != "lean"
                or profile.get("revision") != identity["commit"]
                or profile.get("formats") != [s.upper() for s in FORMATS[:-1]] + ["basic DOCX"]):
            raise ValueError("wrong lean image profile")
        for key, name, data, label in cases(report, holdout):
            expected = sdk_exports(sdk, name, data, label)
            child.stdin.write((json.dumps([name, len(data)]) + "\n").encode("ascii"))
            child.stdin.write(data)
            child.stdin.flush()
            actual = json.loads(child.stdout.readline())
            report["cases"][key] = "pass" if actual == expected else [
                k for k in sorted(expected.keys() | actual.keys()) if expected.get(k) != actual.get(k)]
    if child.returncode:
        raise ValueError("container worker failed")
    if digest(wheel.read_bytes()) != checksum:
        raise ValueError("SDK wheel changed during comparison")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True, help="wheel beside release SHA256SUMS")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--image", type=Path, help="image.json for the loaded lean archive")
    target.add_argument("--ci-image-id", help="synthetic only, image ID built from GITHUB_SHA")
    parser.add_argument("--holdout", action="store_true", help="also compare sealed shared formats without OCR")
    args = parser.parse_args()
    try:
        report = compare(args.wheel, args.image, args.holdout, args.ci_image_id)
    except Exception as exc:
        if args.holdout:
            parser.error(f"sealed comparison aborted ({type(exc).__name__})")
        raise
    print(json.dumps(report, indent=2))
    return int(any(outcome != "pass" for outcome in report["cases"].values()))


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        sys.exit(main())
