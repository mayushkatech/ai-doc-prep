"""Stream compact Markdown from a complete v1 conversion."""

import re
from collections import Counter
from collections.abc import Iterable, Iterator
from html import escape
from itertools import groupby
from string import punctuation
from typing import BinaryIO
from urllib.parse import quote

from ..converter import _check_metadata, saved_elements

from .formatting import TAGS, safe_link
from .worksheet_export import worksheet_rows
from .xml_export import xml_label

_ESCAPES = str.maketrans({c: "\\" + c for c in r"\`*_~[]|!#"})
_MARKERS = {"strikethrough": "~~", "double_strikethrough": "~~", "italic": "*", "bold": "**"}


def _literal(text):
    return escape(str(text), quote=False).translate(_ESCAPES).replace("\r\n", "\n").replace("\r", "\n")


def _label(text):
    return _literal(text).replace("\n", "<br>")


def _ticks(text, minimum):
    longest = max((len(m[0]) for m in re.finditer(r"`+", text)), default=0)
    return "`" * max(minimum, longest + 1)


def _run(run, adjacent):
    text = run["text"]
    if not text:
        return ""
    marks = run.get("marks", ())
    value = _literal(text)
    if "code" in marks and not adjacent and not any(c in text for c in "<|\r\n"):
        ticks = _ticks(text, 1)
        pad = " " if text.startswith(("`", " ")) or text.endswith(("`", " ")) else ""
        value = ticks + pad + text + pad + ticks
    elif "code" in marks:
        value = f"<code>{value}</code>"

    # Adjacent delimiters can coalesce, and spaces inside delimiters cancel
    # emphasis. Use only fixed tags in those cases to keep run boundaries.
    for mark, marker in _MARKERS.items():
        if mark in marks:
            if adjacent or text != text.strip():
                tag = TAGS[mark]
                value = f"<{tag}>{value}</{tag}>"
            else:
                value = marker + value + marker
    for mark in ("underline", "highlight", "subscript", "superscript", "deletion", "insertion"):
        if mark in marks:
            tag = TAGS[mark]
            value = f"<{tag}>{value}</{tag}>"

    href = run.get("href")
    if href and safe_link(href):
        # Neither a closing parenthesis nor a newline may terminate the URL.
        target = quote(href, safe="/:?#@!$&'*,;=+%", errors="replace").replace("&", "&amp;")
        value = f"[{value}]({target})"
    return value


def _inline(text, runs):
    # A partial set of custom-reader runs cannot replace the full text.
    if not runs or "".join(r["text"] for r in runs) != text:
        return _literal(text)
    # An adjacent word can prevent punctuation inside an emphasis span
    # from opening or closing its delimiter, e.g. Pay**$20**more.
    runs = [r for r in runs if r["text"]]
    parts = []
    for i, run in enumerate(runs):
        left = runs[i - 1]["text"][-1] if i else " "
        right = runs[i + 1]["text"][0] if i + 1 < len(runs) else " "
        adjacent = ((i > 0 and runs[i - 1].get("marks")) or
                    (i + 1 < len(runs) and runs[i + 1].get("marks")) or
                    any(not c.isspace() and c not in punctuation for c in (left, right)))
        parts.append(_run(run, adjacent))
    return "".join(parts)


def _table(element):
    rows = element["rows"]
    width = max(map(len, rows), default=0)
    if not width:
        return
    rich = {(c["row"], c["column"]): c["runs"] for c in element.get("formatted_cells", ())}
    header = any(c["row"] == 0 and c.get("header") for c in element.get("cell_structure", ()))
    # A single very wide record among many small ones must not force a
    # quadratic number of empty cells. Split extreme cases at width changes.
    groups = [(width, rows)]
    if width * len(rows) > max(65536, 4 * sum(map(len, rows))):
        groups = groupby(rows, key=lambda row: max(1, len(row)))
    i = 0
    for width, group in groups:
        if i:
            yield ""
        separator = "|" + " --- |" * width
        if i or not header:
            yield "|" + "  |" * width
            yield separator
        for row in group:
            values = (_inline(value, rich.get((i, j))).replace("\n", "<br>") for j, value in enumerate(row))
            yield "| " + " | ".join(values) + " |" + "  |" * (width - max(1, len(row)))
            if header and i == 0:
                yield separator
            i += 1


