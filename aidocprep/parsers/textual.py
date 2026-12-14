import csv
import io
import json
import re
from collections import Counter
from functools import cache, partial
from itertools import chain

from .common import ParseError, StreamedRows, decode, delimiter, extension, is_json_record, json_lines_text, table
from .formatting import formatted, run
from .markup_encoding import decode_markup


def html_run(node, text):
    tags = {"b": "bold", "strong": "bold", "i": "italic", "em": "italic", "strike": "strikethrough",
            "s": "strikethrough", "del": "deletion", "ins": "insertion", "u": "underline",
            "sup": "superscript", "sub": "subscript", "mark": "highlight", "code": "code"}
    marks = set()
    extra = {}
    for parent in reversed(list(node.parents)):
        if parent.name in tags:
            marks.add(tags[parent.name])
        if parent.name == "a" and parent.get("href"):
            extra["href"] = parent["href"]
        style = parent.get("style", "").lower()
        if re.search(r"font-weight\s*:\s*(?:bold(?:er)?|[6-9]00)\b", style):
            marks.add("bold")
        elif re.search(r"font-weight\s*:\s*(?:normal|[1-5]00)\b", style):
            marks.discard("bold")
        if re.search(r"font-style\s*:\s*(?:italic|oblique)\b", style):
            marks.add("italic")
        elif re.search(r"font-style\s*:\s*normal\b", style):
            marks.discard("italic")
        if re.search(r"text-decoration(?:-line)?\s*:[^;]*\bunderline\b", style):
            marks.add("underline")
        if re.search(r"text-decoration(?:-line)?\s*:[^;]*\bline-through\b", style):
            marks.add("strikethrough")
    return run(text, marks, **extra)


def html_block(runs):
    # Collapse HTML layout whitespace without shifting style boundaries.
    clean = []
    space = True
    for r in runs:
        if r.get("break"):
            clean.append(run("\n"))
            space = True
            continue
        text = re.sub(r"[ \t\r\n\f]+", " ", r["text"])
        if space:
            text = text.lstrip(" ")
        if text:
            clean.append({**r, "text": text})
            space = text.endswith(" ")
    if clean:
        clean[-1]["text"] = clean[-1]["text"].rstrip(" ")
        if not clean[-1]["text"]:
            clean.pop()
    return formatted(clean)


_BLOCK_TAGS = set("""
    address article aside blockquote caption dd details dialog div dl dt fieldset figcaption figure
    footer form h1 h2 h3 h4 h5 h6 header li main nav ol p pre section summary table td th tr ul
""".split())


def _text_block(child, container):
    """Find the enclosing block without treating inline formatting as a break."""
    for parent in child.parents:
        if parent is container:
            return container
        display = _inline_visibility(parent.get("style", "")).get("display")
        if display == "contents" or (display and display.startswith("inline")):
            continue
        if parent.name in _BLOCK_TAGS or display in {"block", "flow-root", "list-item", "grid", "flex", "table-cell"}:
            return parent


def html_content(node, preserve_space=False):
    from bs4 import NavigableString, Tag

    runs = []
    previous = None
    for child in node.descendants:
        if type(child) is NavigableString:
            # Check both entry and exit, including inline text after a block.
            # Distinct BeautifulSoup tags with identical markup compare equal.
            block = _text_block(child, node)
            if previous is not None and previous is not block and not runs[-1].get("break"):
                runs.append(run(" "))
            runs.append(html_run(child, str(child)))
            previous = block
        elif isinstance(child, Tag) and child.name in {"br", "hr"}:
            runs.append({"break": True})
    if preserve_space:
        return formatted([run("\n") if r.get("break") else r for r in runs])
    return html_block(runs)


