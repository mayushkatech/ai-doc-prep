"""Readers for packaged documents whose reading order lives outside the text."""
import posixpath
import re
from urllib.parse import unquote, urlsplit

from defusedxml import ElementTree as ET
from openpyxl.utils import get_column_letter, coordinate_to_tuple

from .common import ParseError, Report, archive, table
from .textual import html_elements
from .formatting import formatted, run
from .visual import image_elements


def member_path(part, target):
    url = urlsplit(target)
    if url.scheme or url.netloc:
        raise ValueError("External resource")
    path = posixpath.normpath(posixpath.join(posixpath.dirname(part), unquote(url.path))).lstrip("/")
    if path == ".." or path.startswith("../"):
        raise ValueError("Resource outside the package")
    return path


def epub(data, report):
    with archive(data) as z:
        container = ET.fromstring(z.read("META-INF/container.xml"))
        opf = container.find(".//{*}rootfile").attrib["full-path"]
        package = ET.fromstring(z.read(opf))
        manifest = {i.get("id"): i for i in package.findall("./{*}manifest/{*}item")}
        for index, ref in enumerate(package.findall("./{*}spine/{*}itemref"), 1):
            try:
                item_id = ref.get("idref")
                visited = set()
                while item_id not in visited:
                    visited.add(item_id)
                    item = manifest[item_id]
                    if item.get("media-type") in {"application/xhtml+xml", "text/html"}:
                        break
                    item_id = item.get("fallback")
                    if item_id is None:
                        break
                path = member_path(opf, item.attrib["href"])
                media_type = item.get("media-type")
                if media_type not in {"application/xhtml+xml", "text/html"}:
                    report.skip(f"Unsupported EPUB spine item {path}.")
                    continue
                readable = False
                content = z.read(path)
                encoding = None
                if media_type == "application/xhtml+xml":
                    # XHTML uses XML's UTF-8 default, including chapters handled by the HTML table parser.
                    declaration = re.match(rb"<\?xml\s[^>]*\bencoding\s*=\s*['\"]([A-Za-z0-9._-]+)['\"]",
                                           content[:1024].removeprefix(b"\xef\xbb\xbf"))
                    encoding = declaration[1].decode("ascii") if declaration else "utf-8"
                for el in html_elements(content, encoding=encoding):
                    readable |= bool(el["text"].strip())
                    yield dict(el, part=path, spine_index=index)
                if not readable:
                    report.skip(f"No readable text or image description in EPUB spine item {path}.")
            except (KeyError, ValueError, OSError) as exc:
                report.skip(f"Skipped EPUB spine item {index}: {exc}")


NS = {name: "{urn:oasis:names:tc:opendocument:xmlns:" + uri + ":1.0}"
      for name, uri in [("office", "office"), ("text", "text"), ("table", "table"),
                        ("draw", "drawing"), ("presentation", "presentation")]}
O, T, S, D, P = (NS[k] for k in ("office", "text", "table", "draw", "presentation"))


STYLE = "{urn:oasis:names:tc:opendocument:xmlns:style:1.0}"
FO = "{urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0}"
HREF = "{http://www.w3.org/1999/xlink}href"


def od_table_rows(node):
    for child in node:
        if child.tag == S + "table-row":
            yield child
        elif child.tag in {S + "table-header-rows", S + "table-rows", S + "table-row-group"}:
            yield from od_table_rows(child)


