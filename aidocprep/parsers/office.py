import posixpath
import re
import struct
import zipfile
import zlib
from collections import Counter
from functools import cache

from defusedxml import ElementTree as ET

from .common import ParseError, archive, table
from .formatting import cell_evidence, formatted, picture_run, run
from .opc import main_part, member_path, relationships
from .word_format import FALSE, REVISIONS, TextBox, WordStyles, apply, attr, resolve_word_alternatives, revision_info

OPTIONAL_PART_ERRORS = (KeyError, ValueError, OSError, ET.ParseError, zipfile.BadZipFile, zlib.error)
WORKSHEET_ERRORS = OPTIONAL_PART_ERRORS + (IndexError,)


def picture_elements(ext, data, report, **options):
    if ext in {"emf", "wmf"}:
        from .legacy import metafile_elements
        return metafile_elements(ext, data, report)
    from .visual import image_elements
    return image_elements(data, report, **options)


def xml(z, part):
    if z.getinfo(part).file_size > 80 * 1024 * 1024:
        raise ParseError("limit", "Office metadata part exceeds 80 MB.")
    return ET.fromstring(z.read(part))


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def header_row(row):
    flag = row.find("./{*}trPr/{*}tblHeader")
    return flag is not None and attr(flag, "val", "1").lower() not in FALSE


def table_children(parent, *kinds):
    """Look through content controls without crossing nested table boundaries."""
    pending = list(reversed(parent))
    while pending:
        node = pending.pop()
        kind = tag(node)
        if kind in kinds:
            yield node
        elif kind in {"sdt", "sdtContent", "customXml", "AlternateContent"}:
            pending.extend(reversed(node))


def omitted_grid_slots(row, side):
    element = row.find(f"./{{*}}trPr/{{*}}grid{side}")
    value = attr(element, "val", "0") if element is not None else "0"
    return min(int(value), 16384) if value.isascii() and value.isdecimal() and len(value) <= 5 else 0


def simple_word_table(n, part, cell_runs):
    rows, spans, rich, headers = [], [], [], []
    for ri, row in enumerate(table_children(n, "tr"), 1):
        values = [""] * omitted_grid_slots(row, "Before")
        is_header = header_row(row)
        for ci, cell in enumerate(table_children(row, "tc"), len(values) + 1):
            if is_header:
                headers.append({"row": ri-1, "column": ci-1, "header": True})
            runs = []
            for index, p in enumerate(table_children(cell, "p")):
                if index:
                    runs.append(run("\n"))
                runs.extend(cell_runs(p))
            content = formatted(runs)
            values.append(content["text"])
            if "runs" in content:
                rich.append({"row": ri-1, "column": ci-1, "runs": runs})
            for prop in cell.findall("./{*}tcPr/*"):
                if tag(prop) in {"gridSpan", "vMerge"}:
                    spans.append({"row": ri, "cell": ci, "kind": tag(prop), "value": attr(prop, "val", "continue")})
        values.extend([""] * omitted_grid_slots(row, "After"))
        rows.append(values)
    if rows:
        yield table(rows, part=part, spans=spans, **({"formatted_cells": rich} if rich else {}), **cell_evidence(rich),
                    **({"cell_structure": headers} if headers else {}))


def word_tables(root, part, cell_runs):
    # A nested table occurs between ordinary paragraphs in its containing
    # cell. An explicit stack supports deeply nested, otherwise valid files.
    def cell_fragment(runs, row, ri, ci, spans, depth):
        content = formatted(runs)
        rich = [{"row": 0, "column": 0, "runs": runs}] if "runs" in content else []
        return table([[content["text"]]], part=part, table_depth=depth,
                     source_row=ri, source_column=ci, spans=spans, formatted_cells=rich, **cell_evidence(rich),
                     **({"cell_structure": [{"row": 0, "column": 0, "header": True}]}
                        if header_row(row) else {}))

    def entries(node, depth):
        nested = any(True for row in table_children(node, "tr") for cell in table_children(row, "tc")
                     for _ in table_children(cell, "tbl"))
        if not nested:
            for item in simple_word_table(node, part, cell_runs):
                yield dict(item, table_depth=depth) if depth else item
            return
        for ri, row in enumerate(table_children(node, "tr"), 1):
            for ci, cell in enumerate(table_children(row, "tc"), 1 + omitted_grid_slots(row, "Before")):
                runs = []
                props = cell.findall("./{*}tcPr/*")
                spans = [{"row": 1, "cell": 1, "kind": tag(p), "value": attr(p, "val", "continue")}
                         for p in props if tag(p) in {"gridSpan", "vMerge"}]

                for block in table_children(cell, "p", "tbl"):
                    if tag(block) == "p":
                        if runs:
                            runs.append(run("\n"))
                        runs.extend(cell_runs(block))
                    elif tag(block) == "tbl":
                        if runs:
                            yield cell_fragment(runs, row, ri, ci, spans, depth)
                            runs = []
                        yield block
                if runs:
                    yield cell_fragment(runs, row, ri, ci, spans, depth)

    stack = [entries(root, 0)]
    while stack:
        item = next(stack[-1], None)
        if item is None:
            stack.pop()
        elif isinstance(item, dict):
            yield item
        else:
            stack.append(entries(item, len(stack)))