def restore_ppt_layout(body, layout, soup):
    """Use native slide data to restore facts omitted from Tika's XHTML."""
    def normalized(text):
        return " ".join(text.split())

    order = [normalized(text) for text in layout.get("groupedOrder", [])]
    if order and len(set(order)) == len(order):
        children = body.find_all(recursive=False)
        rendered = {normalized(node.get_text()): node for node in children if node.name == "p"}
        # Tika can emit top-level boxes ahead of all grouped boxes. Reorder only
        # when the native labels identify every rendered block unambiguously.
        if len(children) == len(rendered) == len(order) and rendered.keys() == set(order):
            for text in order:
                body.append(rendered[text].extract())

    for lines in layout.get("wrapped", []):
        siblings = body.find_all(recursive=False)
        expected = [normalized(line) for line in lines]
        matches = []
        for i, first in enumerate(siblings):
            if first.name != "p" or normalized(first.get_text()) != expected[0]:
                continue
            group = siblings[i:i+len(lines)]
            if all(p.name == "p" for p in group) and [normalized(p.get_text()) for p in group] == expected:
                matches.append(group)
        if len(matches) == 1:
            first, *rest = matches[0]
            for paragraph in rest:
                first.append(soup.new_tag("br"))
                for child in list(paragraph.contents):
                    first.append(child.extract())
                paragraph.decompose()

    title = normalized(layout["title"])
    if title:
        candidates = [p for p in body.find_all("p", recursive=False)
                      if normalized(p.get_text()) == title]
        if len(candidates) == 1:
            candidates[0].name = "aidocprep-slide-title"

    tables = body.find_all("table")
    if len(tables) != len(layout["tables"]):
        return
    for node, grid in zip(tables, layout["tables"]):
        rows = node.find_all("tr")
        if grid is None or len(rows) != len(grid):
            continue
        for row, values in zip(rows, grid):
            cells = row.find_all(["td", "th"], recursive=False)
            if len(cells) >= len(values):
                continue
            # HSLF's XHTML omits blank cells. Only insert them when the
            # surviving values agree in order, preserving the original rich cells.
            expected = [normalized(value) for value in values]
            if [normalized(cell.get_text()) for cell in cells] != [v for v in expected if v]:
                continue
            position = 0
            for value in expected:
                if value:
                    position += 1
                elif position < len(cells):
                    cells[position].insert_before(soup.new_tag("td"))
                else:
                    row.append(soup.new_tag("td"))


HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


_CSS_TOKEN = re.compile(r'''/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\])*+"?|'(?:\\.|[^'\\])*+'?|\\.|[-\w]+|\S''', re.S)
_DISPLAY = set("""
    none contents block inline run-in flow flow-root list-item inline-block flex inline-flex grid inline-grid
    table inline-table table-row-group table-header-group table-footer-group table-row table-cell
    table-column-group table-column table-caption ruby ruby-base ruby-text ruby-base-container ruby-text-container
    inherit initial unset revert revert-layer
""".split())
_DISPLAY.update(f"{outer} {inner}" for outer in ("block", "inline", "run-in")
                for inner in ("flow", "flow-root", "table", "flex", "grid", "ruby", "list-item"))
_VISIBILITY = {"hidden", "visible", "inherit", "initial", "unset", "revert", "revert-layer"}


def _declarations(style):
    # A semicolon inside a string, comment or function (e.g. a data URL)
    # cannot introduce a new declaration.
    tokens = []
    depth = 0
    for match in _CSS_TOKEN.finditer(style):
        token = match[0]
        if token.startswith("/*"):
            continue
        if not depth:
            if token == ";":
                yield tokens
                tokens = []
            else:
                tokens.append(token)
        if token in "([{":
            depth += 1
        elif depth and token in ")]}":
            depth -= 1
    yield tokens


def _inline_visibility(style):
    style = style.lower()
    values = {}
    if "display" not in style and "visibility" not in style:
        return values
    important = set()
    for tokens in _declarations(style):
        if len(tokens) < 3 or tokens[1] != ":" or tokens[0] not in {"display", "visibility"}:
            continue
        name = tokens[0]
        priority = tokens[-2:] == ["!", "important"]
        if name in important and not priority:
            continue
        value = " ".join(tokens[2:-2] if priority else tokens[2:])
        if value not in (_DISPLAY if name == "display" else _VISIBILITY):
            continue
        values[name] = value
        if priority:
            important.add(name)
    return values


def _filter_hidden(soup):
    from bs4 import NavigableString

    # Store by identity because BeautifulSoup tags compare by markup. Resolve
    # visibility top down, then strip hidden text without losing visible children.
    invisible = {}
    removed = False
    for tag in soup.find_all(True):
        if tag.parent is None:
            continue
        style = _inline_visibility(tag.get("style", ""))
        if (tag.name in {"script", "style", "template", "head", "noscript", "iframe"}
                or tag.has_attr("hidden") or style.get("display") == "none"):
            tag.decompose()
            removed = True
            continue
        visibility = style.get("visibility")
        if visibility == "hidden" or (visibility not in {"visible", "initial"} and id(tag.parent) in invisible):
            invisible[id(tag)] = tag
    for tag in reversed(invisible.values()):
        for child in reversed(tag.contents):
            if isinstance(child, NavigableString):
                child.extract()
        # Visibility keeps table geometry, including spans and empty rows.
        if not tag.contents and tag.name not in {"td", "th", "tr"}:
            tag.decompose()
    return removed or bool(invisible)


