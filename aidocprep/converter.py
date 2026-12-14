"""Convert a source file into one ordered, semantically marked document."""

import json
from collections.abc import Iterable, Iterator, Mapping
from typing import BinaryIO

from .parsers.common import ParseError, Report
from .parsers.engine import DEFAULT_REGISTRY, MAX_BYTES, iter_elements
from .parsers.formatting import document_html
from .parsers.recognition import OCRMode, Recognition
from .parsers.registry import Detector, ParserSpec, Registry

__all__ = [
    "DEFAULT_REGISTRY",
    "MAX_BYTES",
    "Converter",
    "ParseError",
    "ParserSpec",
    "Recognition",
    "Registry",
    "Report",
    "convert",
    "create_converter",
    "document_html",
    "iter_elements",
    "json",
    "metadata",
    "ordered_elements",
    "saved_elements",
    "write_document",
]


def ordered_elements(
    name: str, data: bytes, report: Report, registry: Registry = DEFAULT_REGISTRY
) -> Iterator[dict]:
    for index, element in enumerate(
        iter_elements(name, data, report, registry=registry), 1
    ):
        yield dict(element, id=f"e{index}")


def metadata(name: str, report: Report) -> dict:
    return {
        "schema_version": "1.0",
        "source": name,
        "format": report.format,
        "parser": report.parser,
        "status": "partial" if report.partial else "complete",
        "warnings": report.warnings,
        **({"title": report.title} if report.title else {}),
    }


_DOCUMENT_START = b'{"elements":[\n'
_METADATA_FIELDS = ("schema_version", "source", "format", "parser", "status", "warnings", "title")


def _check_element(element: dict, index: int) -> None:
    if not isinstance(element, dict) or element.get("id") != f"e{index}":
        raise ValueError(f"Expected document element e{index} in reading order.")
    kind = element.get("type")
    if not isinstance(kind, str) or not kind or not isinstance(element.get("text"), str):
        raise ValueError(f"Invalid type or text for document element e{index}.")
    if kind == "heading" and (type(element.get("level")) is not int or element["level"] < 1):
        raise ValueError(f"Invalid heading level for document element e{index}.")
    if kind == "table":
        rows = element.get("rows")
        if not isinstance(rows, list) or any(
            not isinstance(row, list) or any(not isinstance(cell, str) for cell in row) for row in rows
        ):
            raise ValueError(f"Invalid table rows for document element e{index}.")


def _check_metadata(meta: Mapping) -> None:
    if (not isinstance(meta, Mapping) or meta.get("schema_version") != "1.0"
            or not all(isinstance(meta.get(key), str) for key in ("source", "format", "parser"))
            or not isinstance(meta.get("title", ""), str)
            or meta.get("status") not in ("complete", "partial")
            or not isinstance(meta.get("warnings"), list)
            or not all(isinstance(item, str) for item in meta["warnings"])):
        raise ValueError("Invalid document metadata.")


def saved_elements(output: BinaryIO, *, expected_meta: Mapping | None = None) -> Iterator[dict]:
    """Replay write_document output. Exhaust the iterator to validate the trailer."""
    output.seek(0)
    if output.readline().replace(b"\r\n", b"\n") != _DOCUMENT_START:
        raise ValueError("Invalid or missing document header.")
    # On Windows TemporaryFile's iterator retains the last line across yields.
    more = True
    index = 0
    while more:
        line = output.readline().decode("utf-8")
        if not line.endswith("\n"):
            raise ValueError("Incomplete document element.")
        more = line.endswith((",\n", ",\r\n"))
        if more:
            line = line.rstrip("\r\n")[:-1]
        element = json.loads(line)
        # Drop the serialized copy before the consumer starts rendering a table.
        del line
        index += 1
        _check_element(element, index)
        yield element
        del element

    trailer = output.readline().decode("utf-8")
    if not trailer.startswith("],"):
        raise ValueError("Invalid or missing document trailer.")
    meta = json.loads("{" + trailer[2:])
    _check_metadata(meta)
    if "elements" in meta:
        raise ValueError("Invalid document metadata.")
    if output.read(1) != b"":
        raise ValueError("Unexpected data after document trailer.")
    if expected_meta is not None and any(meta.get(k) != expected_meta.get(k) for k in _METADATA_FIELDS):
        raise ValueError("Supplied metadata does not match the saved document.")


_USE_DEFAULT = object()
_JSON_WRITE_CHARS = 64 * 1024