def _sheet_field(reference, value):
    address = re.fullmatch(r"[A-Za-z]+([0-9]+)", str(reference))
    field = value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")
    return (address[1], address[0] + "=" + field) if address else (None, "?=" + field)


def _cell_text(cell, shown):
    raw = cell.get("value")
    value = "" if raw is None else str(raw)
    if shown and (not value or shown.strip() != value.strip()):
        return shown
    if not value and cell.get("formula"):
        return "=" + str(cell["formula"])
    return value


def _sheet_fields(element):
    # A rendered XLS grid can suppress a whitespace-only cell or a whole
    # row. Only use its formatting where the reader's coordinates agree.
    aligned = worksheet_rows(element)
    if "row" in element and aligned:
        # XLSX and ODS compact rows have an explicit one-to-one projection.
        for cell, shown in zip(element["cells"], element["rows"][0], strict=True):
            yield _sheet_field(cell.get("cell"), _cell_text(cell, shown))
        return
    displayed = {}
    extras = []
    for i, row in enumerate(element["rows"], 1):
        _, addresses = aligned.get(i, (None, {}))
        for j, value in enumerate(row, 1):
            if j in addresses:
                displayed[addresses[j]] = value
            elif value:
                extras.append(value)

    # Keep the native order, including suppressed cells. When alignment
    # fails, count matching values rather than guessing their addresses.
    native = Counter()
    for cell in element["cells"]:
        reference = cell.get("cell")
        shown = displayed.get(reference) if isinstance(reference, str) else None
        value = _cell_text(cell, shown)
        if shown is None and extras:
            native[value.strip()] += 1
        yield _sheet_field(reference, value)
    for value in extras:
        key = value.strip()
        if native[key]:
            native[key] -= 1
        else:
            yield _sheet_field(None, value)


def _worksheet(element):
    for _, group in groupby(_sheet_fields(element), key=lambda item: item[0]):
        yield "\t".join(field for _, field in group)


def _list_prefix(element, levels):
    depth = element.get("list_level", 0)
    while levels and levels[-1][0] > depth:
        levels.pop()
    if element["type"] == "list_continuation":
        return " " * sum(len(m) for _, m, _ in levels)
    previous = levels.pop() if levels and levels[-1][0] == depth else None
    ordinal = element.get("list_ordinal")
    if not isinstance(ordinal, int):
        ordinal = None
    marker = "- "
    if ordinal is not None or element.get("list_kind") == "ol":
        expected, delimiter = 1, "."
        if previous and previous[2] is not None:
            expected, delimiter = previous[2] + 1, previous[1][-2]
        if ordinal is None:
            ordinal = expected
        elif ordinal != expected and previous:
            # A delimiter change starts a new Markdown list at the supplied ordinal.
            delimiter = ")" if delimiter == "." else "."
        marker = f"{ordinal}{delimiter} "
    indent = " " * sum(len(m) for _, m, _ in levels)
    levels.append((depth, marker, ordinal))
    return indent + marker