def html_elements(markup, format_hint=None, *, slide_layout=None, encoding=None, report=None, empty_fallback=None):
    from bs4 import BeautifulSoup, NavigableString, Tag

    table_tag = b"<table" if isinstance(markup, bytes) else "<table"
    parser = "html5lib" if not format_hint and table_tag in markup.lower() else "html.parser"
    soup = BeautifulSoup(markup, parser, from_encoding=encoding)
    if report is not None and soup.head and soup.head.title:
        report.title = soup.head.title.get_text().strip()
    filtered = _filter_hidden(soup)
    if format_hint in {"org","rst"}:
        for backlink in soup.select('a[role="doc-backlink"]'):
            backlink.decompose()
    # Make alternatives visible to every traversal, including table cells,
    # nested links, and headings that collect descendant text in one operation.
    for picture in soup.find_all("img"):
        if format_hint == "doc" and picture.get("src", "").startswith("embedded:") and picture.get("alt") == picture["src"][9:]:
            # Tika uses its generated attachment filename as the alternative text.
            picture.decompose()
            continue
        if format_hint == "org" and picture.parent.name == "figure" and "alt" not in picture.attrs:
            picture["alt"] = picture.parent.get("alt", "")
        if picture.parent.name == "figure" and picture.get("alt"):
            picture.name = "aidocprep-image-description"
            picture.string = picture["alt"]
        else:
            picture.replace_with(picture.get("alt", ""))
    pending = []
    slide = 0

    def flush():
        content = html_block(pending)
        pending.clear()
        if content["text"]:
            yield {"type": "paragraph", **content}

    def walk(node):
        nonlocal slide
        if isinstance(node, NavigableString):
            if type(node) is NavigableString:
                pending.append(html_run(node, str(node)))
            return
        if not isinstance(node, Tag):
            return
        tag = node.name
        if format_hint == "doc" and tag == "div" and "package-entry" in node.get("class", []):
            yield from flush()
            for child in node.children:
                for item in walk(child):
                    yield dict(item, part="embedded_reference")
            for item in flush():
                yield dict(item, part="embedded_reference")
            return
        if format_hint == "ppt" and tag == "aidocprep-slide-title":
            yield from flush()
            yield {"type": "paragraph", "slide_role": "title", **html_content(node)}
            return
        if format_hint == "ppt" and tag == "div":
            classes = node.get("class", [])
            if "slide-comments" in classes:
                comments = (slide_layout or {}).get(slide, {}).get("comments", [])
                paragraphs = node.find_all(recursive=False)
                if comments and len(paragraphs) == len(comments):
                    rendered = [" ".join(p.stripped_strings) for p in paragraphs]
                    native = [f'{c["author"]} ({c["initials"]}) - {c["text"]}' for c in comments]
                    if [t.split() for t in native] == [t.split() for t in rendered]:
                        yield from flush()
                        for comment in comments:
                            yield {"type": "comment", "part": "comment", "author": comment["author"],
                                   "text": comment["text"].replace("\r\n", "\n").replace("\r", "\n")}
                        return
            if "slide-content" in classes and slide_layout and slide in slide_layout:
                restore_ppt_layout(node, slide_layout[slide], soup)
            if "notes-content" in classes or "slide-master-content" in classes:
                yield from flush()
                is_note = "notes-content" in classes
                native = (slide_layout or {}).get(slide, {}).get("noteLines")
                if is_note and native:
                    paragraphs = [p for p in node.find_all(recursive=False) if p.get_text(strip=True)]
                    if (all(p.name == "p" for p in paragraphs)
                            and [" ".join(p.get_text().split()) for p in paragraphs]
                            == [" ".join(line["text"].split()) for line in native]):
                        for paragraph, line in zip(paragraphs, native):
                            if line["numberField"]:
                                paragraph.decompose()
                def contents():
                    for child in node.children:
                        yield from walk(child)
                    yield from flush()
                for el in contents():
                    if is_note and el["type"] == "paragraph":
                        el = dict(el, type="speaker_notes")
                    yield dict(el, part="speaker_notes" if is_note else "slide_master")
                return
        if format_hint in {"org", "rst"}:
            if tag == "p" and node.find("a", attrs={"role":"doc-noteref"}):
                yield from flush()
                refs = [a.get("href") for a in node.select('a[role="doc-noteref"]')]
                yield {"type":"paragraph", **html_content(node), "note_ref":True, "note_targets":refs}
                return
            admonitions = {"note", "warning", "important", "tip", "attention", "caution", "danger", "error", "hint"}
            kinds = admonitions.intersection(node.get("class", [])) if tag == "div" else set()
            if kinds:
                yield from flush()
                for child in node.children:
                    for el in walk(child):
                        yield dict(el, admonition=min(kinds))
                yield from flush()
                return
        if tag in {"figcaption", "aidocprep-image-description"}:
            yield from flush()
            legend = []
            if tag == "figcaption" and format_hint == "rst":
                first_legend = node.find("p", recursive=False)
                if first_legend and any(str(item).strip() for item in first_legend.previous_siblings):
                    legend = [item.extract() for item in [first_legend, *first_legend.next_siblings]]
            content = html_content(node)
            if content["text"]:
                yield {"type": "caption" if tag == "figcaption" else "paragraph", **content,
                       **({"image_alt": True} if tag == "aidocprep-image-description" else {})}
            for item in legend:
                yield from walk(item)
            if legend:
                yield from flush()
            return
        if tag == "blockquote":
            yield from flush()
            for child in node.children:
                for el in walk(child):
                    yield dict(el, quote_depth=el.get("quote_depth", 0) + 1)
            for el in flush():
                yield dict(el, quote_depth=1)
            return
        if format_hint == "doc" and tag == "div":
            story = next((p for p in ("header", "footer") if p in node.get("class", [])), None)
            if story:
                yield from flush()
                for child in node.children:
                    for el in walk(child):
                        yield dict(el, part=story)
                for el in flush():
                    yield dict(el, part=story)
                return
        if format_hint == "ppt" and tag == "div" and "slide" in node.get("class", []):
            yield from flush()
            slide += 1
            for child in node.children:
                for el in walk(child):
                    yield dict(el, slide=slide)
            return
        if format_hint in {"xls", "xlsb"} and tag == "div":
            title = node.find("h1", recursive=False)
            if title is not None:
                yield from flush()
                for child in node.children:
                    for el in walk(child):
                        yield dict(el, sheet=title.get_text(strip=True))
                return
        if tag == "dl":
            yield from flush()
            label = None
            defined = False
            for item in node.find_all(["dt", "dd"]):
                if item.find_parent("dl") is not node:
                    continue
                content = html_content(item)
                if item.name == "dt":
                    if label is not None and not defined:
                        yield {"type": "definition_term", **label}
                    label = content
                    defined = False
                else:
                    value = content.get("runs", [run(content["text"])])
                    if label is not None:
                        value = label.get("runs", [run(label["text"])]) + [run(": ")] + value
                    yield {"type": "field", "label": label["text"] if label else "", **formatted(value)}
                    defined = True
            if label is not None and not defined:
                yield {"type": "definition_term", **label}
            return
        if tag == "table":
            yield from flush()
            caption = node.find("caption", recursive=False)
            if caption is not None:
                yield {"type": "caption", **html_content(caption)}
            rows = []
            rich, structure, nested = [], [], []
            for row in node.find_all("tr"):
                if row.find_parent("table") is not node:
                    continue
                values = []
                for cell in row.find_all(["td", "th"], recursive=False):
                    for heading in cell.find_all(HEADINGS):
                        if heading.find_parent("table") is node:
                            for element in walk(heading):
                                yield dict(element, table_row=len(rows), table_column=len(values))
                    info = {"header": True} if cell.name == "th" else {}
                    for key in ("rowspan", "colspan"):
                        value = cell.get(key, "")
                        if value.isascii() and value.isdecimal() and len(value) <= 4:
                            info[key] = int(value)
                    if info:
                        structure.append({"row": len(rows), "column": len(values), **info})
                    for sub in cell.find_all("table"):
                        if sub.find_parent("table") is node:
                            for item in walk(sub):
                                if item["type"] == "table":
                                    nested.append({"row": len(rows), "column": len(values),
                                                   **{k: val for k, val in item.items() if k not in {"text", "type"}}})
                    content = html_content(cell, preserve_space=format_hint in {"xls", "xlsb"})
                    if "runs" in content:
                        rich.append({"row": len(rows), "column": len(values), "runs": content["runs"]})
                    values.append(content["text"])
                rows.append(values)
            if rows:
                yield table(rows, **({"formatted_cells": rich} if rich else {}),
                            **({"cell_structure": structure} if structure else {}),
                            **({"nested_tables": nested} if nested else {}))
            return
        if tag == "li":
            yield from flush()
            depth = len(node.find_parents("li"))
            parent_list = node.find_parent(["ul", "ol"])
            meta = {"list_level": depth, "list_kind": parent_list.name if parent_list else "ul"}
            checkbox = next((control for control in node.find_all("input", type="checkbox")
                             if control.find_parent("li") is node), None)
            if checkbox is not None:
                meta["checked"] = checkbox.has_attr("checked")
            if node.find_parent("section", attrs={"role": "doc-endnotes"}):
                meta.update(note_body=True, note_id=node.get("id", ""))
            kind = "list_item"
            runs = []
            for child in node.descendants:
                if child.find_parent("li") is not node:
                    continue
                if child.find_parent(HEADINGS) is not None:
                    continue
                if isinstance(child, Tag) and child.name in (HEADINGS | {"ol", "ul"}):
                    content = html_block(runs)
                    if content["text"]:
                        yield {"type": kind, **meta, **content}
                        kind = "list_continuation"
                    runs = []
                    yield from walk(child)
                elif type(child) is NavigableString:
                    runs.append(html_run(child, str(child)))
                elif isinstance(child, Tag) and child.name == "br":
                    runs.append({"break": True})
                elif isinstance(child, Tag) and child.name == "p":
                    runs.append(run(" "))
            content = html_block(runs)
            if content["text"]:
                yield {"type": kind, **meta, **content}
            return
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6", "pre"}:
            yield from flush()
            if tag.startswith("h"):
                properties = {k[5:]: v for k, v in node.attrs.items() if k.startswith("data-")} if format_hint == "org" else {}
                yield {"type": "heading", "level": int(tag[1]), **html_content(node),
                       **({"properties":properties} if properties else {}),
                       **({"anchor":node["id"]} if node.get("id") else {})}
            else:
                runs = [html_run(c, str(c)) if type(c) is NavigableString else run("\n")
                        for c in node.descendants if type(c) is NavigableString or isinstance(c, Tag) and c.name == "br"]
                code = node.find("code", recursive=False)
                language = next((c[9:] for c in code.get("class", []) if c.startswith("language-") and c[9:]), "") if code else ""
                yield {"type": "code", **formatted(runs), **({"language": language} if language else {})}
            return
        if tag == "br":
            pending.append({"break": True})
            return
        block = tag in {"p", "div", "section", "article", "blockquote", "body"}
        if block:
            yield from flush()
        for child in node.children:
            yield from walk(child)
        if block:
            yield from flush()
    elements = chain(walk(soup), flush())
    if empty_fallback is not None:
        # A notebook cell needs a placeholder, but restoring its raw Markdown
        # after dropping hidden HTML would expose the text we just removed.
        yield next(elements, {"type": "paragraph", "text": "" if filtered else empty_fallback})
    yield from elements