def word_nodes(parent, part, report, styles, import_part=None, revisions=(), links=None, comments=None,
               counters=None, box=None):
    if comments is None:
        comments = {}
    if counters is None:
        counters = {}

    def list_properties(paragraph):
        try:
            return styles.list_properties(paragraph, counters)
        except ValueError:
            name = attr(paragraph.find("./{*}pPr/{*}pStyle"), "val")
            source = f" (style {name})" if name else ""
            report.skip(f"Ignored invalid Word list level or numbering in {part}{source}. Kept the paragraph text.")
            return {}

    def paragraph_blocks(p, *, in_cell=False):
        # A source paragraph advances its list once even when an anchor splits it.
        props = list_properties(p)
        if not in_cell:
            name = attr(p.find("./{*}pPr/{*}pStyle"), "val")
            heading = re.fullmatch(r"Heading\s*([1-9])", name, re.IGNORECASE)
            if heading or name.lower() == "title":
                props = {"type": "heading", "level": int(heading[1]) if heading else 1}
        for item in styles.paragraph(p, revisions, links, comments, report, part, box):
            if isinstance(item, TextBox):
                # Reuse the Word reader with fresh counters and a private copy of
                # the comment ranges. The relationships still belong to this part.
                blocks = word_nodes(item.node, part, report, styles, import_part, item.revisions, links,
                                    item.comments, box=item)
                for index, el in enumerate(blocks, 1):
                    el.setdefault("shape", item.shape)
                    el.setdefault("text_box_paragraph", index)
                    yield el
                continue
            runs, references = item
            if in_cell:
                yield {"runs": runs, **references}
                continue
            content = formatted(runs)
            if content["text"]:
                yield {"type": "paragraph", "part": part, **content, **props, **references}
                props = {}
            elif content.get("ocr_field_checks"):
                yield {"type": "image", "part": part, **content, **references}

    def cell_runs(p):
        # Preserve the full cell grid. Box paragraphs stay in their source
        # cell with explicit paragraph separators and per-run shape evidence.
        for index, block in enumerate(paragraph_blocks(p, in_cell=True)):
            if index:
                yield run("\n")
            meta = {k: block[k] for k in ("shape", "text_box_paragraph") if k in block}
            for position, piece in enumerate(block.get("runs") or [run(block["text"])]):
                if not position:
                    # Cell paragraphs have no element of their own. Attach each
                    # reference once, preserving any active comment ranges.
                    for key in ("footnote_ids", "endnote_ids", "comment_ids"):
                        if key in block:
                            ids = dict.fromkeys([*piece.get(key, ()), *block[key]])
                            piece = {**piece, key: list(ids)}
                yield {**meta, **piece} if meta else piece

    for n in parent:
        kind = tag(n)
        if kind == "p":
            yield from paragraph_blocks(n)
        elif kind == "tbl":
            yield from word_tables(n, part, cell_runs)
        elif kind == "altChunk":
            if import_part:
                yield from import_part(attr(n, "id"))
            else:
                report.skip(f"Skipped an imported document in {part}.")
        elif kind in {"body", "sdt", "sdtContent", "customXml", "AlternateContent", "txBody", "txbxContent"} or kind in REVISIONS:
            changes = (*revisions, revision_info(n)) if kind in REVISIONS else revisions
            yield from word_nodes(n, part, report, styles, import_part, changes, links, comments, counters, box)
        elif box and any(tag(child) in {"t", "delText"} and child.text for child in n.iter()):
            # Some damaged boxes contain bare runs instead of paragraphs.
            report.skip(f"Recovered text from malformed Word drawing in {part}. Paragraph boundaries may be incomplete.")
            yield from paragraph_blocks(n)


def word(data, report, child):
    with archive(data) as z:
        main = main_part(z, "word/document.xml")
        rels = relationships(z, main)

        def import_part(rid):
            try:
                rel = rels[rid]
                if rel.get("TargetMode") == "External":
                    raise ValueError("External relationship")
                path = member_path(main, rel.attrib["Target"])
                yield from child(path, z.read(path))
            except (ValueError, KeyError) as exc:
                report.skip(f"Cannot read Word import {rid}: {exc}")

        def word_part(kind):
            rel = next((r for r in rels.values() if r.get("Type", "").endswith("/" + kind)
                        and r.get("TargetMode") != "External"), None)
            try:
                if rel is not None:
                    return xml(z, member_path(main, rel.attrib["Target"]))
                path = "word/" + kind + ".xml"
                return xml(z, path) if path in z.NameToInfo else None
            except OPTIONAL_PART_ERRORS as exc:
                report.skip(f"Unreadable Word {kind}: {exc}")
                return None

        styles = WordStyles(word_part("styles"), word_part("numbering"))
        image_cache = {}
        drawings = []
        def drawing_reader(owner, relationships):
            def read(image, marks, native_text):
                rid = attr(image, "embed") if tag(image) == "blip" else attr(image, "id")
                rel = relationships.get(rid)
                if rel is None or rel.get("TargetMode") == "External" or not rel.get("Type", "").endswith("/image"):
                    report.skip(f"Unavailable Word image relationship {rid} in {owner}.")
                    return
                try:
                    path = member_path(owner, rel.attrib["Target"])
                    if path not in image_cache:
                        image_report = report.child_report()
                        payload = z.read(path)
                        items = picture_elements(path.rsplit(".", 1)[-1].lower(), payload, image_report)
                        image_cache[path] = list(items), image_report
                    elements, image_report = image_cache[path]
                    for warning in image_report.warnings:
                        if not (native_text and warning.startswith("No OCR text on image frame ")):
                            if image_report.partial:
                                report.skip(warning)
                            elif warning not in report.warnings:
                                report.warnings.append(warning)
                    has_text = False
                    for el in elements:
                        if (not el["text"] and not el.get("ocr_field_checks")
                                and (el.get("image_format") or el.get("ocr_status") == "disabled")):
                            drawings.append({**el, "image": path, "part": owner})
                            continue
                        if has_text:
                            yield run("\n", marks)
                        yield picture_run(el, marks, path)
                        has_text = True
                except OPTIONAL_PART_ERRORS as exc:
                    report.skip(f"Cannot read Word image {rid} in {owner}: {exc}")
            return read

        styles.drawing_runs = drawing_reader(main, rels)
        links = {rid: rel.get("Target") for rid, rel in rels.items() if rel.get("Type", "").endswith("/hyperlink")}
        document = xml(z, main)
        resolve_word_alternatives(document)
        yield from word_nodes(document, "body", report, styles, import_part, links=links)
        yield from word_controls(document, "body")
        section_refs = {}
        body = document.find("{*}body")
        if body is not None:
            sections = [*body.findall(".//{*}p/{*}pPr/{*}sectPr"), *body.findall("{*}sectPr")]
            for index, section in enumerate(sections, 1):
                title_page = section.find("{*}titlePg")
                first = title_page is not None and attr(title_page, "val", "1").lower() not in FALSE
                for ref in section:
                    if tag(ref) not in {"headerReference", "footerReference"}:
                        continue
                    rel = rels.get(attr(ref, "id"))
                    role = tag(ref).removesuffix("Reference")
                    if (rel is None or rel.get("TargetMode") == "External"
                            or not rel.get("Type", "").endswith("/" + role)):
                        continue
                    try:
                        target = member_path(main, rel.get("Target", ""))
                    except ValueError:
                        continue
                    section_refs.setdefault(target, []).append({"section": index, "variant": attr(ref, "type"),
                                                               "different_first_page": first})
        for part in sorted(z.namelist()):
            if part not in section_refs and not re.fullmatch(r"word/(?:comments|footnotes|endnotes|header\d+|footer\d+)\.xml", part):
                continue
            try:
                root = xml(z, part)
                resolve_word_alternatives(root)
                part_rels = relationships(z, part)
                yield from word_controls(root, part)
                styles.drawing_runs = drawing_reader(part, part_rels)
                part_links = {rid:r.get("Target") for rid,r in part_rels.items()
                              if r.get("Type", "").endswith("/hyperlink")}
                if tag(root) in {"comments", "footnotes", "endnotes"}:
                    for note in root:
                        if attr(note, "type") in {"separator", "continuationSeparator"}:
                            continue
                        for el in word_nodes(note, part, report, styles, links=part_links):
                            if tag(note) == "comment":
                                yield dict(el, comment_id=attr(note, "id"), author=attr(note, "author"),
                                           date=attr(note, "date"))
                            else:
                                yield dict(el, note_id=attr(note, "id"))
                else:
                    for el in word_nodes(root, part, report, styles, links=part_links):
                        if part in section_refs:
                            el["section_references"] = section_refs[part]
                            el["story_role"] = {"hdr": "header", "ftr": "footer"}.get(tag(root), tag(root))
                        yield el
            except (ValueError, KeyError, ET.ParseError) as exc:
                report.skip(f"Skipped unreadable Word part {part}: {exc}")
        yield from drawings


