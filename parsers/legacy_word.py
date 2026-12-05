"""Restore native Word 97 paragraph metadata alongside Tika's rendered content."""
from collections import Counter, defaultdict, deque
import json
import re
import subprocess

from .formatting import formatted
from .legacy_tools import helper_command


def read_stories(path):
    process = subprocess.run(
        helper_command("WordStories", "-Xmx256m", path),
        capture_output=True, timeout=45, check=True,
    )
    return json.loads(process.stdout)


def restore_toc_page_numbers(elements, paragraphs):
    """Put a nested PAGEREF result back after its linked heading."""
    # In binary Word, a hyperlink wraps the heading, tab and cached page
    # field. Tika can emit the inner field before its enclosing hyperlink.
    entries = defaultdict(list)
    for paragraph in paragraphs:
        match = re.search(r"\x13\s*HYPERLINK\b[^\x13-\x15]*\x14([^\x13-\x15\t\r]+)\t"
                          r"\x13\s*PAGEREF\b[^\x13-\x15]*\x14([^\x13-\x15\t\r]+)\x15\x15",
                          paragraph["text"], re.I)
        if match:
            label, page = match.groups()
            entries[page + label].append((label, page))
    if not entries:
        return
    body = [i for i, e in enumerate(elements) if e.get("part", "body") == "body" and e["type"] != "table"]
    counts = Counter(elements[i]["text"] for i in body)
    native_text = {p["text"].rstrip("\r") for p in paragraphs}
    for i in body:
        element = elements[i]
        text = element["text"]
        layouts = entries.get(text)
        if not layouts or len(layouts) != counts[text] or len(set(layouts)) != 1 or text in native_text:
            continue
        label, page = layouts[0]
        repaired = dict(element, text=label + "\t" + page)
        if "runs" in element:
            if "".join(r["text"] for r in element["runs"]) != text:
                continue
            prefix, suffix = [], []
            remaining = len(page)
            for run in element["runs"]:
                value = run["text"]
                cut = min(remaining, len(value))
                if cut:
                    prefix.append(dict(run, text=value[:cut]))
                    remaining -= cut
                if cut < len(value):
                    suffix.append(dict(run, text=value[cut:]))
            repaired["runs"] = [*suffix, {"text":"\t"}, *prefix]
        elements[i] = repaired


def restore_nested_field_text(elements, paragraphs):
    """Restore the source position of an early-emitted inner cached field."""
    literal = r"[^\x13-\x15\r\n]*"
    pattern = re.compile(rf"({literal})\x13{literal}\x14({literal})\x13{literal}\x14"
                         rf"({literal})\x15({literal})\x15({literal})")
    expected = defaultdict(list)
    plain = set()
    for paragraph in paragraphs:
        source = paragraph["text"].rstrip("\r\x07")
        match = pattern.fullmatch(source)
        if not match:
            if "\x13" not in source:
                plain.add(" ".join(source.split()))
            continue
        lead, enclosing, inner, remainder, tail = match.groups()
        old = " ".join((lead + inner + enclosing + remainder + tail).split())
        new = " ".join((lead + enclosing + inner + remainder + tail).split())
        if old != new:
            expected[old].append(new)
    if not expected:
        return
    candidates = defaultdict(list)
    for element in elements:
        if element.get("part", "body") == "body" and element["type"] == "paragraph":
            candidates[" ".join(element["text"].split())].append(element)
    for old, replacements in expected.items():
        found = candidates[old]
        if old in plain or len(set(replacements)) != 1 or len(found) != len(replacements):
            continue
        for element in found:
            if "runs" not in element:
                element["text"] = replacements[0]