def _block(element, levels):
    kind = element["type"]
    if kind == "table":
        yield from _table(element)
        return
    text = element["text"]
    if kind == "code":
        fence = _ticks(text, 3)
        language = str(element.get("language") or "")
        yield fence + (language if re.fullmatch(r"[\w.+#-]+", language) else "")
        yield from text.replace("\r\n", "\n").replace("\r", "\n").removesuffix("\n").split("\n")
        yield fence
        return
    if kind == "quoted_reply" and not element.get("runs"):
        text = re.sub(r"(?m)^[ \t]*> ?", "", text)
    if kind in {"slide", "page"} and not text:
        text = element.get(kind + "_status", "").replace("_", " ")
    value = _inline(text, element.get("runs"))
    if kind == "hyperlink" and element.get("href"):
        value = _run(element, False)
    # Prevent prose that resembles a list, delimiter or rule from becoming one.
    value = re.sub(r"(?m)^[ \t]", lambda m: "&#32;" if m[0] == " " else "&#9;", value)
    value = re.sub(r"(?m)^(\d{1,9})([.)])(?=[ \t]|$)", r"\1\\\2", value)
    value = re.sub(r"(?m)^([-+](?=[ \t-]|$)|=(?=[ \t=]|$))", r"\\\1", value)
    prefix = ""
    if label := xml_label(element):
        prefix = _run({"text": label, "marks": ["code"]}, False) + (" " if value else "")
    elif kind == "heading":
        prefix = "#" * min(6, max(1, element["level"])) + " "
    elif kind in {"list_item", "list_continuation"}:
        prefix = _list_prefix(element, levels)
        if "checked" in element:
            prefix += "[x] " if element["checked"] else "[ ] "
    elif kind == "comment" or "comment_id" in element:
        owner = element.get("cell") or element.get("comment_id", "")
        prefix = f"**Comment {_label(owner)}** "
    elif element.get("cell"):
        prefix = f"**{_label(element['cell'])}** "
    if prefix:
        yield prefix + value.replace("\n", "<br>")
    elif value:
        yield from value.replace("\n", "  \n").split("\n")


def markdown_parts(name: str, elements: Iterable[dict], status: str, warnings: Iterable[str]) -> Iterator[str]:
    """Yield UTF-8-ready Markdown in reading order, including recovered content."""
    yield f"# {_label(name)}\n\n"
    warnings = list(warnings)
    if status == "partial" or warnings:
        yield "> **Partial extraction**\n" if status == "partial" else "> **Warnings**\n"
        for warning in warnings:
            yield f"> - {_label(warning)}\n"
        yield "\n"

    path, location, quote_depth = (), (), 0
    worksheet = False
    levels = []
    for element in elements:
        current = tuple(element.get("source_path", ()))
        if "attachment" in element:
            current += (element["attachment"],)
        elif str(element.get("part", "")).startswith("/"):
            # Outlook also sets part to the attachment already in source_path.
            # Keep every recorded path segment, including real repeated names.
            part = element["part"]
            if part.removeprefix("/") not in current:
                current += (part.lstrip("/") if current else part,)
        position = tuple((key, element[key]) for key in ("notebook_cell", "page", "slide", "sheet")
                         if key in element)
        depth = element.get("quote_depth", int(element["type"] == "quoted_reply"))
        transition = current != path or position != location or element.get("page_break_before")
        is_sheet = element["type"] == "table" and "sheet" in element and element.get("cells")
        if worksheet and (transition or not is_sheet):
            yield "```\n\n"
            worksheet = False
        if levels and (transition or depth != quote_depth or element["type"] not in {"list_item", "list_continuation"}):
            levels.clear()
            yield "\n"
        if current != path:
            yield f"## Attachment {_label(' / '.join(current))}\n\n" if current else f"## Source {_label(name)}\n\n"
        if transition:
            for key, value in position:
                yield f"## {key.replace('_', ' ').capitalize()} {_label(value)}\n\n"
            if element.get("page_break_before") and "page" not in element:
                yield "---\n\n"
        path, location, quote_depth = current, position, depth
        if is_sheet:
            if not worksheet:
                yield "```tsv\n"
                worksheet = True
            for row in _worksheet(element):
                yield row + "\n"
            continue

        prefix = "> " * depth
        if element["type"] == "list_continuation":
            yield prefix + "\n"
        for line in _block(element, levels):
            yield prefix + line + "\n"
        if not levels:
            yield "\n"
    if worksheet:
        yield "```\n"


def write_markdown(document: BinaryIO, meta: dict, output: BinaryIO) -> None:
    """Replay a binary write_document spool and its metadata into a binary destination."""
    _check_metadata(meta)
    elements = saved_elements(document, expected_meta=meta)
    write_markdown_elements(elements, meta, output)


def write_markdown_elements(elements, meta: dict, output: BinaryIO) -> None:
    """Render validated elements, including a replayable delimited table."""
    for part in markdown_parts(meta["source"], elements, meta["status"], meta["warnings"]):
        data = part.encode("utf-8", "backslashreplace")
        if output.write(data) != len(data):
            raise OSError("Incomplete write of Markdown output.")