def word_controls(root, part):
    for node in root.iter():
        if tag(node) == "bookmarkStart" and attr(node, "name"):
            yield {"type": "bookmark", "text": attr(node, "name"), "bookmark_id": attr(node, "id"), "part": part}
        elif tag(node) == "sdtPr":
            control = node.find("{*}checkbox")
            if control is not None:
                checked = control.find("{*}checked")
                alias = node.find("{*}alias")
                label = attr(alias, "val") if alias is not None else ""
                yield {"type": "form_control", "control_type": "checkbox", "text": label or "Checkbox",
                       "checked": checked is not None and attr(checked, "val", "1").lower() not in FALSE,
                       "part": part}


# Match protected literals and UTF-16 surrogate pairs before a single escape.
_XSTRING = re.compile(
    r"_x005[Ff](_x[0-9a-fA-F]{4}_)|_x([Dd][89AaBb][0-9a-fA-F]{2})__x([Dd][C-Fc-f][0-9a-fA-F]{2})_"
    r"|_x([0-9a-fA-F]{4})_"
)


def _spreadsheet_text(value):
    def character(match):
        literal, high, low, single = match.groups()
        if literal:
            return literal
        if single:
            unit = int(single, 16)
            return match[0] if 0xD800 <= unit <= 0xDFFF else chr(unit)
        return chr(0x10000 + ((int(high, 16) - 0xD800) << 10) + int(low, 16) - 0xDC00)

    # One pass preserves literal identifiers escaped as _x005F_xNNNN_.
    return _XSTRING.sub(character, value or "")


def spreadsheet_runs(string, base):
    runs = []
    for child in string:
        if tag(child) == "t":
            runs.append(run(_spreadsheet_text(child.text), base))
        elif tag(child) == "r":
            marks = base.copy()
            apply(child.find("{*}rPr"), marks)
            runs.append(run(_spreadsheet_text(child.findtext("{*}t")), marks))
    return runs


def worksheet_comments(z, path, sheet):
    sidecar = posixpath.join(posixpath.dirname(path), "_rels", posixpath.basename(path) + ".rels")
    if sidecar not in z.namelist():
        return
    for rel in xml(z, sidecar):
        if not rel.get("Type", "").endswith("/comments") or rel.get("TargetMode") == "External":
            continue
        root = xml(z, member_path(path, rel.attrib["Target"]))
        authors = [n.text or "" for n in root.findall("./{*}authors/{*}author")]
        for comment in root.findall("./{*}commentList/{*}comment"):
            text = comment.find("{*}text")
            if text is not None:
                index = int(comment.get("authorId", "0"))
                yield {"type": "comment", "sheet": sheet, "cell": comment.get("ref"),
                       "author": authors[index] if 0 <= index < len(authors) else "",
                       **formatted(spreadsheet_runs(text, set()))}


def worksheet_row(row, previous):
    """An omitted row number can still be explicit in the cell addresses."""
    if row.get("r") is not None:
        return int(row.get("r")), False
    from openpyxl.utils.cell import coordinate_to_tuple

    inferred = None
    for cell in row.iterfind("{*}c"):
        if ref := cell.get("r"):
            number, _ = coordinate_to_tuple(ref)
            if inferred is not None and number != inferred:
                return previous + 1, True
            inferred = number
    return (inferred if inferred is not None else previous + 1), False