def od_runs(node, styles, inherited=None, href=None, frame_text=None):
    marks = set(inherited or ())
    family = "paragraph" if node.tag in {T + "p", T + "h"} else "text"
    name = node.get(T + "style-name")
    chain = []
    while (family, name) in styles and name not in chain:
        chain.append(name)
        name = styles[family, name].get(STYLE + "parent-style-name")
    for name in reversed(chain):
        props = styles[family, name].find(STYLE + "text-properties")
        if props is None:
            continue
        for attr, mark, inactive in ((FO + "font-weight", "bold", {"normal", "400"}),
                                     (FO + "font-style", "italic", {"normal"}),
                                     (STYLE + "text-underline-style", "underline", {"none"}),
                                     (STYLE + "text-line-through-style", "strikethrough", {"none"})):
            value = props.get(attr)
            if value is not None:
                if value in inactive:
                    marks.discard(mark)
                else:
                    marks.add(mark)
        strike_type = props.get(STYLE + "text-line-through-type")
        if props.get(STYLE + "text-line-through-style") == "none" or strike_type == "none":
            marks.difference_update(("strikethrough", "double_strikethrough"))
        elif strike_type == "double":
            marks.discard("strikethrough")
            marks.add("double_strikethrough")
        elif strike_type == "single":
            marks.discard("double_strikethrough")
            marks.add("strikethrough")
    href = node.get(HREF, href)
    extra = {"href": href} if href else {}
    if node.tag == D + "frame" and frame_text and node.find(D + "image") is not None:
        yield from frame_text(node, marks)
        return
    if node.tag == T + "note":
        return
    if node.tag == T + "s":
        yield run(" " * min(4096, int(node.get(T + "c", 1))), marks, **extra)
    elif node.tag in {T + "tab", T + "line-break", T + "soft-page-break"}:
        yield run("\t" if node.tag == T + "tab" else "\n", marks, **extra)
    else:
        if node.text and not ("\n" in node.text and not node.text.strip() and len(node)):
            yield run(node.text, marks, **extra)
        for child in node:
            yield from od_runs(child, styles, marks, href, frame_text)
            if child.tail and not ("\n" in child.tail and not child.tail.strip() and child is node[-1]):
                yield run(child.tail, marks, **extra)


def od_cell(paragraphs, styles, frame_text=None):
    runs = []
    for index, para in enumerate(paragraphs):
        if index:
            runs.append(run("\n"))
        runs.extend(od_runs(para, styles, frame_text=frame_text))
    return formatted(runs)


def od_sheet(sheet, styles):
    title = sheet.get(S + "name", "")
    row_number = 1
    for row in sheet.iter(S + "table-row"):
        repeat_rows = int(row.get(S + "number-rows-repeated", 1))
        cells, rich, comments = [], [], []
        col = 1
        for cell in row:
            if cell.tag not in {S + "table-cell", S + "covered-table-cell"}:
                continue
            repeat = int(cell.get(S + "number-columns-repeated", 1))
            ref = f"{get_column_letter(col)}{row_number}"
            for note in cell.findall(O + "annotation"):
                content = od_cell(note.findall(T + "p"), styles)
                if content["text"]:
                    meta = {"sheet": title, "cell": ref}
                    for field in ("creator", "date"):
                        value = note.findtext("{http://purl.org/dc/elements/1.1/}" + field)
                        if value:
                            meta["author" if field == "creator" else "date"] = value
                    comments.append(dict(type="comment", **meta, **content))
            paragraphs = cell.findall(T + "p")
            content = od_cell(paragraphs, styles)
            value = content["text"]
            raw = next((cell.get(O + key) for key in ("value", "string-value", "date-value",
                        "time-value", "boolean-value") if cell.get(O + key) is not None), None)
            formula = cell.get(S + "formula")
            if formula and cell.get(O + "value-type") == "string" and raw is None and paragraphs and not value:
                raw = ""
            if value or raw is not None or formula:
                record = {"cell": ref, "value": value or raw, "cached": raw}
                if cell.get(O + "value-type"):
                    record["value_type"] = cell.get(O + "value-type")
                if cell.get(O + "currency"):
                    record["currency"] = cell.get(O + "currency")
                if formula:
                    record["formula"] = formula
                if repeat != 1:
                    record["repeated_columns"] = repeat
                for key in ("number-columns-spanned", "number-rows-spanned"):
                    if S + key in cell.attrib:
                        record[key] = int(cell.get(S + key))
                if "runs" in content:
                    rich.append({"row": 0, "column": len(cells), "runs": content["runs"]})
                cells.append(record)
            col += repeat
        if cells:
            yield table([[c["value"] if c["value"] is not None else c["formula"] for c in cells]], sheet=title, row=str(row_number),
                        repeated_rows=repeat_rows, cells=cells, **({"formatted_cells": rich} if rich else {}))
        yield from comments
        row_number += repeat_rows
    form = "{urn:oasis:names:tc:opendocument:xmlns:form:1.0}"
    for control in sheet.iter():
        label = control.get(form + "label")
        if label:
            yield {"type": "form_control", "text": label, "sheet": title,
                   "control": control.tag.rsplit("}", 1)[-1]}