def padded_quoted_fields(text, separator):
    """Remove padding outside quoted fields in a whitespace-tolerant CSV dialect."""
    sep = re.escape(separator)
    # Consume literal runs and doubled quotes without saving one backtracking
    # position per character of a wide or unterminated field.
    field = re.compile(rf'(?P<lead>\A|{sep}|\r\n|\r|\n)[ \t]*'
                       rf'(?P<quoted>"[^"]*+(?:""[^"]*+)*+")[ \t]*(?={sep}|\r|\n|\Z)')
    # A final damaged row can follow millions of already valid fields. Copy
    # only when padding actually changes, without a list of all replacements.
    output = io.StringIO()
    start = 0
    for match in field.finditer(text):
        if match.end("lead") == match.start("quoted") and match.end("quoted") == match.end():
            continue
        output.write(text[start:match.end("lead")])
        output.write(match["quoted"])
        start = match.end()
    if not start:
        return text
    output.write(text[start:])
    return output.getvalue()


class _RecordError(Exception):
    def __init__(self, line, error):
        self.line = line
        self.error = error


def _wide_rows(text, separator):
    """Read strict, double-quoted fields without changing the host's CSV limit."""
    boundary = re.compile(rf"[{re.escape(separator)}\r\n]")
    quotes = re.compile(r'"+')

    def error(offset, message):
        line = text.count("\n", 0, offset) + text.count("\r", 0, offset) - text.count("\r\n", 0, offset)
        if offset < len(text) or not text.endswith(("\r", "\n")):
            line += 1
        return _RecordError(line, csv.Error(message))

    start = 0
    while start < len(text):
        row = []
        while True:
            if text.startswith('"', start):
                # Pairs are literal quotes. An odd run also closes the field.
                for match in quotes.finditer(text, start + 1):
                    if (match.end() - match.start()) % 2:
                        end = match.end()
                        break
                else:
                    raise error(len(text), "unexpected end of data")
                if end < len(text) and not boundary.match(text, end):
                    raise error(end, f"'{separator}' expected after '\"'")
                row.append(text[start + 1:end - 1].replace('""', '"'))
            else:
                match = boundary.search(text, start)
                end = match.start() if match else len(text)
                # A blank record is [], while a trailing delimiter adds "".
                if row or end > start or text.startswith(separator, end):
                    row.append(text[start:end])
            if not text.startswith(separator, end):
                break
            start = end + 1
        yield row
        start = end + (2 if text.startswith("\r\n", end) else 1)