def worksheet_nodes(z, path, merges=None):
    # A populated sheet can expand to hundreds of thousands of XML nodes.
    # Discard each row after the caller has consumed its cells.
    with z.open(path) as stream:
        parents = []
        for event, node in ET.iterparse(stream, events=("start", "end")):
            if event == "start":
                if not parents and tag(node) != "worksheet":
                    raise ValueError("tab is not a worksheet")
                parents.append(node)
                continue
            parents.pop()
            if parents and tag(node) == "row" and tag(parents[-1]) == "sheetData":
                yield node
                parents[-1].remove(node)
            elif merges is None and tag(node) == "sheetData":
                return
            elif parents and tag(node) == "mergeCell" and tag(parents[-1]) == "mergeCells" and merges is not None:
                merges.append(node.attrib["ref"])
            elif parents and (tag(parents[-1]), tag(node)) in {
                    ("hyperlinks", "hyperlink"), ("dataValidations", "dataValidation"),
                    ("worksheet", "conditionalFormatting"), ("worksheet", "drawing")}:
                yield node
                parents[-1].remove(node)


def sheet_feature(node, title, rels, report):
    kind = tag(node)
    if kind == "hyperlink":
        rid = attr(node, "id", None)
        target = ""
        if rid is not None:
            rel = rels.get(rid)
            if (not rid or rel is None or not rel.get("Type", "").endswith("/hyperlink")
                    or not rel.get("Target", "").strip()):
                reason = "conflicting" if rid in rels and rel is None else "missing or invalid"
                report.skip(f"Skipped hyperlink at {title}!{node.get('ref', '')}: {reason} relationship {rid}.")
                return
            target = rel.get("Target")
        # A location is a standalone internal link only when there was no r:id.
        if node.get("location"):
            target += "#" + node.get("location")
        if target:
            yield {"type": "hyperlink", "text": node.get("display") or target,
                   "sheet": title, "cell": node.get("ref"), "href": target}
        else:
            report.skip(f"Skipped hyperlink at {title}!{node.get('ref', '')}: missing target or location.")
    elif kind == "dataValidation":
        yield {"type": "data_validation", "text": node.get("sqref", ""), "sheet": title,
               "range": node.get("sqref", ""), "validation_type": node.get("type", "none"),
               "formula1": node.findtext("{*}formula1"), "formula2": node.findtext("{*}formula2")}
    elif kind == "conditionalFormatting":
        for rule in node.findall("{*}cfRule"):
            yield {"type": "conditional_format", "text": node.get("sqref", ""), "sheet": title,
                   "range": node.get("sqref", ""), "rule": dict(rule.attrib),
                   "formulas": [f.text or "" for f in rule.findall("{*}formula")]}


def local_parts(z, owner, kind):
    """Follow local workbook relationships only. The main read reports damaged parts."""
    try:
        targets = relationships(z, owner, unique=True)
    except OPTIONAL_PART_ERRORS:
        return
    for rel in targets.values():
        if rel is not None and rel.get("TargetMode") != "External" and rel.get("Type", "").endswith("/" + kind):
            try:
                yield member_path(owner, rel.attrib["Target"])
            except (KeyError, ValueError):
                continue


def chart_cell(cell, shared, ref):
    raw = cell.findtext("{*}v")
    kind = cell.get("t", "n")
    if not raw and cell.find("{*}f") is not None:
        return "", f"uncached formula at {ref}"
    if kind == "e":
        return "", f"cell error at {ref}"
    if kind == "s":
        try:
            index = int(raw or "-1")
            if 0 <= index < len(shared):
                return formatted(spreadsheet_runs(shared[index], set()))["text"], ""
        except ValueError:
            pass
        return "", f"invalid shared string at {ref}"
    if kind == "inlineStr":
        string = cell.find("{*}is")
        return (formatted(spreadsheet_runs(string, set()))["text"] if string is not None else ""), ""
    if kind == "b" and raw:
        return ("TRUE" if raw == "1" else "FALSE"), ""
    return raw or "", ""


def workbook_tabs(z, book, report):
    """Keep declarations even when the corresponding worksheet is unavailable."""
    sheets = book.findall("./{*}sheets/{*}sheet")
    book_rels = relationships(z, "xl/workbook.xml", unique=True)
    ids = Counter(attr(sheet, "id") for sheet in sheets)
    titles = Counter(sheet.get("name") for sheet in sheets)
    tabs = []
    for sheet in sheets:
        rid = attr(sheet, "id")
        title = sheet.get("name") or ""
        if not title:
            report.skip(f"Missing worksheet name for relationship {rid}.")
        elif titles[title] > 1:
            report.skip(f"Duplicate worksheet name {title}.")
        rel = book_rels.get(rid)
        kind = ""
        try:
            if not rid or rid not in book_rels:
                raise ValueError("missing workbook relationship")
            if rel is None or ids[rid] > 1:
                raise ValueError(f"duplicate workbook relationship {rid}")
            if rel.get("TargetMode", "Internal") != "Internal":
                raise ValueError("external or invalid worksheet target")
            kind = rel.get("Type", "").rsplit("/", 1)[-1]
            if kind not in {"worksheet", "chartsheet"} or not rel.get("Target"):
                raise ValueError("invalid workbook relationship")
            path = member_path("xl/workbook.xml", rel.attrib["Target"])
            if path not in z.NameToInfo:
                raise ValueError(f"missing worksheet part {path}")
        except ValueError as exc:
            report.skip(f"Skipped worksheet {title}: {exc}.")
            path = None
        tabs.append((sheet, title, path, kind))
    paths = Counter(path for _, _, path, _ in tabs if path)
    for sheet, title, path, kind in tabs:
        if path and paths[path] > 1:
            report.skip(f"Skipped worksheet {title}: ambiguous worksheet target {path}.")
            path = None
        yield sheet, title, path, kind