def chart_series(root, styles):
    chart = "{urn:oasis:names:tc:opendocument:xmlns:chart:1.0}"
    plot = root.find(".//" + chart + "plot-area")
    sheet = root.find(".//" + S + "table")
    if plot is None or sheet is None:
        return
    sheet_name = sheet.get(S + "name", "")
    cells = {coordinate_to_tuple(c["cell"]): c["value"] for row in od_sheet(sheet, styles)
             for c in row.get("cells", [])}

    def values(address):
        ends = []
        for ref in address.split(":"):
            match = re.fullmatch(r"(?:(.*?)\.)?\$?([A-Z]+)\$?([1-9]\d*)", ref)
            if not match or (match[1] or "").strip("'") not in {"", sheet_name}:
                raise ValueError("Unsupported local chart range")
            ends.append(coordinate_to_tuple(match[2] + match[3]))
        (r1,c1), (r2,c2) = ends[0], ends[-1]
        if len(ends)>2 or r2<r1 or c2<c1 or (r2-r1+1)*(c2-c1+1)>100000:
            raise ValueError("Invalid or oversized chart range")
        return [str(cells.get((r,c), "")) for r in range(r1,r2+1) for c in range(c1,c2+1)]

    categories = plot.find(".//" + chart + "categories")
    if categories is None:
        return
    labels = values(categories.get(S + "cell-range-address", ""))
    for index, series in enumerate(plot.findall(chart + "series"), 1):
        names = values(series.get(chart + "label-cell-address", ""))
        data = values(series.get(chart + "values-cell-range-address", ""))
        if len(names)!=1 or len(data)!=len(labels):
            raise ValueError("Inconsistent chart series and category ranges")
        yield table([["Category", names[0]], *[list(row) for row in zip(labels,data)]],
                    part="chart_series", series=index, series_name=names[0])