def attach_stories(elements, stories):
    def visible(text):
        if "\x13" in text:
            # A Word field contains an instruction, a separator and the cached result.
            stack, chars = [], []
            for char in text:
                if char == "\x13":
                    stack.append(False)
                elif char == "\x14" and stack:
                    stack[-1] = True
                elif char == "\x15" and stack:
                    stack.pop()
                elif all(stack):
                    chars.append(char)
            if not stack:
                text = "".join(chars)
        return " ".join(re.sub(r"[\x01-\x08]", "", text).split())

    rows = defaultdict(deque)
    elements = list(elements)
    restore_toc_page_numbers(elements, stories["paragraphs"])
    restore_nested_field_text(elements, stories["paragraphs"])
    rendered = defaultdict(list)
    for index, element in enumerate(elements):
        if element.get("part", "body") == "body" and element["type"] != "table":
            rendered[visible(element["text"])].append(index)
    body_counts = defaultdict(int)
    for paragraph in stories["paragraphs"]:
        body_counts[visible(paragraph["text"])] += 1
    moved = set()
    shape_owners = defaultdict(list)
    shapes_before = defaultdict(list)
    pending_shapes = []
    seen_paragraphs = defaultdict(int)
    notes = defaultdict(deque)
    anchors = sorted((n["anchor"], kind, n["id"]) for kind in ("footnote", "endnote") for n in stories[kind])
    counts = {}
    pos = 0
    break_pending = False
    for paragraph in stories["paragraphs"]:
        source = visible(paragraph["text"])
        if source not in rendered and "\x02" in paragraph["text"]:
            spaced = visible(paragraph["text"].replace("\x02"," "))
            if spaced in rendered:
                source = spaced
        meta = {}
        owner_index = seen_paragraphs[source]
        seen_paragraphs[source] += 1
        owners = rendered.get(source, [])
        if source and owner_index < len(owners) and pending_shapes:
            owner = owners[owner_index]
            # A title or heading remains the first entry in its section.
            # Ordinary captions can follow the standalone anchored shape.
            if elements[owner]["type"] == "paragraph":
                for value in pending_shapes:
                    indices = rendered[value]
                    if len(indices) > body_counts[value]:
                        index = indices.pop(body_counts[value])
                        moved.add(index)
                        shapes_before[owner].append(elements[index])
            pending_shapes.clear()
        for box in paragraph.get("textboxes", []):
            for value in filter(None, map(visible, box.split("\r"))):
                if not source and "\x08" in paragraph["text"]:
                    pending_shapes.append(value)
                    continue
                indices = rendered[value]
                if source and owner_index < len(owners) and len(indices) > body_counts[value]:
                    index = indices.pop(body_counts[value])
                    moved.add(index)
                    shape_owners[owners[owner_index]].append(elements[index])
        if break_pending and source:
            meta["page_break_before"] = True
        if source:
            break_pending = False
        if paragraph["text"].rstrip("\r").endswith("\x0c"):
            break_pending = True
        if paragraph.get("page_break_before"):
            meta["page_break_before"] = True
        display = paragraph.get("display", paragraph["text"]).rstrip("\r")
        literal_tabs = "\t" in display and all(char == "\t" or char >= " " for char in display)
        if "display" in paragraph or "\x0b" in display or literal_tabs:
            meta["_display"] = display.replace("\x0b", "\n")
        if scripts := paragraph.get("script_runs"):
            meta["_script_runs"] = scripts
        while pos < len(anchors) and anchors[pos][0] < paragraph["end"]:
            offset, kind, identifier = anchors[pos]
            if offset >= paragraph["start"]:
                meta.setdefault(kind + "_ids", []).append(identifier)
            pos += 1
        if "list" in paragraph:
            series, level = paragraph["list"], paragraph["level"]
            meta.update(type="list_item", list_level=level)
            for deeper in range(level + 1, 9):
                counts.pop((series, deeper), None)
            ordinal = counts.get((series, level), paragraph["start_at"] - 1) + 1
            counts[series, level] = ordinal
            if paragraph["format"] != 23:  # Word's bullet numbering format
                meta["list_ordinal"] = ordinal
        if source:
            rows[source].append(meta)
    for kind in ("footnote", "endnote"):
        for note in stories[kind]:
            for text in note["text"].split("\r"):
                if value := visible(text):
                    placeholder = visible(re.sub(r"[\x02\x13-\x15]", "\ufffd", text))
                    key = placeholder if placeholder in rendered else value
                    notes[key].append({"part": kind, "note_id": note["id"], "text":value})

    section_stories = []
    inactive_stories = []
    for record in stories.get("section_stories", []):
        for line in record["text"].split("\r"):
            if value := visible(line):
                target = inactive_stories if record.get("inactive") else section_stories
                target.append(dict(record,text=value,type="paragraph"))
    grids = list(stories.get("merged_tables",[]))
    for index, element in enumerate(elements):
        if index in moved:
            continue
        if element.get("part") in {"header","footer"}:
            same = next((i for i,record in enumerate(section_stories) if record["part"]==element["part"]
                         and record["text"]==element["text"]),None)
            if same is not None:
                element = {**section_stories.pop(same), **element}
            else:
                hidden = next((i for i,record in enumerate(inactive_stories)
                               if record["part"] == element["part"] and record["text"] == element["text"]), None)
                if hidden is not None:
                    inactive_stories.pop(hidden)
                    continue
        if element["type"]=="table" and grids:
            same = next((i for i,grid in enumerate(grids) if grid["rows"]==element.get("rows")),None)
            if same is not None:
                element = dict(element,spans=grids.pop(same)["spans"])
        if element.get("part", "body") == "body" and element["type"] != "table":
            value = visible(element["text"])
            # Tika prefixes list text with its own rendered counter.
            bare = re.sub(r"^(?:\d+(?:\.\d+)*[.)]?|[A-Za-z]+[.)]|[•·])\s+", "", value)
            if value in rows and rows[value]:
                element = {**element, **rows[value].popleft()}
                if display := element.pop("_display",None):
                    if "runs" not in element:
                        element = dict(element,text=display)
                scripts = element.pop("_script_runs", [])
                if scripts and "runs" not in element:
                    runs = [dict(r, text=r["text"].rstrip("\r")) for r in scripts if r["text"].rstrip("\r")]
                    content = formatted(runs)
                    if content["text"] == element["text"]:
                        element.update(content)
            elif bare != value and rows.get(bare) and rows[bare][0].get("type") == "list_item":
                metadata = rows[bare].popleft()
                display = metadata.pop("_display", bare)
                metadata.pop("_script_runs", None)
                if "runs" not in element:
                    element = dict(element, text=display)
                element = {**element, **metadata}
            elif notes.get(value):
                element = {**element, **notes[value].popleft()}
            elif element["text"].startswith("\ufffd") and notes.get(value[1:].lstrip()):
                note_text = value[1:].lstrip()
                if "runs" not in element:
                    element = {**element,"text":note_text,**notes[note_text].popleft()}
        yield from shapes_before.get(index, [])
        yield element
        yield from shape_owners.get(index, [])
    yield from section_stories
