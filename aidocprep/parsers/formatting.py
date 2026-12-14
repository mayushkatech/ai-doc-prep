"""Serialize source formatting as text runs and a self-contained semantic document."""
import json
from html import escape
from urllib.parse import urlsplit

from .worksheet_export import worksheet_rows

TAGS = {"bold": "strong", "italic": "em", "strikethrough": "s", "double_strikethrough": "s",
        "underline": "u", "highlight": "mark", "subscript": "sub", "superscript": "sup",
        "insertion": "ins", "deletion": "del", "code": "code", "hidden": "span", "small_caps": "span", "all_caps": "span"}
OCR_EVIDENCE = ("ocr_review", "ocr_field_checks")


def run(text, marks=(), **extra):
    return {"text": text, **({"marks": sorted(set(marks))} if marks else {}), **extra}


def picture_run(block, marks, image, **extra):
    """Project a validated raster block without rechecking cached image fields."""
    frame = block.get("page", 1)
    method = "vector" if image.lower().endswith((".emf", ".wmf")) else "ocr"
    evidence = {key: block[key] for key in ("bbox", "ocr_confidence", "cell_ocr_confidence",
                                           "row_bboxes", "column_edges", "ocr_status", "pixel_size",
                                           "image_sha256", "unrecognized_regions") if key in block}
    for key in OCR_EVIDENCE:
        if block.get(key):
            evidence[key] = [dict(mark, image=image, frame=frame) for mark in block[key]]
    return run(block["text"], marks, image=image, frame=frame, method=block.get("method", method),
               **evidence, **extra)


def cell_evidence(cells):
    """Locate inline reviews in the host table without losing scanned table coordinates."""
    result = {}
    for cell in cells:
        for piece in cell["runs"]:
            for key in OCR_EVIDENCE:
                for mark in piece.get(key, ()):
                    evidence = dict(mark, row=cell["row"], column=cell["column"])
                    for axis in ("row", "column"):
                        if axis in mark:
                            evidence["image_" + axis] = mark[axis]
                    result.setdefault(key, []).append(evidence)
    return result


def formatted(runs):
    """The text field always projects the same characters as the ordered runs."""
    content = {"text": "".join(r["text"] for r in runs)}
    if any(len(r) > 1 for r in runs):
        content["runs"] = runs
        for key in OCR_EVIDENCE:
            entries = [mark for piece in runs for mark in piece.get(key, ())]
            if entries:
                content[key] = entries
    return content


def data_attrs(fields, keys, prefix=""):
    attrs = []
    for key in keys:
        value = fields.get(key)
        if value is None or value == {}:
            continue
        if isinstance(value, (dict, list, tuple)):
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        name = key.replace("_", "-")
        attrs.append(f' data-{prefix}{name}="{escape(str(value), quote=True)}"')
    return "".join(attrs)


def safe_link(href):
    """Limit active links in derived formats to web, email and local anchors."""
    try:
        return href.startswith("#") or urlsplit(href).scheme.lower() in {"http", "https", "mailto"}
    except ValueError:
        return False


def inline_html(runs):
    parts = []
    for r in runs:
        value = escape(r["text"])
        for mark in r.get("marks", ()):
            tag = TAGS.get(mark)
            if tag:
                attr = ' data-style="double-strikethrough"' if mark == "double_strikethrough" else ""
                if mark in {"small_caps", "all_caps"}:
                    attr = f' data-style="{mark}"'
                elif mark == "hidden":
                    attr = " hidden"
                value = f"<{tag}{attr}>{value}</{tag}>"
        for change in reversed(r.get("revisions", [])):
            attrs = data_attrs(change, ("type", "id", "author", "date"), "revision-")
            value = f"<span{attrs}>{value}</span>"
        attrs = data_attrs(r, ("role", "title", "comment_ids"))
        if attrs:
            value = f"<span{attrs}>{value}</span>"
        href = r.get("href")
        if href:
            if safe_link(href):
                value = f'<a href="{escape(href, quote=True)}">{value}</a>'
            else:
                value = f'<span data-href="{escape(href, quote=True)}">{value}</span>'
        parts.append(value)
    return "".join(parts)


def _cell_records(element):
    """Index native metadata by the displayed row and column, never by cell text."""
    records = element.get("cells")
    if not records:
        return {}
    if "row" in element or "sheet" not in element:
        # XLSX and ODS already pair each compact row with its ordered records.
        return {(0, j): record for j, record in enumerate(records)}
    # XLS/XLSB grids can drop blank rows but retain gaps between columns.
    aligned = worksheet_rows(element)
    if not aligned:
        return {}
    by_address = {record["cell"]: record for record in records}
    return {(i - 1, j - 1): by_address[address]
            for i, (_, columns) in aligned.items() for j, address in columns.items()}