def opendocument(fmt, data, report):
    with archive(data) as z:
        root = ET.fromstring(z.read("content.xml"))
        body = root.find(O + "body")
        if body is None:
            raise ParseError("damaged", "Missing OpenDocument body.")
        for node in body.iter():
            if node.tag in (T + "bookmark", T + "bookmark-start") and node.get(T + "name"):
                yield {"type": "bookmark", "text": node.get(T + "name"), "bookmark_name": node.get(T + "name")}
            elif node.tag == S + "named-range" and node.get(S + "name"):
                yield {"type": "named_range", "text": node.get(S + "name"),
                       "name": node.get(S + "name"), "range": node.get(S + "cell-range-address", ""),
                       "base_cell": node.get(S + "base-cell-address", "")}
        roots = [root]
        if "styles.xml" in z.namelist():
            roots.insert(0, ET.fromstring(z.read("styles.xml")))
        styles = {(n.get(STYLE + "family"), n.get(STYLE + "name")): n
                  for part in roots for n in part.iter(STYLE + "style")}
        if fmt == "ods":
            for sheet in body.findall(f"./{O}spreadsheet/{S}table"):
                yield from od_sheet(sheet, styles)
            return
        image_cache = {}
        list_styles = {n.get(STYLE + "name"): n for part in roots for n in part.iter(T + "list-style")}
        list_ends, previous_ends = {}, {}

        def paragraph_properties(node):
            level = node.get(T + "outline-level", "1") if node.tag == T + "h" else None
            page_style = None
            break_before = None
            name = node.get(T + "style-name")
            seen = set()
            while ("paragraph", name) in styles and name not in seen:
                seen.add(name)
                style = styles["paragraph", name]
                if level is None:
                    level = style.get(STYLE + "default-outline-level")
                if page_style is None:
                    page_style = style.get(STYLE + "master-page-name")
                properties = style.find(STYLE+"paragraph-properties")
                if properties is not None and break_before is None:
                    break_before = properties.get(FO+"break-before")
                name = style.get(STYLE + "parent-style-name")
            return int(level or 0), page_style, break_before

        def frame_text(frame, marks):
            # Multiple images in a frame are alternate renderings of the same object.
            description = " ".join("".join(n.itertext()) for n in frame
                                   if n.tag.rsplit("}", 1)[-1] in {"title", "desc"}).strip()
            details = {}
            if name := frame.get(D + "name"):
                details["frame_name"] = name
            if description:
                details["description"] = description
            obj = frame.find(D+"object")
            if obj is not None and obj.get(HREF):
                href = obj.get(HREF)
                try:
                    part = member_path("content.xml",href.rstrip("/")+"/content.xml")
                    content = ET.fromstring(z.read(part))
                    if content.tag == "{http://www.w3.org/1998/Math/MathML}math":
                        label = next((a.text.strip() for a in content.findall(".//{*}annotation")
                                      if a.text and a.text.strip()),None)
                        if label:
                            yield run(label,marks,embedded_object=part,**details)
                            return
                    values = [item["text"] for sheet in content.findall(f"./{O}body/{O}spreadsheet/{S}table")
                              for item in od_sheet(sheet,styles) if item["text"]]
                    if values:
                        yield run("\n".join(values),marks,embedded_object=part,**details)
                        return
                except (ValueError,KeyError,ET.ParseError):
                    pass
            graphic = None
            for image in frame.findall(D + "image"):
                href = image.get(HREF, "")
                if not href.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".tif", ".webp")):
                    continue
                try:
                    path = member_path("content.xml", href)
                    if path not in image_cache:
                        image_cache[path] = list(image_elements(z.read(path), Report(), embedded=True))
                    if image_cache[path]:
                        if all(e["type"] == "image" for e in image_cache[path]):
                            graphic = run(description,marks,image=path,**details,
                                          **{k:v for k,v in image_cache[path][0].items()
                                             if k in ("ocr_status","image_sha256","pixel_size","unrecognized_regions")})
                            continue
                        review = [dict(w, image=path, frame=e["page"]) for e in image_cache[path]
                                  for w in e.get("ocr_review", [])]
                        yield run("\n".join(e["text"] for e in image_cache[path]), marks, image=path, method="ocr",
                                  **details, **({"ocr_review":review} if review else {}))
                        return
                except (KeyError, ValueError, OSError):
                    continue
            if graphic is not None:
                yield graphic
            elif description:
                yield run(description, marks, **details)
            else:
                sources = ", ".join(image.get(HREF, "") for image in frame.findall(D + "image"))
                report.skip(f"OpenDocument image {sources or '(inline)'} had no readable text or description.")

        def nested_odt_table(rows, meta):
            table_depth = meta.get("table_depth", 0)
            for row_number, row in enumerate(rows, 1):
                column = 1
                for cell in row:
                    if cell.tag not in {S + "table-cell", S + "covered-table-cell"}:
                        continue
                    positioning = dict(meta, table_depth=table_depth, source_row=row_number, source_column=column)
                    column += int(cell.get(S + "number-columns-repeated", 1))
                    paragraphs = []
                    for block in cell:
                        if block.tag == S + "table":
                            if paragraphs:
                                yield fragment(paragraphs, positioning)
                                paragraphs.clear()
                            yield from walk(block, dict(meta, table_depth=table_depth + 1))
                        elif block.tag in {T + "p", T + "h"}:
                            paragraphs.append(block)
                    if paragraphs:
                        yield fragment(paragraphs, positioning)

        def fragment(paragraphs, meta):
            content = od_cell(paragraphs, styles, frame_text)
            runs = content.get("runs", [])
            review = [dict(match, row=0, column=0) for value in runs for match in value.get("ocr_review", [])]
            return table([[content["text"]]], **meta,
                         **({"formatted_cells": [{"row": 0, "column": 0, "runs": runs}]} if runs else {}),
                         **({"ocr_review": review} if review else {}))

        def walk(node, meta, depth=0, list_style=None):
            if fmt == "odt" and node.tag == T + "tracked-changes":
                return
            if node.tag == D + "frame" and node.find(D + "image") is not None:
                native_table = node.find(S + "table")
                if native_table is not None:
                    # Impress stores a raster preview beside the editable table.
                    tables = list(walk(native_table, meta, depth, list_style))
                    if any(value.strip() for tbl in tables for row in tbl["rows"] for value in row):
                        for child in node:
                            if child is native_table:
                                yield from tables
                            elif child.tag != D + "image":
                                yield from walk(child, meta, depth, list_style)
                        return
            if node.tag == D + "frame" and (embedded := node.find(D + "object")) is not None:
                href = embedded.get(HREF, "")
                try:
                    part = member_path("content.xml", href) + "/content.xml"
                    if part in z.namelist():
                        root = ET.fromstring(z.read(part))
                        if root.find(".//" + O + "chart") is not None:
                            series = list(chart_series(root, styles))
                            if series:
                                for item in series:
                                    yield {**meta, **item}
                                return
                except (ValueError, KeyError, ET.ParseError) as exc:
                    report.skip(f"Skipped OpenDocument chart {href}: {exc}")
            if node.tag == D + "frame" and node.get(P + "class") == "title":
                meta = dict(meta, slide_role="title")
            if node.tag == P + "notes":
                meta = dict(meta, part="speaker_notes")
            if node.tag == T + "list":
                name = node.get(T + "style-name", list_style)
                style = list_styles.get(name)
                level = next((item for item in style if item.tag == T + "list-level-style-number"
                              and item.get(T + "level") == str(depth + 1)), None) if style is not None else None
                ordinal = int(level.get(T + "start-value", 1)) if level is not None else 1
                if continued := node.get(T + "continue-list"):
                    ordinal = list_ends.get(continued, ordinal - 1) + 1
                elif node.get(T + "continue-numbering") == "true":
                    ordinal = previous_ends.get((name, depth), ordinal - 1) + 1
                for item in node:
                    item_meta = {k: v for k, v in meta.items() if k != "list_ordinal"}
                    if item.tag == T + "list-item" and level is not None:
                        ordinal = int(item.get(T + "start-value", ordinal))
                        item_meta["list_ordinal"] = ordinal
                        ordinal += 1
                    yield from walk(item, item_meta, depth, name)
                previous_ends[name, depth] = ordinal - 1
                if identity := node.get("{http://www.w3.org/XML/1998/namespace}id"):
                    list_ends[identity] = ordinal - 1
                return
            if node.tag in {T + "p", T + "h"}:
                content = formatted(list(od_runs(node, styles, frame_text=frame_text if fmt == "odt" else None)))
                notes = node.findall(".//" + T + "note")
                if notes:
                    content["footnote_ids"] = [n.get(T + "id", "") for n in notes]
                review = [w for r in content.get("runs", []) for w in r.get("ocr_review", [])]
                if review:
                    content["ocr_review"] = review
                if content["text"].strip():
                    level, page_style, break_before = paragraph_properties(node)
                    if break_before == "page":
                        meta = dict(meta, page_break_before=True)
                    if page_style:
                        meta = dict(meta, page_style=page_style)
                    if level:
                        yield dict(meta, type="heading", level=level, **content)
                    elif depth:
                        yield dict(meta, type="list_item", list_level=depth - 1, **content)
                    else:
                        yield dict(meta, type="speaker_notes" if meta.get("part") == "speaker_notes" else "paragraph", **content)
                elif any(r.get("ocr_status") for r in content.get("runs",[])):
                    yield dict(meta, type="image", **content)
                for note in notes:
                    body_node = note.find(T + "note-body")
                    if body_node is not None:
                        note_meta = dict(meta, part=note.get(T + "note-class", "footnote"),
                                         note_id=note.get(T + "id", ""),
                                         citation=note.findtext(T + "note-citation", ""))
                        yield from walk(body_node, note_meta)
                return
            if node.tag == S + "table":
                physical_rows = list(od_table_rows(node))
                if fmt == "odt" and any(cell.find(S + "table") is not None for row in physical_rows for cell in row):
                    yield from nested_odt_table(physical_rows, meta)
                    return
                rows, rich = [], []
                for row in physical_rows:
                    values = []
                    for cell in row:
                        if cell.tag in {S + "table-cell", S + "covered-table-cell"}:
                            content = od_cell(cell.iter(T + "p"), styles, frame_text if fmt == "odt" else None)
                            repeat = int(cell.get(S + "number-columns-repeated", 1))
                            available = max(0, 16384 - len(values))
                            if repeat > available:
                                report.skip("OpenDocument table exceeded 16384 columns.")
                            for _ in range(min(repeat, available)):
                                if "runs" in content:
                                    rich.append({"row": len(rows), "column": len(values), "runs": content["runs"]})
                                values.append(content["text"])
                    rows.append(values)
                if rows:
                    review = [dict(w, row=cell["row"], column=cell["column"]) for cell in rich
                              for r in cell["runs"] for w in r.get("ocr_review", [])]
                    yield table(rows, **meta, **({"formatted_cells": rich} if rich else {}),
                                **({"ocr_review":review} if review else {}))
                return
            if node.tag == D + "image":
                href = node.get("{http://www.w3.org/1999/xlink}href", "")
                try:
                    path = member_path("content.xml", href)
                    if path not in image_cache:
                        if not path.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff")):
                            raise ValueError("Unsupported picture type")
                        image_cache[path] = list(image_elements(z.read(path), Report(), skip_solid_background=True))
                    for el in image_cache[path]:
                        yield {**el, "image": path, **meta}
                except (ValueError, OSError, KeyError) as exc:
                    report.skip(f"Skipped OpenDocument image {href}: {exc}")
                return
            for child in node:
                yield from walk(child, meta, depth + (node.tag == T + "list-item"), list_style)

        if fmt == "odp":
            masters = {n.get(STYLE + "name"): n for part in roots for n in part.iter(STYLE + "master-page")}
            for index, page in enumerate(body.findall(f"./{O}presentation/{D}page"), 1):
                meta = {"slide": index}
                if name := page.get(D + "name"):
                    meta["slide_name"] = name
                yield from walk(page, meta)
                master = masters.get(page.get(D + "master-page-name"))
                if master is not None and not any(n.get(P + "class") == "footer" for n in page.iter()):
                    for node in master.findall(D + "frame"):
                        if node.get(P + "class") == "footer" and node.get(P + "placeholder") != "true":
                            yield from walk(node, dict(meta, part="footer"))
        else:
            yield from walk(body, {})
            for root in roots:
                for master in root.findall(".//" + STYLE + "master-page"):
                    for block in master:
                        part = block.tag.rsplit("}", 1)[-1]
                        if part.startswith(("header", "footer")):
                            yield from walk(block, {"part": part, "page_style": master.get(STYLE + "name", "")})
