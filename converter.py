"""Convert a source file into one ordered, semantically marked document."""

import json
from collections.abc import Iterable, Iterator, Mapping
from typing import BinaryIO

from parsers.common import ParseError, Report
from parsers.engine import DEFAULT_REGISTRY, MAX_BYTES, iter_elements
from parsers.formatting import document_html
from parsers.recognition import OCRMode, Recognition
from parsers.registry import Detector, ParserSpec, Registry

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


def saved_elements(output: BinaryIO) -> Iterator[dict]:
    """Read back elements from write_document's single-line-per-element encoding."""
    output.seek(0)
    output.readline()
    for line in output:
        if line.startswith(b"]"):
            return
        yield json.loads(line.rstrip(b"\r\n").removesuffix(b","))


_USE_DEFAULT = object()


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
        name = name.replace("\\", "/").rsplit("/", 1)[-1]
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
        name = name.replace("\\", "/").rsplit("/", 1)[-1]
        report = self._report()
        output.write(b'{"elements":[\n')
        count = 0
        for count, el in enumerate(
            ordered_elements(name, data, report, self.registry), 1
        ):
            if count > 1:
                output.write(b",\n")
            output.write(
                json.dumps(el, ensure_ascii=False, separators=(",", ":")).encode(
                    "utf-8", "backslashreplace"
                )
            )
            if (
                preview_elements is not None
                and count <= 120
                and output.tell() <= 256 * 1024
            ):
                preview_elements.append(el)
        output.write(b"\n],")
        meta = metadata(name, report)
        header = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
        output.write(header[1:].encode("utf-8", "backslashreplace"))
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