def html_blocks(elements):
    blocks = []
    lists = []
    list_story = None

    def close_list():
        _, tag, _ = lists.pop()
        blocks.append(f"</li></{tag}>")

    for e in elements:
        kind = e["type"]
        ordinal = None
        if kind == "list_continuation":
            while lists and lists[-1][0] > e["list_level"]:
                close_list()
        elif kind == "list_item":
            level = e.get("list_level", 0)
            tag = "ol" if e.get("list_kind") == "ol" else "ul"
            if tag == "ol" and isinstance(e.get("list_ordinal"), int):
                ordinal = int(e["list_ordinal"])
            # Word can reuse the same list instance in unrelated stories.
            instance = e.get("list_id") if "list_kind" in e else None
            story = None
            if instance is not None:
                story = (e.get("source_path"), e.get("part"), e.get("note_id"), e.get("comment_id"), e.get("shape"))
            # Adjacent boxes can omit their IDs and share the same placement.
            new_box = e.get("text_box_paragraph") == 1
            while lists and (new_box or list_story != story or lists[-1][0] > level):
                close_list()
            list_story = story
            if lists and lists[-1][0] == level:
                if lists[-1][1:] == (tag, instance):
                    blocks.append("</li>")
                else:
                    close_list()
            if not lists or lists[-1][0] < level:
                start = f' start="{ordinal}"' if ordinal is not None else ""
                blocks.append(f"<{tag}{start}>")
                lists.append((level, tag, instance))
        else:
            while lists:
                close_list()
        attrs = "".join(f' data-{key}="{escape(str(e[key]), quote=True)}"' for key in
                        ("id", "page", "sheet", "slide", "part", "row", "cell", "author",
                         "table_depth", "source_row", "source_column", "list_level") if key in e)
        if ordinal is not None:
            attrs += f' value="{ordinal}"'
        if e.get("source_path"):
            attrs += f' data-source-path="{escape(" / ".join(e["source_path"]), quote=True)}"'
        attrs += data_attrs(e, ("bbox", "ocr_confidence", "method", "note_id", "comment_id", "date",
                                "comment_ids", "footnote_ids", "endnote_ids", "repeated_rows", "sheet_state",
                                "table_ref", "possible_continuation_of", "pointer", "xml_path", "attributes",
                                "shape", "source_format", "spine_index", "line", "notebook_cell", "cell_type",
                                "cell_id", "execution_count", "output_index", "output_type", "mime_type"))
        if kind not in {"paragraph", "heading", "table", "list_item", "code"}:
            attrs += data_attrs({"kind": kind}, ("kind",))
        yield from blocks
        blocks.clear()
        if kind == "table":
            rich = {(c["row"], c["column"]): c["runs"] for c in e.get("formatted_cells", [])}
            cell_attrs = {(c["row"], c["column"]): dict(c) for c in e.get("cell_structure", [])}
            records = _cell_records(e)
            confidence = e.get("cell_ocr_confidence", [])
            for span in e.get("spans", []):
                if span["kind"] == "gridSpan" and span["value"].isdecimal():
                    cell_attrs.setdefault((span["row"]-1, span["cell"]-1), {})["colspan"] = int(span["value"])
            yield f"<table{attrs}>"
            for i, row in enumerate(e["rows"]):
                if not (rich or cell_attrs or records or confidence):
                    yield "<tr>" + "".join(f"<td>{escape(value)}</td>" for value in row) + "</tr>"
                    continue
                cells = []
                for j, value in enumerate(row):
                    info = cell_attrs.get((i, j), {})
                    cell_tag = "th" if info.get("header") else "td"
                    spans = "".join(f' {key}="{int(info[key])}"' for key in ("rowspan", "colspan") if key in info)
                    if (i, j) in records:
                        spans += data_attrs(records[i, j], ("cell", "value_type", "raw_value", "number_format",
                                            "duration_seconds", "formula", "formula_attributes", "cached", "currency",
                                            "repeated_columns", "number-columns-spanned", "number-rows-spanned"))
                    if i < len(confidence) and j < len(confidence[i]):
                        spans += data_attrs({"ocr_confidence": confidence[i][j]}, ("ocr_confidence",))
                    content = inline_html(rich[i, j]) if (i, j) in rich else escape(value)
                    cells.append(f"<{cell_tag}{spans}>{content}</{cell_tag}>")
                yield "<tr>" + "".join(cells) + "</tr>"
            yield "</table>"
        else:
            tag = {"list_item": "li", "code": "pre", "quoted_reply": "blockquote"}.get(kind, "p")
            if kind == "heading":
                tag = f'h{min(6, max(1, e["level"]))}'
            value = inline_html(e["runs"]) if "runs" in e else escape(e["text"])
            end = "" if kind == "list_item" else f"</{tag}>"
            yield f"<{tag}{attrs}>{value}{end}"
    while lists:
        close_list()
    yield from blocks


def html_parts(name, elements, status, warnings):
    metadata = f'<meta name="aidocprep-status" content="{escape(status, quote=True)}">'
    metadata += "".join(f'<meta name="aidocprep-warning" content="{escape(warning, quote=True)}">' for warning in warnings)
    yield ('<!doctype html>\n<html><head><meta charset="utf-8">' + metadata + '<title>' + escape(name)
            + '</title><style>body{font:16px/1.55 system-ui;color:#192d32;margin:1.5rem}'
            'h1,h2,h3,h4,h5,h6,p,li,td,blockquote,pre{white-space:pre-wrap;overflow-wrap:anywhere}'
            'table{border-collapse:collapse;margin:1em 0}th,td{border:1px solid #aab9b5;padding:.3em .6em}'
            '[data-style="double-strikethrough"]{text-decoration-style:double}[data-style="small_caps"]{font-variant:small-caps}[data-style="all_caps"]{text-transform:uppercase}</style></head><body>\n'
            )
    for block in html_blocks(elements):
        yield block + "\n"
    yield "</body></html>"


def document_html(name, elements, status, warnings):
    return "".join(html_parts(name, elements, status, warnings))