def _write_bytes(output: BinaryIO, data: bytes) -> None:
    if output.write(data) != len(data):
        raise OSError("Incomplete write of document output.")


def _source_name(name: str, data: bytes) -> str:
    if not isinstance(name, str):
        raise TypeError("name must be a string. For a pathlib.Path, pass path.name.")
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes. Use path.read_bytes() or encode your text.")
    return name.replace("\\", "/").rsplit("/", 1)[-1]


def _write_json(output: BinaryIO, value, *, strip_array=False) -> None:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    # Keep UTF-8 conversion bounded even for a single multi-MiB element.
    stop = len(encoded) - int(strip_array)
    for start in range(int(strip_array), stop, _JSON_WRITE_CHARS):
        chunk = encoded[start:min(stop, start + _JSON_WRITE_CHARS)]
        _write_bytes(output, chunk.encode("utf-8", "backslashreplace"))


def _write_element(output: BinaryIO, element: dict) -> None:
    # Avoid holding one encoded copy of both a large table and its text projection.
    rows = element.get("rows")
    batch = 2048
    if not isinstance(rows, list) or len(rows) <= batch or not all(isinstance(k, str) for k in element):
        _write_json(output, element)
        return
    _write_bytes(output, b"{")
    for index, (key, value) in enumerate(element.items()):
        if index:
            _write_bytes(output, b",")
        _write_json(output, key)
        _write_bytes(output, b":")
        if key != "rows":
            _write_json(output, value)
            continue
        _write_bytes(output, b"[")
        for start in range(0, len(rows), batch):
            if start:
                _write_bytes(output, b",")
            _write_json(output, rows[start:start + batch], strip_array=True)
        _write_bytes(output, b"]")
    _write_bytes(output, b"}")


class Converter:
    """Convert documents using this instance’s parser registry and OCR policy."""

    def __init__(self, registry: Registry, ocr: OCRMode, preview: bool) -> None:
        Recognition(ocr)  # Validate the policy before consuming input.
        self.registry = registry
        self.ocr = ocr
        self.preview = preview

    def _report(self) -> Report:
        return Report(
            recognition=Recognition(self.ocr),
            restrict_legacy=self.registry.restricted or self.registry.custom_dispatch,
        )

    def convert(self, name: str, data: bytes, *, preview=_USE_DEFAULT) -> dict:
        """Return a document and include the HTML preview when enabled."""
        name = _source_name(name, data)
        report = self._report()
        elements = list(ordered_elements(name, data, report, self.registry))
        document = dict(metadata(name, report), elements=elements)
        include_preview = self.preview if preview is _USE_DEFAULT else preview
        if include_preview:
            document["document_html"] = document_html(
                name, elements, document["status"], report.warnings
            )
        return document

    def write_document(
        self,
        name: str,
        data: bytes,
        output: BinaryIO,
        *,
        preview_elements: list[dict] | None = None,
    ) -> tuple[dict, int]:
        """Write one JSON object to a binary file as each source element becomes available."""
        name = _source_name(name, data)
        report = self._report()
        _write_bytes(output, _DOCUMENT_START)
        count = 0
        for count, el in enumerate(
            ordered_elements(name, data, report, self.registry), 1
        ):
            if count > 1:
                _write_bytes(output, b",\n")
            _write_element(output, el)
            if (
                preview_elements is not None
                and count <= 120
                and output.tell() <= 256 * 1024
            ):
                preview_elements.append(el)
        _write_bytes(output, b"\n],")
        meta = metadata(name, report)
        header = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
        _write_bytes(output, header[1:].encode("utf-8", "backslashreplace"))
        return meta, count


def create_converter(
    formats: str | Iterable[str] | None = None,
    *,
    parsers: Mapping[str, ParserSpec] | None = None,
    detectors: Iterable[Detector] = (),
    ocr: OCRMode = "auto",
    preview: bool = True,
) -> Converter:
    """Build a converter from format IDs, ParserSpec overrides and (format, predicate) detectors."""
    return Converter(Registry(formats, parsers, detectors), ocr, preview)


_default = Converter(DEFAULT_REGISTRY, "auto", True)


def convert(name: str, data: bytes, *, preview: bool | None = True) -> dict:
    return _default.convert(name, data, preview=preview)


def write_document(
    name: str,
    data: bytes,
    output: BinaryIO,
    *,
    preview_elements: list[dict] | None = None,
) -> tuple[dict, int]:
    return _default.write_document(
        name, data, output, preview_elements=preview_elements
    )
