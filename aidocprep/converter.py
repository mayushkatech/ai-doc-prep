"""Convert a source file into one ordered, semantically marked document."""

import codecs
import json
from collections.abc import Iterable, Iterator, Mapping
from typing import BinaryIO

from .parsers.common import ParseError, Report, StreamedRows, table
from .parsers.engine import DEFAULT_REGISTRY, MAX_BYTES, iter_elements
from .parsers.formatting import document_html
from .parsers.ocr_fields import OCRField
from .parsers.recognition import OCRMode, Recognition
from .parsers.registry import Detector, ParserSpec, Registry

_TEXT = ("txt", "csv", "tsv", "json", "jsonl")
PROFILES = {
    "auto": None,
    "text": _TEXT,
    "tables": ("csv", "tsv", "xlsx", "ods"),
    "lean": (*_TEXT, "xml", "docx"),
}
DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}
_ENCODINGS = {
    "ascii", "utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be",
    "utf-32", "utf-32-le", "utf-32-be", "shift_jis", "cp932", "euc_jp",
    "euc_kr", "gbk", "gb18030", "big5", "koi8-r", "cp437", "cp850",
    *(f"cp{i}" for i in range(1250, 1259)),
    *(f"iso8859-{i}" for i in range(1, 17)),
}


def text_encoding(name: str) -> str:
    """Normalize aliases for supported text encodings, excluding transformation codecs."""
    if isinstance(name, str) and name.strip():
        try:
            encoding = codecs.lookup(name).name
        except (LookupError, ValueError):
            pass
        else:
            if encoding in _ENCODINGS:
                return encoding
    raise ValueError("Unsupported text encoding. Try utf-8, windows-1252 or latin-1.")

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


def _write_json(output: BinaryIO, value, *, strip_outer=False) -> None:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    # Keep UTF-8 conversion bounded even for a single multi-MiB element.
    stop = len(encoded) - int(strip_outer)
    for start in range(int(strip_outer), stop, _JSON_WRITE_CHARS):
        chunk = encoded[start:min(stop, start + _JSON_WRITE_CHARS)]
        _write_bytes(output, chunk.encode("utf-8", "backslashreplace"))


def _row_batches(rows: StreamedRows):
    batch, size = [], 0
    for row in rows:
        batch.append(row)
        size += sum(map(len, row)) + 3 * len(row) + 1
        if len(batch) >= 2048 or size >= _JSON_WRITE_CHARS:
            yield batch
            batch, size = [], 0
    if batch:
        yield batch


def _write_delimited(output: BinaryIO, element: dict) -> None:
    """Preserve the single v1 table and exact JSON order without expanding all rows."""
    rows = element["rows"]
    _write_bytes(output, b'{"type":"table","text":"')
    for index, batch in enumerate(_row_batches(rows)):
        if index:
            _write_bytes(output, b"\\n")
        _write_json(output, "\n".join(" | ".join(row) for row in batch), strip_outer=True)
    _write_bytes(output, b'","rows":[')
    for index, batch in enumerate(_row_batches(rows)):
        if index:
            _write_bytes(output, b",")
        _write_json(output, batch, strip_outer=True)
    _write_bytes(output, b"]")
    for key in ("delimiter", "encoding", "id"):
        _write_bytes(output, f',"{key}":'.encode("ascii"))
        _write_json(output, element[key])
    _write_bytes(output, b"}")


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
            _write_json(output, rows[start:start + batch], strip_outer=True)
        _write_bytes(output, b"]")
    _write_bytes(output, b"}")


class Converter:
    """Convert documents using this instance’s parser registry and OCR policy."""

    def __init__(self, registry: Registry, ocr: OCRMode, preview: bool, *,
                 encoding: str | None = None, delimiter: str | None = None,
                 ocr_fields: Iterable[OCRField] = ()) -> None:
        Recognition(ocr)  # Validate the policy before consuming input.
        self.ocr_fields = tuple(ocr_fields)
        if not all(isinstance(rule, OCRField) for rule in self.ocr_fields):
            raise ValueError("Provide OCRField objects in ocr_fields.")
        if self.ocr_fields and ocr == "off":
            raise ValueError("OCR field checks require OCR to be enabled.")
        if delimiter is not None and delimiter not in DELIMITERS.values():
            raise ValueError("Use a comma, semicolon, tab or pipe character as the delimiter.")
        self.encoding = text_encoding(encoding) if encoding is not None else None
        self.delimiter = delimiter
        self.registry = registry
        self.ocr = ocr
        self.preview = preview

    def _report(self) -> Report:
        return Report(
            encoding=self.encoding,
            delimiter=self.delimiter,
            recognition=Recognition(self.ocr, self.ocr_fields),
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
        _render_tables: list[dict] | None = None,
    ) -> tuple[dict, int]:
        """Write one JSON object to a binary file as each source element becomes available."""
        name = _source_name(name, data)
        report = self._report()
        report.stream_delimited = True
        _write_bytes(output, _DOCUMENT_START)
        count = 0
        for count, el in enumerate(
            ordered_elements(name, data, report, self.registry), 1
        ):
            if count > 1:
                _write_bytes(output, b",\n")
            streamed = isinstance(el.get("rows"), StreamedRows)
            if streamed:
                _write_delimited(output, el)
                if _render_tables is not None:
                    _render_tables.append(el)
            else:
                _write_element(output, el)
            if (
                preview_elements is not None
                and count <= 120
                and output.tell() <= 256 * 1024
            ):
                if streamed:
                    el = table(list(el["rows"]), delimiter=el["delimiter"], encoding=el["encoding"], id=el["id"])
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
    ocr_fields: Iterable[OCRField] = (),
    preview: bool = True,
    profile: str = "auto",
    encoding: str | None = None,
    delimiter: str | None = None,
) -> Converter:
    """Choose a reader profile or format IDs and optional top-level text overrides."""
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("Unknown profile. Choose auto, text, tables or lean.")
    if profile != "auto":
        if formats is not None:
            raise ValueError("Use either formats or a named profile.")
        formats = PROFILES[profile]
    return Converter(Registry(formats, parsers, detectors), ocr, preview,
                     encoding=encoding, delimiter=delimiter, ocr_fields=ocr_fields)


_default = Converter(DEFAULT_REGISTRY, "auto", True)


def convert(name: str, data: bytes, *, preview: bool | None = True) -> dict:
    return _default.convert(name, data, preview=preview)


def write_document(
    name: str,
    data: bytes,
    output: BinaryIO,
    *,
    preview_elements: list[dict] | None = None,
    _render_tables: list[dict] | None = None,
) -> tuple[dict, int]:
    return _default.write_document(
        name, data, output, preview_elements=preview_elements, _render_tables=_render_tables
    )
