import hashlib
import json
import shutil
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from setup_tika import JAR

from .common import ParseError, paragraphs


def metafile_elements(fmt, data, report):
    from .visual import image_elements

    native = []
    if not report.restrict_legacy and report.recognition.mode == "auto":
        native = [el for el in tika(fmt, data, report) if el["text"].strip()]
    elif report.recognition.mode == "off":
        report.skip(f"OCR disabled for embedded {fmt.upper()} drawing.")
        yield {"type": "image", "text": "", "image_format": fmt, "ocr_status": "disabled"}
        return
    if native:
        yield from native
        return
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / ("drawing." + fmt)
        output = Path(tmp) / "drawing.png"
        source.write_bytes(data)
        try:
            subprocess.run(["java", "-Xmx256m", "-Djava.awt.headless=true", "-cp", str(JAR),
                            str(Path(__file__).with_name("MetafileRaster.java")), str(source), str(output)],
                           capture_output=True, check=True, timeout=30)
            items = list(image_elements(output.read_bytes(), report, embedded=True))
        except (subprocess.SubprocessError, OSError, ValueError):
            report.skip(f"Could not render embedded {fmt.upper()} drawing.")
            items = []
        for item in items or [{"type": "image", "text": ""}]:
            yield {**item, "image_format": fmt, "image_sha256": hashlib.sha256(data).hexdigest()}


def identify_binary(data):
    if not JAR.is_file() or not shutil.which("java"):
        raise ParseError("unsupported", "Unrecognized binary. Install the Java compatibility reader for additional detection.")
    try:
        result = subprocess.run(["java", "-Xmx192m", "-jar", str(JAR), "-d", "-"],
                                check=False, input=data, capture_output=True, timeout=20)
    except subprocess.TimeoutExpired as exc:
        raise ParseError("limit", "Binary format detection timed out.") from exc
    mime = result.stdout.decode("ascii", "replace").strip().lower()
    if result.returncode or not mime.startswith(("text/", "application/", "model/")) or mime == "application/octet-stream":
        raise ParseError("unsupported", f"No readable document type identified ({mime or 'unknown'}).")
    return mime