def workbook_chart_data(z, tabs, shared):
    from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter

    from .excel_charts import ChartData

    # Discover chart sources through relationship parts without expanding worksheets.
    data = ChartData((title, path if kind == "worksheet" else None) for _, title, path, kind in tabs)
    for _, title, path, _ in tabs:
        if path is None:
            continue
        seen = set()
        for drawing in local_parts(z, path, "drawing"):
            for part in local_parts(z, drawing, "chart"):
                if part in seen:
                    continue
                seen.add(part)
                try:
                    data.collect(title, xml(z, part))
                except OPTIONAL_PART_ERRORS:
                    continue  # drawing_charts reports failures at the anchor.

    # Even the final requested coordinate can recur later. Scan through sheetData
    # but retain only the bounded set of requested positions.
    for title, requested in data.cells.items():
        row_number = 0
        path, = data.sheets[title]
        try:
            for row in worksheet_nodes(z, path):
                if tag(row) != "row":
                    continue
                row_number, conflict = worksheet_row(row, row_number)
                columns = requested.get(row_number, {})
                column = 0
                for cell in row.findall("{*}c"):
                    ref = cell.get("r")
                    cell_row, column = coordinate_to_tuple(ref) if ref else (row_number, column + 1)
                    if conflict or cell_row != row_number:
                        for position in (row_number, cell_row):
                            if column in requested.get(position, {}):
                                requested[position][column] = ("", f"conflicting coordinate {ref} in row {row_number}")
                        continue
                    if column in columns:
                        ref = ref or f"{get_column_letter(column)}{row_number}"
                        if columns[column] is not None:
                            columns[column] = ("", f"duplicate cell {ref}")
                        else:
                            data.store(columns, column, *chart_cell(cell, shared, ref))
        except WORKSHEET_ERRORS as exc:
            data.failures[title] = f"unreadable worksheet ({exc})"
    return data


def drawing_charts(z, path, drawing_rel, title, report, chart_data):
    from openpyxl.utils.cell import get_column_letter

    drawing = path
    try:
        if drawing_rel is None or not drawing_rel.get("Type", "").endswith("/drawing") or drawing_rel.get("TargetMode") == "External":
            raise ValueError("missing or external drawing relationship")
        drawing = member_path(path, drawing_rel.attrib["Target"])
        targets = relationships(z, drawing, unique=True)
        anchors = xml(z, drawing)
    except OPTIONAL_PART_ERRORS as exc:
        report.skip(f"Unreadable drawing on sheet {title} ({drawing}): {exc}")
        return
    for anchor in anchors:
        for chart in anchor.findall(".//{*}chart"):
            part = drawing
            try:
                dest = targets.get(attr(chart, "id"))
                if dest is None or not dest.get("Type", "").endswith("/chart") or dest.get("TargetMode") == "External":
                    raise ValueError("missing or external chart relationship")
                part = member_path(drawing, dest.attrib["Target"])
                meta = {"sheet": title, "chart_path": part}
                for marker, field in (("from", "cell"), ("to", "end_cell")):
                    corner = anchor.find("{*}" + marker)
                    if corner is not None:
                        column = get_column_letter(1 + int(corner.findtext("{*}col", "")))
                        row = 1 + int(corner.findtext("{*}row", ""))
                        meta[field] = f"{column}{row}"
                position = anchor.find("{*}pos")
                if position is not None:
                    meta["anchor_position_emu"] = [int(position.attrib[k]) for k in ("x", "y")]
                yield from chart_elements(xml(z, part), meta, report, chart_data)
            except OPTIONAL_PART_ERRORS as exc:
                report.skip(f"Unreadable chart on sheet {title} ({part}): {exc}")


