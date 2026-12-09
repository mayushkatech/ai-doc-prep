from dataclasses import dataclass

from .common import STANDARD_BYTES, ParseError, Report, extension
from .containers import email_elements, zip_members
from .detect import ALIASES, LARGE_FORMAT_MESSAGE, detect
from .legacy import tika
from .notebook import notebook
from .office import presentation, word, workbook
from .publications import epub, opendocument
from .textual import parse_text
from .visual import image_elements, pdf

MAX_BYTES = 256 * 1024 * 1024
TEXT = {"txt", "md", "csv", "tsv", "json", "jsonl", "xml", "html", "rtf"}
IMAGES = {"jpeg", "png", "webp", "gif", "bmp", "tiff", "heic"}
LEGACY = {"doc", "xls", "ppt", "msg", "xlsb"}
CONTAINERS = {"zip": zip_members, "eml": email_elements, "ipynb": notebook}
NATIVE = {"pdf": pdf, "xlsx": workbook, "pptx": presentation, "epub": epub}


@dataclass
class Budget:
    files: int = 0
    bytes: int = 0


def iter_elements(name, data, report, budget=None, depth=0):
    if not data:
        raise ParseError("empty", "The file is empty.")
    if len(data) > (STANDARD_BYTES if depth else MAX_BYTES):
        raise ParseError("limit", "Nested file exceeds 20 MB." if depth else "Choose a file up to 256 MB.")
    budget = budget or Budget()
    if depth > 4 or budget.files >= 100 or (depth and budget.bytes + len(data) > 80 * 1024 * 1024):
        raise ParseError("limit", "Nested document depth, file count or byte limit reached.")
    budget.files += 1
    budget.bytes += len(data)
    emitted = has_ocr = uncertain = False
    fmt = None

    def child(child_name, blob):
        sub = Report()
        try:
            for record in iter_elements(child_name, blob, sub, budget, depth + 1):
                record["source_path"] = [child_name, *record.get("source_path", [])]
                record.setdefault("source_format", sub.format)
                yield record
        except ParseError as exc:
            report.skip(f"{child_name} ({exc.code}): {exc}")
            return
        report.partial |= sub.partial
        for warning in sub.warnings:
            if len(report.warnings) < 200:
                report.warnings.append(f"{child_name}: {warning}")

    try:
        large_input = len(data) > STANDARD_BYTES
        fmt = detect(name, data, large_workbook=depth == 0, large_input=large_input)
        if large_input and fmt not in IMAGES and fmt not in {"pdf", "xlsx"}:
            raise ParseError("limit", LARGE_FORMAT_MESSAGE, fmt)
        ext = extension(name)
        match_format = fmt.split(";", 1)[0]
        if ext and ALIASES.get(ext, ext) != match_format:
            report.warnings.append(f"Detected {fmt.upper()} content in a file named .{ext}.")
        if fmt in CONTAINERS:
            parser = "aidocprep-container"
            stream = CONTAINERS[fmt](data, report, child)
        elif fmt in {"org", "rst"}:
            from .org_rst import outline_document
            parser = "pandoc"
            stream = outline_document(fmt, data, report)
        elif fmt in TEXT:
            parser = "aidocprep-text"
            stream = parse_text(fmt, data, report)
        elif fmt in IMAGES:
            parser = "tesseract"
            stream = image_elements(data, report)
        elif fmt == "docx":
            parser = "wordprocessingml"
            stream = word(data, report, child)
        elif fmt in {"odt", "ods", "odp"}:
            parser = "opendocument"
            stream = opendocument(fmt, data, report)
        elif fmt in NATIVE:
            parser = {"pdf": "pdfplumber", "xlsx": "spreadsheetml", "pptx": "python-pptx", "epub": "epub-spine"}[fmt]
            if fmt == "xlsx":
                stream = workbook(data, report, large_workbook=depth == 0)
            elif fmt == "pptx":
                stream = presentation(data, report, child)
            else:
                stream = NATIVE[fmt](data, report)
        elif fmt in LEGACY or "/" in fmt:
            parser = "libwpd" if fmt == "application/vnd.wordperfect; version=4.2" else "apache-tika"
            stream = tika(fmt, data, report, child)
        else:
            raise ParseError("unsupported", "No parser registered for this format.", fmt)
        report.format, report.parser = fmt, parser
        for el in stream:
            structural = "xml_content" in el or "notebook_cell" in el or el["type"] in {"notebook", "page", "slide", "image", "connector"} or "cells" in el
            if structural or el["text"].strip():
                emitted = True
                has_ocr |= el.get("method") == "ocr"
                if not uncertain:
                    uncertain = bool(el.get("ocr_review")) or el.get("ocr_confidence", 100) < 60 or any(
                        v is not None and v < 60 for row in el.get("cell_ocr_confidence", []) for v in row)
                yield el
    except ParseError as exc:
        if not emitted:
            exc.fmt = exc.fmt or fmt
            raise
        report.skip(str(exc))
    except Exception as exc:
        # Third-party readers use different exception classes for malformed files.
        # Normalize at the boundary and keep all elements yielded before failure.
        if isinstance(exc, (MemoryError, SystemError)):
            raise
        encrypted = isinstance(exc, RuntimeError) and "password" in str(exc).lower()
        reason = "This file is encrypted." if encrypted else f"Unable to read {fmt or 'document'} content ({type(exc).__name__})."
        if not emitted:
            raise ParseError("encrypted" if encrypted else "damaged", reason, fmt) from exc
        report.skip(reason)
    if not emitted:
        detail = " ".join(report.warnings[:3])
        raise ParseError("no_content", ("No readable document content. " + detail).strip(), fmt)
    if uncertain:
        report.warnings.append("Some OCR readings need review. Check the flagged words in ocr_review against the original.")
    if fmt == "pdf":
        report.warnings.append("PDF inline typography is not preserved.")
    if has_ocr:
        report.warnings.append("OCR provides recognized text. Visual formatting such as strikethrough is unavailable in OCR text.")


def parse(name, data, budget=None, depth=0):
    report = Report()
    elements = list(iter_elements(name, data, report, budget, depth))
    return report.format, report.parser, elements, report