def _physical_lines(text):
    """Feed complete physical lines without a full-input StringIO copy."""
    start = 0
    breaks = re.compile(r"\r\n?|\n")
    while start < len(text):
        match = breaks.search(text, start + 16384)
        end = match.end() if match else len(text)
        # Keep a single oversized line out of StringIO's wide-character buffer.
        if end - start > 65536:
            previous = start
            for boundary in breaks.finditer(text, start, end):
                yield text[previous:boundary.end()]
                previous = boundary.end()
            if previous < end:
                yield text[previous:end]
        else:
            yield from io.StringIO(text[start:end], newline="")
        start = end


def _csv_rows(text, separator):
    reader = csv.reader(_physical_lines(text), delimiter=separator, strict=True)
    try:
        yield from reader
    except csv.Error as exc:
        raise _RecordError(reader.line_num, exc) from exc


def delimited_rows(text, separator, *, stream=False):
    for reader in (_csv_rows, _wide_rows):
        read = partial(reader, text, separator)
        rows = []
        count, width, ragged, content = 0, None, False, False
        error = None
        try:
            if stream:
                # The v1 table projects rows with newlines and cells with " | ".
                # Only blank single-cell rows can produce an empty projection.
                for row in read():
                    count += 1
                    if width is None:
                        width = len(row)
                    ragged |= len(row) != width
                    if not content:
                        content = len(row) > 1 or bool(row and row[0].strip())
            else:
                rows.extend(read())
        except _RecordError as exc:
            if reader is _csv_rows and str(exc.error).startswith("field larger than field limit"):
                continue
            error = (exc.line, exc.error)
        if stream:
            rows = StreamedRows(read, count, ragged, content)
        return rows, error


