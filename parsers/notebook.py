"""Read saved notebook cells and their outputs in file order."""
import base64
import hashlib
import io
import json
import re
from xml.etree.ElementTree import ParseError as XMLParseError

from .common import decode
from .textual import html_elements, markdown_renderer


def multiline(value):
    if isinstance(value, list) and all(isinstance(line, str) for line in value):
        value = "".join(value)
    if not isinstance(value, str):
        raise ValueError("expected text or an array of lines")
    if re.search(r"[\ud800-\udfff]", value):
        value = value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return value


def display(bundle, child, report, position):
    # Representations within a MIME bundle describe the same saved output.
    if not isinstance(bundle, dict):
        raise ValueError("expected a MIME bundle")
    disabled_images = []
    for mime in ("text/html", "text/markdown", "application/json", "text/latex",
                 "image/png", "image/jpeg", "application/javascript", "text/plain",
                 "image/svg+xml", *(k for k in bundle if k.endswith("+json"))):
        if mime not in bundle:
            continue
        value = bundle[mime]
        try:
            if mime in {"text/html", "text/markdown"}:
                markup = multiline(value)
                if mime == "text/markdown":
                    markup = markdown_renderer().render(markup)
                items = html_elements(markup)
            elif mime == "image/svg+xml":
                from defusedxml import ElementTree as ET
                root = ET.fromstring(multiline(value))
                items = [{"type": "image", "text": " ".join("".join(n.itertext()) for n in root.iter()
                          if n.tag.rsplit("}", 1)[-1] in {"text", "title", "desc"}),
                          "image_format": "svg"}]
            elif mime.startswith("image/"):
                image = base64.b64decode("".join(multiline(value).split()), validate=True)
                items = list(child(position + "." + mime.split("/")[1], image))
                if not items and "text/plain" not in bundle:
                    from PIL import Image
                    with Image.open(io.BytesIO(image)) as picture:
                        picture.verify()
                        items = [{"type": "image", "text": "", "width": picture.width, "height": picture.height,
                                  "sha256": hashlib.sha256(image).hexdigest()}]
            elif mime == "application/json" or mime.endswith("+json"):
                items = [{"type": "record", "text": json.dumps(value, ensure_ascii=False)}]
            else:
                items = [{"type": "code" if mime == "application/javascript" else "paragraph",
                          "text": multiline(value)}]
            found = False
            for item in items:
                if item.get("ocr_status") == "disabled" and not item["text"]:
                    if not disabled_images or disabled_images[0]["mime_type"] == mime:
                        disabled_images.append(dict(item, mime_type=mime))
                    continue
                if item["text"].strip() or item["type"] == "image":
                    yield dict(item, mime_type=mime)
                    found = True
            if found:
                return
        except (ValueError, TypeError, OSError, XMLParseError):
            report.skip(f"Unreadable {mime} representation at {position}.")
    if disabled_images:
        yield from disabled_images
        return
    report.skip(f"No readable representation at {position} ({', '.join(bundle)}).")


def output_elements(output, report, child, position):
    kind = output["output_type"]
    if kind == "stream":
        yield {"type": "code", "text": multiline(output["text"]), "stream": output.get("name")}
    elif kind == "error":
        lines = output.get("traceback") or []
        message = "\n".join(lines) if lines else ": ".join(filter(None, [output.get("ename"), output.get("evalue")]))
        yield {"type": "code", "text": message, "error_name": output.get("ename"), "error_value": output.get("evalue")}
    elif kind in {"execute_result", "display_data"}:
        yield from display(output["data"], child, report, position)
    else:
        report.skip(f"Unknown notebook output {kind} at {position}.")


def notebook(data, report, child):
    text, _ = decode(data)
    book = json.loads(text)
    worksheets = []
    if book["nbformat"] in (1, 2, 3):
        import nbformat
        from jsonschema.exceptions import ValidationError
        try:
            for index, sheet in enumerate(book.get("worksheets", []), 1):
                if "cells" not in sheet:
                    report.skip(f"Worksheet {index} has no cells array.")
                    sheet["cells"] = []
                worksheets.extend([(index, sheet.get("name", ""))] * len(sheet["cells"]))
            # Parse multiline source/output fields using the original version's reader.
            book = nbformat.convert(nbformat.reader.reads(json.dumps(book)), 4)
            for cell in book.cells:
                cell.pop("id", None)  # Upgrading invents random IDs absent in the original.
        except (ValueError, TypeError, KeyError, AttributeError, ValidationError) as exc:
            report.skip(f"Could not upgrade legacy notebook cells: {exc}")
            yield {"type": "record", "text": text}
            return
    if book["nbformat"] != 4:
        report.skip(f"Notebook version {book['nbformat']} retained as JSON. Cell layout requires version 4.")
        yield {"type": "record", "text": text}
        return
    metadata = book.get("metadata")
    language_info = metadata.get("language_info") if isinstance(metadata, dict) else None
    language = language_info.get("name") if isinstance(language_info, dict) else None
    for number, cell in enumerate(book["cells"], 1):
        try:
            kind = cell["cell_type"]
            source = multiline(cell["source"])
            meta = {"notebook_cell": number, "cell_type": kind}
            if number <= len(worksheets):
                meta["worksheet_index"], meta["worksheet_name"] = worksheets[number - 1]
            tags = cell.get("metadata", {}).get("tags") if isinstance(cell.get("metadata"), dict) else None
            if isinstance(tags, list) and all(isinstance(tag, str) for tag in tags):
                meta["tags"] = tags
            if "id" in cell:
                meta["cell_id"] = cell["id"]
            if "execution_count" in cell:
                meta["execution_count"] = cell["execution_count"]
            if language and kind == "code":
                meta["language"] = language
            if kind == "markdown":
                items = html_elements(markdown_renderer().render(source))
            else:
                if kind not in {"raw", "code"}:
                    report.skip(f"Retained source for unknown cell type {kind} in cell {number}.")
                items = [{"type": "code" if kind == "code" else "paragraph", "text": source}]
            found = False
            for item in items:
                yield {**item, **meta, "part": "cell_source"}
                found = True
            if not found:
                yield {"type": "paragraph", "text": source, **meta, "part": "cell_source"}
            attachments = cell.get("attachments", {})
            if not isinstance(attachments, dict):
                report.skip(f"Malformed attachment list in notebook cell {number}.")
                attachments = {}
            for filename, bundle in attachments.items():
                position = f"cell-{number}-attachment-{filename}"
                try:
                    for item in display(bundle, child, report, position):
                        yield {**item, **meta, "part": "cell_attachment", "attachment": filename}
                except (TypeError, ValueError):
                    report.skip(f"Malformed notebook attachment at {position}.")
            for index, output in enumerate(cell.get("outputs", []), 1):
                position = f"cell-{number}-output-{index}"
                try:
                    for item in output_elements(output, report, child, position):
                        yield {**item, **meta, "part": "cell_output", "output_index": index,
                               "output_type": output["output_type"]}
                except (TypeError, ValueError, KeyError):
                    report.skip(f"Malformed saved output at {position}.")
        except (KeyError, ValueError, TypeError):
            report.skip(f"Malformed notebook cell {number}.")
    if not book["cells"]:
        yield {"type": "notebook", "text": "", "part": "empty_notebook"}