def workbook(data, report, *, large_workbook=False):
    from openpyxl.styles.numbers import (
        BUILTIN_FORMATS,
        is_date_format,
        is_timedelta_format,
    )
    from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter
    from openpyxl.utils.datetime import MAC_EPOCH, WINDOWS_EPOCH, from_excel

    with archive(data, large_workbook=large_workbook) as z:
        book = xml(z, "xl/workbook.xml")
        shared = list(xml(z, "xl/sharedStrings.xml")) if "xl/sharedStrings.xml" in z.namelist() else []
        styles, cell_fonts = [], []
        if "xl/styles.xml" in z.namelist():
            style = xml(z, "xl/styles.xml")
            number_formats = dict(BUILTIN_FORMATS)
            for num in style.findall("./{*}numFmts/{*}numFmt"):
                number_formats[int(num.get("numFmtId"))] = num.get("formatCode")
            fonts = []
            for font in style.findall("./{*}fonts/{*}font"):
                marks = set()
                apply(font, marks)
                fonts.append(marks)
            for xf in style.findall("./{*}cellXfs/{*}xf"):
                index = int(xf.get("fontId", "0"))
                cell_fonts.append(fonts[index] if 0 <= index < len(fonts) else set())
            styles = [number_formats.get(int(x.get("numFmtId", "0")), "") for x in style.findall("./{*}cellXfs/{*}xf")]
        props = book.find("{*}workbookPr")
        epoch = MAC_EPOCH if props is not None and props.get("date1904") in {"true", "1"} else WINDOWS_EPOCH
        for name in book.findall("./{*}definedNames/{*}definedName"):
            if name.get("name"):
                yield {"type": "defined_name", "text": name.get("name"), "name": name.get("name"),
                       "definition": name.text or "", **{key: name.get(key) for key in ("localSheetId", "hidden") if key in name.attrib}}
        tabs = list(workbook_tabs(z, book, report))

        @cache
        def chart_data():
            # Ordinary and fully cached workbooks never perform the selective pass.
            return workbook_chart_data(z, tabs, shared)

        for sheet, title, path, kind in tabs:
            if path is None:
                continue
            try:
                sheet_rels = relationships(z, path, unique=True)
                if kind == "chartsheet":
                    for drawing in xml(z, path).findall("{*}drawing"):
                        yield from drawing_charts(z, path, sheet_rels.get(attr(drawing, "id")), title, report, chart_data)
                    continue
                merges = []
                row_number = 0
                for row in worksheet_nodes(z, path, merges):
                    if tag(row) == "drawing":
                        yield from drawing_charts(z, path, sheet_rels.get(attr(row, "id")), title, report, chart_data)
                        continue
                    if tag(row) != "row":
                        yield from sheet_feature(row, title, sheet_rels, report)
                        continue
                    row_number, conflict = worksheet_row(row, row_number)
                    cells, rich = [], []
                    column = 0
                    for c in row.findall("{*}c"):
                        ref = c.get("r")
                        cell_row, column = coordinate_to_tuple(ref) if ref else (row_number, column + 1)
                        ref = ref or f"{get_column_letter(column)}{row_number}"
                        if conflict or cell_row != row_number:
                            report.skip(f"Conflicting cell coordinate {title}!{ref} in row {row_number}.")
                        raw = c.findtext("{*}v") or None
                        formula = c.find("{*}f")
                        value = raw
                        kind = c.get("t", "n")
                        idx = int(c.get("s", "0"))
                        number_format = styles[idx] if 0 <= idx < len(styles) else ""
                        base = cell_fonts[idx] if 0 <= idx < len(cell_fonts) else set()
                        runs = []
                        duration = None
                        if kind == "s" and raw is not None:
                            runs = spreadsheet_runs(shared[int(raw)], base)
                            value = formatted(runs)["text"]
                        elif kind == "inlineStr":
                            string = c.find("{*}is")
                            runs = spreadsheet_runs(string, base) if string is not None else []
                            value = formatted(runs)["text"]
                        elif kind == "b" and raw is not None:
                            value = "TRUE" if raw == "1" else "FALSE"
                        elif kind == "n" and raw is not None and is_date_format(number_format):
                            try:
                                if is_timedelta_format(number_format):
                                    duration = from_excel(float(raw), epoch, timedelta=True)
                                    value = str(duration)
                                else:
                                    value = from_excel(float(raw), epoch).isoformat()
                            except (ValueError, OverflowError):
                                report.skip(f"Kept the original date serial at {title}!{ref}.")
                        if value is None and formula is None:
                            continue
                        cell = {"cell": ref, "value": value,
                                "value_type": {"s": "string", "inlineStr": "string", "str": "string",
                                               "b": "boolean", "n": "number", "d": "date", "e": "error"}.get(kind, kind)}
                        if raw is not None and kind not in {"s", "inlineStr"}:
                            cell["raw_value"] = raw
                        if number_format and kind in {"n", "d"}:
                            cell["number_format"] = number_format
                        if duration is not None:
                            cell["duration_seconds"] = duration.total_seconds()
                        if formula is not None:
                            cell.update(formula=formula.text, formula_attributes=formula.attrib, cached=raw)
                        if kind == "e":
                            cell["error"] = raw
                        display = value if value is not None else "=" + (cell.get("formula") or "[shared formula]")
                        marked = formatted(runs or [run(display, base)])
                        if "runs" in marked:
                            rich.append({"row": 0, "column": len(cells), "runs": marked["runs"]})
                        cells.append(cell)
                    if cells:
                        values = [str(c["value"]) if c["value"] is not None else "=" + (c.get("formula") or "[shared formula]") for c in cells]
                        yield table([values], sheet=title, row=str(row_number), cells=cells,
                                    **({"row_hidden": True} if row.get("hidden") in {"true", "1"} else {}),
                                    sheet_state=sheet.get("state", "visible"), **({"formatted_cells": rich} if rich else {}))
                if merges:
                    yield {"type": "merged_ranges", "sheet": title, "ranges": merges, "text": ", ".join(merges)}
                yield from worksheet_comments(z, path, title)
            except WORKSHEET_ERRORS as exc:
                report.skip(f"Stopped reading worksheet {title}: {exc}")


def slide_runs(paragraph):
    resolve_slide_alternatives(paragraph._p)
    defaults = paragraph._p.find("./{*}pPr/{*}defRPr")
    runs = []
    for child in paragraph._p:
        kind = tag(child)
        if kind == "br":
            runs.append(run("\n"))
        elif kind in {"m", "oMath", "oMathPara"}:
            runs.extend(run(n.text, role="math") for n in child.iterfind(".//{*}t") if n.text)
        elif kind in {"fld", "r"}:
            props = dict(defaults.attrib) if defaults is not None else {}
            style = child.find("{*}rPr")
            if style is not None:
                props.update(style.attrib)
            marks = set()
            for key, mark in (("b", "bold"), ("i", "italic")):
                if props.get(key) in {"1", "true"}:
                    marks.add(mark)
            if props.get("strike") in {"sngStrike", "dblStrike"}:
                marks.add("strikethrough" if props["strike"] == "sngStrike" else "double_strikethrough")
            if props.get("u", "none") != "none":
                marks.add("underline")
            baseline = int(props.get("baseline", "0"))
            if baseline:
                marks.add("superscript" if baseline > 0 else "subscript")
            if style is not None and style.find("{*}highlight") is not None:
                marks.add("highlight")
            link = style.find("{*}hlinkClick") if style is not None else None
            rel = paragraph.part.rels.get(attr(link, "id")) if link is not None else None
            href = rel.target_ref if rel is not None and rel.is_external else None
            runs.append(run(child.findtext("{*}t") or "", marks, **({"href": href} if href else {})))
    return runs


def slide_frame_runs(frame):
    runs = []
    for index, paragraph in enumerate(frame.paragraphs):
        if index:
            runs.append(run("\n"))
        runs.extend(slide_runs(paragraph))
    return runs