@cache
def markdown_renderer():
    from markdown_it import MarkdownIt
    return MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])


def markdown_document(text):
    opening = re.match(r"\A---[ \t]*(?:\r\n|\n|\r)", text)
    if opening:
        end = re.search(r"(?:\r\n|\n|\r)(?:---|\.\.\.)[ \t]*(?:\r\n|\n|\r|\Z)", text[opening.end():])
        if end:
            metadata = text[opening.end():opening.end()+end.start()]
            # A leading thematic break and subsequent prose still use the
            # Markdown grammar. Recognize a front matter mapping by its first key.
            first = next((line.lstrip() for line in metadata.splitlines()
                          if line.strip() and not line.lstrip().startswith("#")), "")
            if re.match(r"[A-Za-z_][\w.-]*:(?:[ \t]|$)", first):
                yield {"type": "paragraph", "part": "front_matter", "text": metadata}
                text = text[opening.end()+end.end():]
    yield from html_elements(markdown_renderer().render(text))


_DECIMAL_COMMA = re.compile(r"[-+]?(?:\d+|\d{1,3}(?:[. \u00a0\u202f]\d{3})+),\d{2,3}")


def _has_decimal_column(records):
    """Recognize an amount column even when some records omit a trailing field."""
    width, matching = Counter(map(len, records)).most_common(1)[0]
    majority = max(2, len(records) // 2 + 1)
    if width < 2 or matching < majority:
        return False
    # Prefer agreement with the header. A short first record can instead be
    # the first transaction of a headerless file.
    first = records[0]
    if len(first) != width and not (1 < len(first) < width and any(
            _DECIMAL_COMMA.fullmatch(cell.strip()) for cell in first)):
        return False
    counts = [0] * width
    for row in records:
        for i, cell in enumerate(row[:width]):
            if "," in cell and _DECIMAL_COMMA.fullmatch(cell.strip()):
                counts[i] += 1
    return max(counts) >= majority


_PROBE_FIELD = re.compile(r'(?<![^,;\t|\r\n])"|[^|"\r\n]{128}')
_QUOTED_FIELD = re.compile(r'"[^"]*+(?:""[^"]*+)*+"(?=[,;\t|\r\n]|\Z)')
_SEPARATOR = re.compile(r'[,;\t|"\r\n]')
_PIPE_BOUNDARY = re.compile(r'[|"\r\n]')


def _delimiter_sample(text, psv):
    """Keep the sample bounded even when a PSV starts with a very wide field."""
    end = 8192
    if len(text) <= end:
        return text
    start, parts = 0, []
    if psv:
        # Shorten wide fields only in the probe. Keep both outer quotes
        # together even when a value contains line breaks and escaped quotes.
        while match := _PROBE_FIELD.search(text, start, end):
            keep = match.end()
            if text[match.start()] == '"':
                quoted = _QUOTED_FIELD.match(text, match.start())
                if quoted and (quoted.end() > end or quoted.end() - keep > 128):
                    stop = quoted.end() - 1
                else:
                    stop = keep = quoted.end() if quoted else keep
            else:
                # A note full of commas can itself exceed the sample budget.
                boundary = _PIPE_BOUNDARY if _SEPARATOR.search(match[0]) else _SEPARATOR
                syntax = boundary.search(text, keep)
                stop = syntax.start() if syntax else len(text)
            parts.append(text[start:keep])
            end += stop - keep
            start = stop
    parts.append(text[start:end])
    sample = "".join(parts)
    if end < len(text):
        sample = sample[:max(sample.rfind("\n"), sample.rfind("\r")) + 1]
    return sample


def _csv_delimiter(text, report, *, psv=False):
    """Check competing delimiters against complete records in the sniffed sample."""
    sep = delimiter(text, ",")
    sample = _delimiter_sample(text, psv)
    candidates = [c for c in ("|,;\t" if psv else ",;\t|") if c in sample]
    if len(candidates) < 2:
        # Sniffer may only have seen punctuation inside a wide quoted field.
        return candidates[0] if psv and candidates else sep

    raw_quotes = sample.count('"')
    plausible = {}
    quoted_pipes = False
    for candidate in candidates:
        rows, error = delimited_rows(sample, candidate)
        if error and candidate == sep:
            # Commas inside quoted pipe fields can make a valid multiline
            # record look like damaged CSV. Require positive quote evidence.
            if quoted_pipes:
                return "|"
            # A different separator can hide an unterminated quoted field.
            # Leave damaged records to the normal recovery path.
            return sep
        records = [row for row in rows if row]
        if not records:
            continue
        # Prefer separators that recognize CSV quoting. A semicolon inside
        # a quoted comma-separated field is not evidence for semicolon CSV.
        quotes = sum(cell.count('"') for row in records for cell in row) if raw_quotes else 0
        if psv and candidate == "|" and not error and quotes < raw_quotes:
            quoted_pipes = all(len(row) >= 2 for row in records)
        if error or len(records[0]) < 2 or any(len(row) != len(records[0]) for row in records):
            # The alternative can look rectangular only because it splits
            # quoted cells. Preserve the original records and ragged warning.
            if candidate == sep and quotes < raw_quotes:
                return sep
            # A missing trailing cell or a broken final quote should not
            # make a pipe header and consistent full rows disappear from
            # consideration when commas also occur in people's names.
            width = len(records[0])
            pipe_export = (psv and candidate == "|" and width >= 2
                           and all(len(row) <= width for row in records)
                           and (all(len(row) >= 2 for row in records)
                                or sum(len(row) == width for row in records) >= max(2, len(records) // 2 + 1)))
            # Decimal commas can also outvote the true separator in Sniffer.
            if not pipe_export and (sep != "," or candidate == "," or not _has_decimal_column(records)):
                continue
        plausible[candidate] = quotes, records
    if not plausible:
        return sep
    fewest = min(quotes for quotes, _ in plausible.values())
    choices = {c: rows for c, (quotes, rows) in plausible.items() if quotes == fewest}
    if len(choices) == 1:
        return next(iter(choices))
    # .psv is a CSV alias. Use the suffix only to break ties between
    # plausible separators, after the record and quote checks above.
    if psv and "|" in choices:
        sep = "|"
    elif sep not in choices:
        sep = next(iter(choices))
    if sep == ",":
        # Sniffer prefers commas even if each one splits a monetary value.
        decimal = [c for c, rows in choices.items() if c != "," and all(
            _DECIMAL_COMMA.fullmatch(cell.strip()) for row in rows for cell in row if "," in cell)]
        if len(decimal) == 1:
            sep = decimal[0]
    report.warnings.append(
        f"Ambiguous CSV delimiter. Used {sep!r}. Check the columns or set the first line to "
        f"{('sep=' + sep)!r} with the intended delimiter.")
    return sep


def parse_delimited(fmt, data, report, *, name=""):
    """Choose one recovery result before publishing any of its records."""
    text, encoding = decode(data, allow_vertical_tab=True, encoding=report.encoding, report=report)
    directive = re.match(r"sep=([,;\t|])(?:\r\n|\r|\n)", text, re.IGNORECASE) if fmt == "csv" else None
    sep = report.delimiter
    if directive:
        if sep and sep != directive[1]:
            report.warnings.append("Used the selected delimiter instead of the CSV sep= directive.")
        sep = sep or directive[1]
        text = text[directive.end():]
    elif not sep:
        sep = "\t" if fmt == "tsv" else _csv_delimiter(text, report, psv=extension(name) == "psv")
    stream = report.stream_delimited and len(data) >= 64 * 1024
    rows, error = delimited_rows(text, sep, stream=stream)
    if error:
        corrected = padded_quoted_fields(text, sep)
        if corrected != text:
            recovered, recovery_error = delimited_rows(corrected, sep, stream=stream)
            if recovery_error is None or len(recovered) >= len(rows):
                rows, error = recovered, recovery_error
    if error:
        line, exc = error
        line += bool(directive)
        if not rows:
            raise ParseError("damaged", f"Delimited text is malformed at line {line}: {exc}") from exc
        report.skip(f"Stopped at malformed record ending on line {line}: {exc}.")
    ragged = rows.ragged if isinstance(rows, StreamedRows) else len({len(r) for r in rows}) > 1
    if ragged:
        report.warnings.append("Rows have different cell counts. Original row lengths were retained.")
    return rows, sep, encoding


def parse_text(fmt, data, report, *, name=""):
    if fmt == "txt":
        from .plain_text import parse_plain
        yield from parse_plain(data, report)
        return
    if fmt == "rtf":
        from .rtf import rtf_elements
        yield from rtf_elements(data, report)
        return
    if fmt in {"csv", "tsv"}:
        rows, sep, encoding = parse_delimited(fmt, data, report, name=name)
        if isinstance(rows, StreamedRows):
            if rows.has_content:
                yield dict(type="table", rows=rows, delimiter=sep, encoding=encoding)
        elif rows:
            yield table(rows, delimiter=sep, encoding=encoding)
        return
    if fmt == "jsonl":
        text = decode(data, encoding=report.encoding)[0] if report.encoding else json_lines_text(data)
        for number, line in enumerate(io.StringIO(text, newline=None), 1):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            if not is_json_record(line):
                report.skip(f"Skipped invalid JSON on source line {number}.")
                continue
            yield {"type": "record", "line": number, "text": line}
        return
    if fmt in {"html", "xml"}:
        text = decode_markup(data, fmt, report, encoding=report.encoding if fmt == "html" else None)
    else:
        text = decode(data, encoding=report.encoding, report=report)[0]
    if fmt == "md":
        yield from markdown_document(text)
    elif fmt == "html":
        yield from html_elements(text, report=report)
    elif fmt == "json":
        from .json_records import records
        yield from records(text)
    elif fmt == "xml":
        from defusedxml import ElementTree as ET
        from defusedxml.common import EntitiesForbidden

        # Expat's byte reader cannot decode multibyte legacy codecs or UTF-32.
        try:
            root = ET.fromstring(text)
        except EntitiesForbidden:
            # Resolve local replacements under libxml2's depth and amplification limits.
            # A resolver also blocks filesystem access through parameter entities.
            from lxml import etree

            class RejectExternalXML(etree.Resolver):
                def resolve(self, url, public_id, context):
                    raise ParseError("unsupported", "External XML resources are disabled.", "xml")

            parser = etree.XMLParser(encoding="UTF-8", resolve_entities="internal", load_dtd=False, no_network=True,
                                     remove_comments=True, remove_pis=True)
            parser.resolvers.add(RejectExternalXML())
            try:
                root = etree.fromstring(text.encode("utf-8"), parser)
            except etree.XMLSyntaxError as exc:
                raise ParseError("unsupported", "Unable to read XML with restricted entity declarations.", "xml") from exc
        yield from xml_fields(root)


def xml_fields(root):
    def enter(node, path, inherited_space):
        preserve = node.get("{http://www.w3.org/XML/1998/namespace}space", inherited_space)
        meta = {"type": "field", "tag": node.tag, "xml_path": path, "attributes": dict(node.attrib)}
        if node.text and (node.text.strip() or preserve == "preserve"):
            yield {**meta, "text": node.text, "xml_content": "text"}
        elif node.attrib:
            yield {**meta, "text": json.dumps(meta["attributes"], ensure_ascii=False), "xml_content": "attributes"}
        elif not len(node):
            yield {**meta, "text": "", "xml_content": "empty"}
        counts = {}
        for child in node:
            counts[child.tag] = counts.get(child.tag, 0) + 1
            yield enter(child, f"{path}/{child.tag}[{counts[child.tag]}]", preserve)
            if child.tail and (child.tail.strip() or preserve == "preserve"):
                yield {"type": "paragraph", "xml_path": path, "xml_content": "tail", "text": child.tail}

    stack = [enter(root, f"/{root.tag}[1]", "default")]
    while stack:
        item = next(stack[-1], None)
        if item is None:
            stack.pop()
        elif isinstance(item, dict):
            yield item
        else:
            stack.append(item)
