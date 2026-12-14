from dataclasses import dataclass

from .._readers import docker_hint
from .common import STANDARD_BYTES, ParseError, Report, StreamedRows, extension
from .detect import ALIASES, LARGE_FORMAT_MESSAGE, detect
from .ocr_fields import review_element
from .recognition import REVIEW_THRESHOLD
from .registry import BUILTINS, IMAGES, ParseContext, Registry

MAX_BYTES = 256 * 1024 * 1024
DEFAULT_REGISTRY = Registry(None, None, ())


@dataclass
class Budget:
    files: int = 0
    bytes: int = 0


def _missing_reader(fmt, module):
    if hint := docker_hint(fmt):
        return hint
    install = 'python -m pip install "aidocprep[full]"'
    if fmt == "pdf" and module in {"zxingcpp", "rapidocr", "onnxruntime", "cv2", "numpy", "tifffile"}:
        return (f"Missing PDF OCR dependency {module!r}. Run {install}, install Tesseract on PATH "
                "and run python -m setup_ocr. Use --ocr off for native text only. Scans will be skipped.")
    if fmt == "pdf":
        return (f"Missing dependency {module!r}. For native PDF text and tables run "
                'python -m pip install "aidocprep[pdf]". For scans install "aidocprep[full]" and Tesseract.')
    return f"Missing dependency {module!r}. Run {install} or install requirements.txt in a checkout."


def iter_elements(name, data, report, budget=None, depth=0, *, registry=DEFAULT_REGISTRY, loaded=None):
    if loaded is None:
        loaded = {}
    if not data:
        raise ParseError("empty", "The file is empty.")
    if len(data) > (STANDARD_BYTES if depth else MAX_BYTES):
        raise ParseError("limit", "Nested file exceeds 20 MB." if depth else "Choose a file up to 256 MB.")
    budget = budget or Budget()
    if depth > 4 or budget.files >= 100 or (depth and budget.bytes + len(data) > 80 * 1024 * 1024):
        raise ParseError("limit", "Nested document depth, file count or byte limit reached.")
    budget.files += 1
    # Capture this file's traversal number before entering any further children.
    # Distinct ZIP members and email attachments can share the same name and data.
    source_entry = budget.files
    budget.bytes += len(data)
    emitted = has_ocr = uncertain = False
    fmt = None

    def child(child_name, blob, *, encoding=None):
        sub = report.child_report()
        sub.encoding = encoding
        try:
            for record in iter_elements(child_name, blob, sub, budget, depth + 1, registry=registry, loaded=loaded):
                yield {**record, "source_path": [child_name, *record.get("source_path", [])],
                       "source_format": record.get("source_format", sub.format)}
        except ParseError as exc:
            report.skip(f"{child_name} ({exc.code}): {exc}")
            return
        report.partial |= sub.partial
        for warning in sub.warnings:
            if len(report.warnings) < 200:
                report.warnings.append(f"{child_name}: {warning}")

    try:
        large_input = len(data) > STANDARD_BYTES
        fmt = detect(name, data, large_workbook=depth == 0, large_input=large_input,
                     registry=registry, encoding=report.encoding, selected_delimiter=report.delimiter)
        if large_input and fmt not in IMAGES and fmt not in {"pdf", "xlsx"}:
            raise ParseError("limit", LARGE_FORMAT_MESSAGE, fmt)
        ext = extension(name)
        match_format = fmt.split(";", 1)[0]
        if ext and ALIASES.get(ext, ext) != match_format:
            report.warnings.append(f"Detected {fmt.upper()} content in a file named .{ext}.")
        spec = registry.resolve(fmt)
        report.format, report.parser = fmt, spec.name
        if fmt in IMAGES and spec is BUILTINS[fmt] and report.recognition.mode != "auto":
            report.parser = "custom-ocr" if report.recognition.custom else "image"
        if fmt not in loaded:
            loaded[fmt] = spec.load()
        context = ParseContext(name, fmt, report, child, depth == 0)
        stream = loaded[fmt](data, context)
        # Built-in raster readers check fields while pixel coordinates are still available.
        checked_raster = (fmt in IMAGES or fmt in {"pdf", "pptx", "odp"}) and spec is BUILTINS.get(fmt)
        for el in stream:
            structural = "xml_content" in el or "notebook_cell" in el or el["type"] in {"notebook", "page", "slide", "image", "connector"} or "cells" in el
            if structural or el.get("ocr_field_checks") or isinstance(el.get("rows"), StreamedRows) or el["text"].strip():
                emitted = True
                if report.recognition.fields and not checked_raster and "source_path" not in el:
                    el = review_element(el, report.recognition.fields)
                has_ocr |= el.get("method") == "ocr"
                if not uncertain:
                    uncertain = bool(el.get("ocr_review")) or el.get("ocr_confidence", 100) < REVIEW_THRESHOLD or any(
                        v is not None and v < REVIEW_THRESHOLD for row in el.get("cell_ocr_confidence", []) for v in row)
                if depth and fmt in {"xlsx", "ods"} and el["type"] == "table" and "sheet" in el:
                    el = {**el, "source_entry": source_entry}
                yield el
    except ParseError as exc:
        hint = docker_hint(exc.fmt or fmt) if exc.code == "dependency" else None
        if not emitted:
            if hint:
                raise ParseError(exc.code, hint, exc.fmt or fmt) from exc
            exc.fmt = exc.fmt or fmt
            raise
        report.skip(hint or str(exc))
    except ModuleNotFoundError as exc:
        reason = _missing_reader(fmt, exc.name)
        if not emitted:
            raise ParseError("dependency", reason, fmt) from exc
        report.skip(reason)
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
    if fmt == "pdf" and spec is BUILTINS["pdf"]:
        report.warnings.append("PDF inline typography is not preserved.")
    if has_ocr:
        report.warnings.append("OCR provides recognized text. Visual formatting such as strikethrough is unavailable in OCR text.")


def parse(name, data, budget=None, depth=0):
    report = Report()
    elements = list(iter_elements(name, data, report, budget, depth))
    return report.format, report.parser, elements, report
