"""Keep RTF character properties through striprtf's character-set decoding."""
import re

from striprtf.striprtf import rtf_to_text

from .common import table
from .formatting import formatted, run

PROPERTIES = {
    "b": "bold", "i": "italic", "ul": "underline", "strike": "strikethrough",
    "striked": "double_strikethrough", "super": "superscript", "sub": "subscript",
    "caps": "all_caps", "scaps": "small_caps", "v": "hidden", "highlight": "highlight",
    "deleted": "deletion", "revised": "insertion",
}
CONTROL = re.compile(r"\\([A-Za-z]+)(-?\d+)? ?|\\(?:'[0-9a-fA-F]{2}|.)|[{}]", re.DOTALL)
ALTERNATE_HEADER = re.compile(r"[ \t\r\n]*(\{)\\\*[ \t\r\n]*\\ud(?![A-Za-z0-9-]) ?")
# Neither Latin-1 bytes nor an RTF UTF-16 code unit can produce these tokens.
BASE = 0xF0000
EVENTS = {name: chr(BASE+i) for i, name in enumerate(("par", "cell", "row", "trowd"))}
PART = {name: chr(0x100000+i) for i, name in enumerate(
    ("header", "headerl", "headerr", "headerf", "footer", "footerl", "footerr", "footerf", "footnote", "annotation"))}
END_PART = chr(0x100010)
PARAGRAPH_BASE = 0xF8000


def unicode_alternatives(source):
    wrappers = list(re.finditer(r"\{\\upr[ \t\r\n]*(?=\{)", source))
    if not wrappers:
        return source
    stack, ends = [], {}
    for match in CONTROL.finditer(source):
        if match[0] == "{":
            stack.append(match.start())
        elif match[0] == "}" and stack:
            ends[stack.pop()] = match.end()
    edits = []
    for wrapper in wrappers:
        ansi_end = ends.get(wrapper.end())
        wrapper_end = ends.get(wrapper.start())
        if ansi_end is None or wrapper_end is None:
            continue
        alternate = ALTERNATE_HEADER.match(source, ansi_end, wrapper_end)
        if alternate is None:
            continue
        unicode_end = ends.get(alternate.start(1))
        if unicode_end is None or source[unicode_end:wrapper_end - 1].strip():
            continue
        edits.append((wrapper.start(), alternate.end(), "{"))
        edits.append((unicode_end - 1, wrapper_end, "}"))
    chunks, cursor = [], 0
    for start, end, replacement in sorted(edits):
        if start >= cursor:
            chunks.extend((source[cursor:start], replacement))
            cursor = end
    chunks.append(source[cursor:])
    return "".join(chunks)


def annotated(source):
    states = {frozenset(): chr(BASE+len(EVENTS))}
    marks = frozenset()
    paragraph = (None, None, 0)
    table_depth = 0
    paragraph_states = {paragraph: chr(PARAGRAPH_BASE)}
    stack = []
    part_depths = set()

    def annotate(match):
        nonlocal marks, paragraph, table_depth
        word, arg = match.groups()
        raw = match[0]
        before = marks
        if raw == "{":
            stack.append((marks, paragraph, table_depth))
        elif raw == "}" and stack:
            if len(stack) in part_depths:
                raw = END_PART + raw
                part_depths.remove(len(stack))
            marks, parent_paragraph, table_depth = stack.pop()
            if parent_paragraph != paragraph:
                paragraph = parent_paragraph
                raw += paragraph_states[paragraph]
        elif word in PART and stack:
            part_depths.add(len(stack))
            return PART[word] + states[marks]
        elif word == "itap" and arg is not None:
            table_depth = max(0, int(arg))
        elif word == "trowd" and table_depth > 1:
            return ""
        elif word in {"nestcell", "nestrow"} and table_depth > 1:
            # The enclosing cell remains open when the nested table ends.
            return " "
        elif word in EVENTS:
            return EVENTS[word]
        elif word in {"page", "sect"}:
            return EVENTS["par"]
        elif word in {"pard", "outlinelevel", "ls", "ilvl"}:
            level, instance, depth = paragraph
            if word == "pard":
                paragraph = (None, None, 0)
            elif arg is not None:
                n = int(arg)
                if word == "outlinelevel":
                    paragraph = (n + 1 if 0 <= n < 9 else None, instance, depth)
                elif word == "ls":
                    paragraph = (level, n or None, depth)
                else:
                    paragraph = (level, instance, max(n, 0))
            return paragraph_states.setdefault(paragraph, chr(PARAGRAPH_BASE + len(paragraph_states)))
        elif word == "plain":
            marks = frozenset()
        elif word == "nosupersub":
            marks = marks.difference(("superscript", "subscript"))
        elif word == "ulnone":
            marks = marks.difference(("underline",))
        elif word in PROPERTIES:
            mark = PROPERTIES[word]
            if word in {"super", "sub"}:
                marks = marks.difference(("superscript", "subscript"))
            marks = marks.difference((mark,)) if arg == "0" else marks.union((mark,))
        if before != marks:
            raw += states.setdefault(marks, chr(BASE+len(EVENTS)+len(states)))
        return raw

    marked = CONTROL.sub(annotate, source.replace(r"{\*\annotation", r"{\annotation"))
    try:
        decoded = rtf_to_text(marked)
    except UnicodeDecodeError:
        # Some LibreOffice list markers declare a CJK font charset but store a
        # single Windows-1252 bullet byte. Preserve source paragraphs even when
        # the compatibility decoder encounters an unrepresentable glyph.
        decoded = rtf_to_text(marked, errors="replace")
    return (decoded, {marker: marks for marks, marker in states.items()},
            {marker: props for props, marker in paragraph_states.items()})


