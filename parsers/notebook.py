"""Read saved notebook cells and their outputs in file order."""
import base64
import json
import re

from .common import decode
from .textual import MARKDOWN, html_elements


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
    for mime in ("text/html", "text/markdown", "application/json", "text/latex",
                 "image/png", "image/jpeg", "application/javascript", "text/plain"):
        if mime not in bundle:
            continue
        value = bundle[mime]
        try:
            if mime in {"text/html", "text/markdown"}:
                markup = multiline(value)
                if mime == "text/markdown":
                    markup = MARKDOWN.render(markup)
                items = html_elements(markup)
            elif mime.startswith("image/"):
                image = base64.b64decode("".join(multiline(value).split()), validate=True)
                items = child(position + "." + mime.split("/")[1], image)
            elif mime == "application/json":
                items = [{"type": "record", "text": json.dumps(value, ensure_ascii=False)}]
            else:
                items = [{"type": "code" if mime == "application/javascript" else "paragraph",
                          "text": multiline(value)}]
            found = False
            for item in items:
                if item["text"].strip():
                    yield dict(item, mime_type=mime)
                    found = True
            if found:
                return
        except (ValueError, TypeError):
            report.skip(f"Unreadable {mime} representation at {position}.")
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
            if "id" in cell:
                meta["cell_id"] = cell["id"]
            if "execution_count" in cell:
                meta["execution_count"] = cell["execution_count"]
            if language and kind == "code":
                meta["language"] = language
            if kind == "markdown":
                items = html_elements(MARKDOWN.render(source))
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