def chart_elements(root, meta, report, chart_data=None):
    def lookup(index, axis, formula):
        values, issue = chart_data().resolve(meta["sheet"], formula, axis)
        if issue:
            report.skip(f"Chart series {index} on sheet {meta['sheet']} ({meta['chart_path']}, {axis}): "
                        f"{issue}. Kept the reference {formula[:120]}.")
        return values

    for title in root.findall(".//{*}title"):
        text = "".join(t.text or "" for t in title.iterfind(".//{*}t"))
        if not text:
            text = title.findtext(".//{*}pt/{*}v", "")
        if text:
            yield {"type": "paragraph", "text": text, "part": "chart_title", **meta}
    for index, series in enumerate(root.findall(".//{*}ser"), 1):
        name = series.findtext("./{*}tx/{*}v") or series.findtext("./{*}tx//{*}pt/{*}v") or ""
        name_ref = series.findtext("./{*}tx/{*}strRef/{*}f")
        if chart_data and not name and name_ref is not None and series.find("./{*}tx//{*}pt") is None:
            name = lookup(index, "tx", name_ref).get(0, "")
            if not name:
                yield {"type": "chart_reference", "text": name_ref or "tx", "series": index, "axis": "tx", **meta}
        columns = []
        references = {}
        for key, label in (("cat", "Category"), ("xVal", "X"), ("val", name or "Value"),
                           ("yVal", name or "Y"), ("bubbleSize", "Bubble size")):
            source = series.find("{*}" + key)
            if source is None:
                continue
            formula = source.findtext(".//{*}f")
            if formula is not None and chart_data:
                references[key] = formula
            levels = source.findall(".//{*}lvl")
            for level in reversed(levels or [source]):
                values = {}
                points = level.findall(".//{*}pt")
                for point in points:
                    try:
                        point_index = int(point.get("idx", ""))
                        if point_index < 0:
                            raise ValueError("negative index")
                    except ValueError:
                        location = (f"sheet {meta['sheet']} ({meta['chart_path']})" if "sheet" in meta
                                    else f"slide {meta['slide']} ({meta['shape']})")
                        report.skip(f"Skipped an invalid point index in chart series {index} on {location} ({key}).")
                        continue
                    values[point_index] = point.findtext("{*}v", "")
                if not values and formula is not None:
                    yield {"type": "chart_reference", "text": formula or key,
                           "series": index, "axis": key, **meta}
                    if chart_data and not points and not levels:
                        values = lookup(index, key, formula)
                    else:
                        location = f" on sheet {meta['sheet']}" if "sheet" in meta else ""
                        report.skip(f"Chart series {index}{location} has no cached data for “{label}”. "
                                    "The export includes the cell reference.")
                columns.append((label, values))
        indices = sorted({i for _, values in columns for i in values})
        if columns:
            rows = [[label for label, _ in columns]]
            rows.extend([values.get(i, "") for _, values in columns] for i in indices)
            yield table(rows, part="chart_series", series=index, series_name=name,
                        point_indices=indices, **({"series_name_ref": name_ref} if name_ref else {}),
                        **({"axis_references": references} if references else {}), **meta)
    if root.find(".//{*}ser") is None:
        plots = root.findall(".//{*}plotArea/*")
        for plot in plots:
            if tag(plot).endswith("Chart"):
                yield {"type": "chart", "text": tag(plot), "chart_type": tag(plot), "series_count": 0, **meta}


MARKUP_COMPATIBILITY = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
SLIDE_MARKUP_NAMESPACES = {
    "http://schemas.openxmlformats.org/drawingml/2006/main",
    "http://schemas.openxmlformats.org/presentationml/2006/main",
    "http://schemas.microsoft.com/office/powerpoint/2010/main",
    "http://schemas.microsoft.com/office/drawing/2010/main",
}


def resolve_slide_alternatives(tree):
    pending = list(reversed(tree))
    while pending:
        node = pending.pop()
        if node.tag != MARKUP_COMPATIBILITY + "AlternateContent":
            pending.extend(reversed(node))
            continue
        branch = None
        for choice in node.findall(MARKUP_COMPATIBILITY + "Choice"):
            requirements = choice.get("Requires", "").split()
            if requirements and all(choice.nsmap.get(prefix) in SLIDE_MARKUP_NAMESPACES for prefix in requirements):
                branch = choice
                break
        if branch is None:
            branch = node.find(MARKUP_COMPATIBILITY + "Fallback")
        parent = node.getparent()
        position = parent.index(node)
        parent.remove(node)
        if branch is not None:
            children = list(branch)
            for index, child in enumerate(children, position):
                parent.insert(index, child)
            pending.extend(reversed(children))