def blocks(decoded, states, paragraph_states):
    runs, cells, rows, rich = [], [], [], []
    marks = ()
    in_row = False
    props = (None, None, 0)
    text_props = props

    def paragraph():
        level, instance, depth = text_props
        if instance is not None:
            return {"type": "list_item", "list_id": instance, "list_level": depth, **formatted(runs)}
        if level is not None:
            return {"type": "heading", "level": level, **formatted(runs)}
        return {"type":"paragraph", **formatted(runs)}

    def add_cell():
        content = formatted(runs)
        if "runs" in content:
            rich.append({"row": len(rows), "column": len(cells), "runs": runs.copy()})
        cells.append(content["text"])
        runs.clear()

    for token in re.split(f"([{chr(BASE)}-{chr(BASE+len(EVENTS)+len(states)-1)}{chr(PARAGRAPH_BASE)}-{chr(PARAGRAPH_BASE+len(paragraph_states)-1)}])", decoded):
        if not token:
            continue
        if token in states:
            marks = states[token]
        elif token in paragraph_states:
            props = paragraph_states[token]
        elif token == EVENTS["cell"] and in_row:
            add_cell()
        elif token == EVENTS["row"] and in_row:
            if runs or not cells:
                add_cell()
            rows.append(cells.copy())
            cells.clear()
            in_row = False
        elif token == EVENTS["trowd"] or (token == EVENTS["par"] and not in_row):
            if rows and token == EVENTS["par"] and not runs:
                yield table(rows, formatted_cells=rich)
                rows, rich = [], []
            if runs and any(r["text"].strip() for r in runs):
                if rows:
                    yield table(rows, formatted_cells=rich)
                    rows, rich = [], []
                yield paragraph()
            runs = []
            in_row = token == EVENTS["trowd"]
        else:
            value = {EVENTS["par"]: "\n", EVENTS["row"]: "\n", EVENTS["cell"]: " | "}.get(token, token)
            value = value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
            if not runs:
                text_props = props
            elif props[1] is not None and text_props[1] is None:
                # Word may emit the visual list label before the paragraph's
                # list override, especially around a nested listtext group.
                text_props = props
            runs.append(run(value, marks))
    if in_row:
        if runs or not cells:
            add_cell()
        rows.append(cells)
    if rows:
        yield table(rows, formatted_cells=rich)
    if runs and any(r["text"].strip() for r in runs):
        yield paragraph()


def rtf_elements(data, report):
    source = data.removeprefix(b"\xef\xbb\xbf").lstrip(b" \t\r\n").decode("latin-1")
    if re.search(r"\\(?:pict|object)\b", source):
        report.skip("Embedded RTF pictures or objects were skipped.")
    decoded, states, paragraph_states = annotated(unicode_alternatives(source))
    names = {marker: name for name, marker in PART.items()}
    body = []
    stack = [body]
    parts = []
    for token in re.split(f"([{min(names)}-{END_PART}])", decoded):
        if token in names:
            content = []
            parts.append((names[token], content))
            stack.append(content)
        elif token == END_PART:
            if len(stack) > 1:
                stack.pop()
        else:
            stack[-1].append(token)
    for part, content in [*(p for p in parts if p[0].startswith("header")), ("body", body),
                          *(p for p in parts if not p[0].startswith("header"))]:
        for element in blocks("".join(content), states, paragraph_states):
            yield dict(element, part=part)
