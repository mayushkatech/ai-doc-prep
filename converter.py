"""Convert a source file into one ordered, semantically marked document."""
import json

from parsers.common import ParseError as ParseError, Report
from parsers.engine import DEFAULT_REGISTRY, MAX_BYTES as MAX_BYTES, iter_elements
from parsers.formatting import document_html
from parsers.registry import ParserSpec as ParserSpec, Registry
from parsers.recognition import Recognition


def ordered_elements(name, data, report, registry=DEFAULT_REGISTRY):
    for index, element in enumerate(iter_elements(name, data, report, registry=registry), 1):
        yield dict(element, id=f"e{index}")


def metadata(name, report):
    return {"schema_version": "1.0", "source": name, "format": report.format, "parser": report.parser,
            "status": "partial" if report.partial else "complete", "warnings": report.warnings,
            **({"title": report.title} if report.title else {})}


def saved_elements(output):
    """Read back elements from write_document's single-line-per-element encoding."""
    output.seek(0)
    output.readline()
    for line in output:
        if line.startswith(b']'):
            return
        yield json.loads(line.rstrip(b'\r\n').removesuffix(b','))


_USE_DEFAULT = object()


class Converter:
    def __init__(self, registry, ocr, preview):
        Recognition(ocr)  # Validate the policy before consuming input.
        self.registry = registry
        self.ocr = ocr
        self.preview = preview

    def _report(self):
        return Report(recognition=Recognition(self.ocr),
                      restrict_legacy=self.registry.restricted or self.registry.custom_dispatch)

    def convert(self, name, data, *, preview=_USE_DEFAULT):
        name = name.replace(chr(92), "/").rsplit("/", 1)[-1]
        report = self._report()
        elements = list(ordered_elements(name, data, report, self.registry))
        document = dict(metadata(name, report), elements=elements)
        include_preview = self.preview if preview is _USE_DEFAULT else preview
        if include_preview:
            document["document_html"] = document_html(name, elements, document["status"], report.warnings)
        return document

    def write_document(self, name, data, output, *, preview_elements=None):
        """Write one JSON object to a binary file as each source element becomes available."""
        name = name.replace(chr(92), "/").rsplit("/", 1)[-1]
        report = self._report()
        output.write(b'{"elements":[\n')
        count = 0
        for count, el in enumerate(ordered_elements(name, data, report, self.registry), 1):
            if count > 1:
                output.write(b',\n')
            output.write(json.dumps(el, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "backslashreplace"))
            if preview_elements is not None and count <= 120 and output.tell() <= 256 * 1024:
                preview_elements.append(el)
        output.write(b'\n],')
        meta = metadata(name, report)
        header = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
        output.write(header[1:].encode("utf-8", "backslashreplace"))
        return meta, count


def create_converter(formats=None, *, parsers=None, detectors=(), ocr="auto", preview=True):
    """Build a converter from format IDs, ParserSpec overrides and (format, predicate) detectors."""
    return Converter(Registry(formats, parsers, detectors), ocr, preview)


_default = Converter(DEFAULT_REGISTRY, "auto", True)


def convert(name, data, *, preview=True):
    return _default.convert(name, data, preview=preview)


def write_document(name, data, output, *, preview_elements=None):
    return _default.write_document(name, data, output, preview_elements=preview_elements)