def presentation(data, report, child=None):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.shapes.picture import Picture

    from .strict_pptx import presentation_stream
    deck = Presentation(presentation_stream(data))

    def shapes(group, number, transform=(1, 1, 0, 0), inherited_from=None):
        resolve_slide_alternatives(group._spTree)
        for shape in group:
            if inherited_from and shape.is_placeholder:
                continue
            properties = shape._element.xpath("./*/p:cNvPr")
            if properties and properties[0].get("hidden") in {"1", "true"}:
                continue
            meta = {"slide": number, "shape": shape.name}
            if slide._element.get("show") in {"0", "false"}:
                meta["slide_hidden"] = True
            if inherited_from:
                meta["inherited_from"] = inherited_from
            sx, sy, tx, ty = transform
            if shape.is_placeholder:
                from pptx.enum.shapes import PP_PLACEHOLDER
                if shape.placeholder_format.type in {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE}:
                    meta["slide_role"] = "title"
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                xfrm = shape._element.grpSpPr.xfrm
                if xfrm is not None and xfrm.chOff is not None and xfrm.chExt is not None and xfrm.chExt.cx and xfrm.chExt.cy:
                    gx, gy = shape.width / xfrm.chExt.cx, shape.height / xfrm.chExt.cy
                    inner = (sx * gx, sy * gy, tx + sx * (shape.left - gx*xfrm.chOff.x),
                             ty + sy * (shape.top - gy*xfrm.chOff.y))
                else:
                    inner = transform
                yield from shapes(shape.shapes, number, inner, inherited_from)
            elif shape.has_chart:
                yield from chart_elements(shape.chart._chartSpace, meta, report)
            elif shape.has_table:
                rows, rich = [], []
                for ri, row in enumerate(shape.table.rows):
                    values = []
                    for ci, cell in enumerate(row.cells):
                        content = formatted(slide_frame_runs(cell.text_frame))
                        values.append(content["text"])
                        if "runs" in content:
                            rich.append({"row": ri, "column": ci, "runs": content["runs"]})
                    rows.append(values)
                yield table(rows, **meta, **({"formatted_cells": rich} if rich else {}))
            elif shape.has_text_frame:
                for p in shape.text_frame.paragraphs:
                    content = formatted(slide_runs(p))
                    if content["text"].strip():
                        level = p.level
                        if shape.is_placeholder and (p._p.pPr is None or p._p.pPr.get("lvl") is None):
                            layout = shape.part.slide.slide_layout.placeholders.get(idx=shape.placeholder_format.idx)
                            if layout is not None and layout.has_text_frame:
                                level = layout.text_frame.paragraphs[0].level
                        if transform != (1, 1, 0, 0) and shape.left is not None and shape.top is not None:
                            meta["shape_center_emu"] = [round(tx + sx*(shape.left + shape.width/2)),
                                                        round(ty + sy*(shape.top + shape.height/2))]
                        yield {"type": "paragraph", **content, "list_level": level, **meta}
            elif isinstance(shape, Picture):
                try:
                    picture = shape.image
                    stream = picture_elements(picture.ext, picture.blob, report, skip_solid_background=True, embedded=True)
                    for el in stream:
                        el.pop("page", None)
                        yield dict(el, **meta)
                except (KeyError, OSError, ValueError) as exc:
                    report.skip(f"Slide {number}, picture {shape.name}: {exc}")
            elif shape.shape_type == MSO_SHAPE_TYPE.LINE:
                yield {**meta, "type":"connector", "text":"",
                       "start_emu":[round(tx+sx*shape.begin_x),round(ty+sy*shape.begin_y)],
                       "end_emu":[round(tx+sx*shape.end_x),round(ty+sy*shape.end_y)]}
            elif shape.shape_type == MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT:
                extracted = False
                if str(shape.ole_format.prog_id).startswith("MSGraph."):
                    try:
                        from .graph import graph_table
                        yield {**graph_table(shape.ole_format.blob), **meta}
                        extracted = True
                    except (KeyError, ValueError, OSError, struct.error) as exc:
                        report.skip(f"Slide {number}: unreadable chart data: {exc}")
                elif child:
                    obj = next(iter(shape._element.xpath(".//p:oleObj")), None)
                    rid = attr(obj, "id") if obj is not None else None
                    rel = shape.part.rels.get(rid)
                    if rel is not None and not rel.is_external:
                        embedded = rel.target_part
                        # A generic OLE object can contain private application data.
                        # Dispatch named package parts and recognizable Office containers.
                        blob = embedded.blob
                        readable = (rel.reltype.endswith("/package") or
                                    blob.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")))
                        if readable:
                            for el in child(str(embedded.partname).lstrip("/"), blob):
                                yield {**el, **meta, "part": "embedded_object"}
                                extracted = True
                # Office includes a rendered preview for many embedded objects.
                if extracted and any(n.get("showAsIcon") in {"1", "true"} for n in shape._element.xpath(".//p:oleObj")):
                    continue
                for blip in shape._element.xpath(".//a:blip"):
                    rid = attr(blip, "embed")
                    if not rid:
                        continue
                    try:
                        picture = shape.part.related_part(rid)
                        ext = picture.partname.ext.lower()
                        stream = picture_elements(ext, picture.blob, report, skip_solid_background=True)
                        for el in stream:
                            yield {**el, **meta, "part": "object_preview"}
                    except (KeyError, ValueError, OSError) as exc:
                        report.skip(f"Slide {number}: unreadable object preview: {exc}")
                if not extracted:
                    report.skip(f"Slide {number}: embedded object data is unavailable for {shape.name}.")
            elif (diagram := shape._element.find(".//{*}relIds")) is not None and attr(diagram, "dm"):
                try:
                    data_part = shape.part.related_part(attr(diagram, "dm"))
                    model = ET.fromstring(data_part.blob)
                except (KeyError, ValueError, ET.ParseError) as exc:
                    report.skip(f"Slide {number}: unreadable SmartArt model for {shape.name}: {exc}")
                    continue
                for point in model.findall(".//{*}ptLst/{*}pt"):
                    for paragraph in point.findall("./{*}t/{*}p"):
                        text = "".join(t.text or "" for t in paragraph.findall(".//{*}t"))
                        if text.strip():
                            yield {"type": "paragraph", "part": "diagram", "text": text,
                                   "diagram_node": point.get("modelId"), **meta}
            else:
                report.skip(f"Slide {number}: skipped {shape.name} ({shape.shape_type}).")

    def slide_elements(slide, number):
        try:
            yield from shapes(slide.shapes, number)
            if slide._element.get("showMasterSp") not in {"0", "false"}:
                layout = slide.slide_layout
                if layout._element.get("showMasterSp") not in {"0", "false"}:
                    yield from shapes(layout.slide_master.shapes, number, inherited_from="slide_master")
                yield from shapes(layout.shapes, number, inherited_from="slide_layout")
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame
                if notes is not None and notes.text.strip():
                    yield {"type": "speaker_notes", **formatted(slide_frame_runs(notes)), "slide": number,
                           **({"slide_hidden": True} if slide._element.get("show") in {"0", "false"} else {})}
        except (KeyError, ValueError, OSError) as exc:
            report.skip(f"Stopped reading slide {number}: {exc}")

    for number, slide in enumerate(deck.slides, 1):
        elements = slide_elements(slide, number)
        first = next(elements, None)
        if first is None:
            yield {"type": "slide", "text": "", "slide": number, "slide_status": "no_extracted_content",
                   **({"slide_hidden": True} if slide._element.get("show") in {"0", "false"} else {})}
        else:
            yield first
            yield from elements
