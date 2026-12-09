"""Convert a source file into one ordered, semantically marked document."""
import json

from parsers.common import ParseError, Report
from parsers.engine import MAX_BYTES, iter_elements
from parsers.formatting import document_html


def ordered_elements(name, data, report):
    for index, element in enumerate(iter_elements(name, data, report), 1):
        element["id"] = f"e{index}"
        yield element


def metadata(name, report):
    return {"schema_version": "1.0", "source": name, "format": report.format, "parser": report.parser,
            "status": "partial" if report.partial else "complete", "warnings": report.warnings,
            **({"title": report.title} if report.title else {})}


def write_document(name, data, output, *, preview_elements=None):
    """Write one JSON object to a binary file as each source element becomes available."""
    name = name.replace(chr(92), "/").rsplit("/", 1)[-1]
    report = Report()
    output.write(b'{"elements":[\n')
    count = 0
    for count, el in enumerate(ordered_elements(name, data, report), 1):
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


def saved_elements(output):
    """Read back elements from write_document's single-line-per-element encoding."""
    output.seek(0)
    output.readline()
    for line in output:
        if line.startswith(b']'):
            return
        yield json.loads(line.rstrip(b'\r\n').removesuffix(b','))


def convert(name, data, *, preview=True):
    name = name.replace(chr(92), "/").rsplit("/", 1)[-1]
    report = Report()
    elements = list(ordered_elements(name, data, report))
    document = dict(metadata(name, report), elements=elements)
    if preview:
        document["document_html"] = document_html(name, elements, document["status"], report.warnings)
    return document