def tika(fmt, data, report, child=None):
    if fmt == "application/vnd.wordperfect; version=4.2":
        tool = shutil.which("wpd2text")
        if not tool:
            raise ParseError("dependency", "Install libwpd's wpd2text to read WordPerfect 4.2 documents.", fmt)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.wpd"
            path.write_bytes(data)
            try:
                result = subprocess.run([tool, str(path)], check=False, capture_output=True, timeout=60)
            except subprocess.TimeoutExpired as exc:
                raise ParseError("limit", "WordPerfect conversion timed out.", fmt) from exc
            if result.returncode:
                raise ParseError("damaged", "The WordPerfect reader could not decode the document.", fmt)
            yield from paragraphs(result.stdout.decode("utf-8", "replace"))
        return
    if report.restrict_legacy or report.recognition.mode != "auto":
        raise ParseError("unsupported", "The Tika reader requires the default unrestricted parser and OCR configuration.", fmt)
    from .graph import ppt_objects, slide_supplements, with_slide_supplements
    from .textual import html_elements

    if not JAR.is_file() or not shutil.which("java"):
        raise ParseError("dependency", "Install Java 17+ and run python setup_tika.py for this format.")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / ("input.bin" if "/" in fmt else "input." + fmt)
        path.write_bytes(data)
        try:
            process = subprocess.run(["java", "-Xmx384m", "-Djava.awt.headless=true", "-Dfile.encoding=UTF-8", "-jar", str(JAR),
                                      *(["--digest=sha256"] if fmt == "ppt" else []), "-J", "-x", str(path)],
                                     check=False, cwd=tmp, capture_output=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            raise ParseError("limit", "The compatibility parser exceeded its 60-second limit.") from exc
        try:
            records = json.loads(process.stdout)
        except (ValueError, UnicodeError) as exc:
            raise ParseError("damaged", "Apache Tika could not extract this document.") from exc
        media = []
        slide_layout = {}
        stories = None
        wp_elements = None
        if (fmt.startswith("application/vnd.wordperfect") and len(records) == 1 and not process.returncode
                and not any("exception" in k.lower() for k in records[0])):
            from .wordperfect import enrich, restore_split_paragraphs
            body = list(html_elements(records[0].get("X-TIKA:content", ""), fmt))
            try:
                wp_elements = enrich(data, body, tmp)
            except (ValueError, IndexError, struct.error, OSError, subprocess.SubprocessError):
                wp_elements = body
            wp_elements = restore_split_paragraphs(data, wp_elements)
        if fmt == "doc" and not process.returncode and records:
            from .legacy_word import attach_stories, read_stories
            try:
                stories = read_stories(path)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass  # Rendered text is still available on Java runtimes without a source launcher.
        if fmt == "ppt" and records and not process.returncode:
            has_media = any(r.get("Content-Type") in {"application/vnd.ms-graph", "application/vnd.ms-excel",
                                                      "application/x-tika-msoffice"}
                            or r.get("Content-Type", "").startswith("image/") for r in records)
            try:
                for item in ppt_objects(path, "layout-and-media" if has_media else "layout-only"):
                    if "layout" in item:
                        slide_layout[item["slide"]] = item["layout"]
                    else:
                        media.append(item)
            except (OSError, ValueError, struct.error, subprocess.TimeoutExpired) as exc:
                if has_media:
                    report.skip(f"Slide media details unavailable: {exc}")
    by_slide, attached_images = slide_supplements(media, records) if media else ({}, set())
    missing_graph = (sum(r.get("Content-Type") == "application/vnd.ms-graph" for r in records)
                     > sum(m.get("part") == "chart_datasheet" for m in media))
    grid = {}
    if fmt in {"xls", "xlsb"}:
        from .legacy_sheets import biff8, biff12
        try:
            grid = {name: (cells, meta) for name,cells,meta in (biff8(data) if fmt=="xls" else biff12(data))}
        except (ValueError, KeyError, IndexError, OSError, struct.error):
            report.skip("Native legacy workbook details were unavailable. Retained rendered tables.")
    attached = set()
    fallback_body = False
    fallback_attachments = []
    if fmt == "msg" and child is not None:
        from .msg_properties import outlook
        for elem in outlook(data, child, report):
            if elem is None:
                fallback_body = True
            elif "tika_attachment" in elem:
                fallback_attachments.append("/"+elem["tika_attachment"])
            else:
                yield elem
    for record in records:
        used = record.get("X-TIKA:Parsed-By", [])
        if isinstance(used, str):
            used = [used]
        if any(p.endswith(".EmptyParser") for p in used):
            if record.get("Content-Type") == "application/vnd.ms-graph" and not missing_graph:
                continue
            report.skip(f"No content reader for {record.get('Content-Type', fmt)}.")
            continue
        errors = [str(v).lower() for k, v in record.items() if "exception" in k.lower()]
        if any("encrypt" in reason or "password" in reason for reason in errors):
            raise ParseError("encrypted", "This document requires a password.")
        part = record.get("X-TIKA:embedded_resource_path", "body")
        if errors or process.returncode:
            report.skip(f"Apache Tika reported incomplete extraction in {part}.")
        if part in attached_images:
            continue
        elements = html_elements(record.get("X-TIKA:content", ""), fmt if part == "body" else None,
                                 slide_layout=slide_layout if part == "body" else None)
        if wp_elements is not None and part == "body":
            elements = wp_elements
        if by_slide and part == "body":
            elements = with_slide_supplements(elements, by_slide)
        if stories is not None and part == "body":
            elements = attach_stories(elements, stories)
        for element in elements:
            if fmt == "msg" and child is not None:
                if part == "body":
                    if not fallback_body or element["type"] in {"field","heading"}:
                        continue
                elif not any(part == name or part.startswith(name+"/") for name in fallback_attachments):
                    continue
            sheet = element.get("sheet")
            if element["type"] == "table" and part == "body" and sheet in grid and sheet not in attached:
                element["cells"] = grid[sheet][0]
                attached.add(sheet)
            yield {"part": part, **element}
    for sheet,(cells,metadata) in grid.items():
        if sheet not in attached and cells:
            from .common import table
            yield table([[c["value"] for c in cells]], sheet=sheet, cells=cells, part="body")
        yield from metadata
