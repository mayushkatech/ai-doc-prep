"""Read the MS-OGRAPH datasheet (Number and Label records), not plotted pixels."""
import base64
import io
import json
import struct
import subprocess
import zipfile
from pathlib import Path

import olefile

from setup_tika import JAR
from .common import archive, table


def graph_table(data):
    with olefile.OleFileIO(io.BytesIO(data)) as obj:
        stream = obj.openstream("Workbook").read()
    if stream[:6] != bytes.fromhex("090810008006"):
        raise ValueError("Unknown MS Graph workbook version.")
    cells = {}
    pos = 0
    while pos + 4 <= len(stream):
        kind, length = struct.unpack_from("<HH", stream, pos)
        pos += 4
        raw = stream[pos:pos+length]
        pos += length
        if len(raw) != length:
            raise ValueError("Truncated graph stream.")
        if kind not in (3, 4):
            continue
        row, column = struct.unpack_from("<HH", raw)
        if kind == 3:
            number, = struct.unpack_from("<d", raw, 7)
            value = str(int(number)) if number.is_integer() else str(number)
        else:
            length, flags = struct.unpack_from("BB", raw, 7)
            wide = flags & 1
            payload = raw[9:]
            if len(payload) != length * (1 + wide):
                raise ValueError("Unsupported graph label encoding.")
            value = payload.decode("utf-16-le" if wide else "latin-1")
        cells[row, column] = value
    if not cells:
        raise ValueError("Empty graph datasheet.")
    height = max(r for r, _ in cells) + 1
    width = max(c for _, c in cells) + 1
    if height * width > 500000:
        raise ValueError("Graph exceeds 500,000 cells.")
    return table([[cells.get((r, c), "") for c in range(width)] for r in range(height)],
                 part="chart_datasheet")


def ppt_objects(path, mode):
    helper = Path(__file__).resolve().with_name("GraphObjects.java")
    proc = subprocess.run(["java", "-Xmx384m", "--class-path", str(JAR), str(helper), str(path), mode],
                          capture_output=True, timeout=45)
    if proc.returncode:
        raise ValueError("Legacy graph extraction needs a Java development kit with source launch support.")
    for line in proc.stdout.splitlines():
        if not line.startswith((b"graph ", b"picture ", b"preview ", b"layout ", b"excelchart ", b"odpackage ")):
            continue  # POI can also write diagnostic messages to stdout.
        kind, slide, obj, payload = line.split(maxsplit=3)
        meta = {"slide": int(slide)}
        if kind == b"layout":
            yield dict(meta, layout=json.loads(base64.b64decode(payload, validate=True)))
        elif kind == b"graph":
            yield dict(graph_table(base64.b64decode(payload, validate=True)), **meta, object_id=int(obj))
        elif kind == b"excelchart":
            chart = json.loads(base64.b64decode(payload, validate=True))
            owner = dict(meta, object_id=int(obj))
            if chart["title"]:
                yield dict(owner, type="heading", level=1, part="chart_title", text=chart["title"])
            for index, rows in enumerate(chart["series"], 1):
                yield table(rows, **owner, part="chart_series", series=index, series_name=rows[0][1],
                            workbook_digest=chart["workbookDigest"])
        elif kind == b"odpackage":
            from .publications import ET, chart_series
            try:
                with archive(base64.b64decode(payload, validate=True)) as package:
                    if package.read("mimetype") != b"application/vnd.oasis.opendocument.chart":
                        continue
                    root = ET.fromstring(package.read("content.xml"))
                    series = list(chart_series(root, {}))
            except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile):
                continue
            for item in series:
                yield dict(item, **meta, object_id=int(obj))
        elif kind in {b"picture", b"preview"}:
            digest, _, description = payload.partition(b" ")
            if kind == b"preview":
                meta.update(part="object_preview", object_id=int(obj))
            else:
                meta["shape_id"] = int(obj)
                if description:
                    meta["description"] = base64.b64decode(description, validate=True).decode("utf-8")
            yield dict(meta, image_digest=digest.decode("ascii"))


def ppt_media(path):
    return ppt_objects(path, "media")


def slide_supplements(media, records):
    """Associate Tika's separately extracted image text with each actual shape."""
    from .textual import html_elements
    image_records = {}
    paths = {}
    workbook_paths = {}
    for record in records:
        if str(record.get("X-TIKA:embedded_depth")) == "1" and record.get("Content-Type") == "application/vnd.ms-excel":
            workbook_paths.setdefault(record.get("X-TIKA:digest:SHA256"), set()).add(record["X-TIKA:embedded_resource_path"])
        if str(record.get("X-TIKA:embedded_depth")) == "1" and record.get("Content-Type", "").startswith("image/"):
            digest = record.get("X-TIKA:digest:SHA256")
            if digest:
                image_records.setdefault(digest, record)
                paths.setdefault(digest, set()).add(record["X-TIKA:embedded_resource_path"])
    used_paths = set()
    by_slide = {}
    charts = {(item["slide"], item["object_id"]) for item in media if item.get("part") == "chart_series"}
    for item in media:
        slide = by_slide.setdefault(item["slide"], [])
        digest = item.get("image_digest")
        if digest is None:
            if "workbook_digest" in item:
                item = item.copy()
                used_paths.update(workbook_paths.get(item.pop("workbook_digest"), ()))
            slide.append(item)
        elif digest in image_records:
            record = image_records[digest]
            path = record["X-TIKA:embedded_resource_path"]
            used_paths.update(paths[digest])
            if item.get("part") == "object_preview" and (item["slide"], item["object_id"]) in charts:
                continue
            owner = {k: v for k, v in item.items() if k != "image_digest"}
            parsers = record.get("X-TIKA:Parsed-By", [])
            if isinstance(parsers, str):
                parsers = [parsers]
            if any(name.endswith(".TesseractOCRParser") for name in parsers):
                owner["method"] = "ocr"
            slide.extend({"part": path, **el, **owner} for el in html_elements(record.get("X-TIKA:content", "")))
    return by_slide, used_paths


def with_slide_supplements(elements, by_slide):
    pending = iter(sorted(by_slide.items()))
    extra = next(pending, None)
    for item in elements:
        while extra and extra[0] < item.get("slide", 0):
            yield from extra[1]
            extra = next(pending, None)
        yield item
    if extra:
        yield from extra[1]
    for _, blocks in pending:
        yield from blocks
