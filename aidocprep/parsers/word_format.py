"""Resolve Word run styles and revisions before flattening any paragraph."""
from dataclasses import dataclass
from itertools import groupby
from xml.etree.ElementTree import Element

from .formatting import run

FALSE = {"0", "false", "off", "none"}
TOGGLES = {"b": "bold", "i": "italic", "strike": "strikethrough", "dstrike": "double_strikethrough",
           "vanish": "hidden", "smallCaps": "small_caps", "caps": "all_caps"}
REVISIONS = {"ins": "insertion", "moveTo": "insertion", "del": "deletion", "moveFrom": "deletion"}
REVISION_WARNING = ("Word tracked changes are included. Deleted text remains visible. Arrows point "
                    "from deleted to inserted text. Brackets label changed fragments. "
                    "Check the original runs before relying on a value.")
VML_SHAPES = {"shape", "rect", "roundrect", "oval", "line"}
DRAWING_SHAPES = VML_SHAPES | {"drawing", "inline", "anchor", "wsp", "sp", "pic", "wgp", "grpSp", "group"}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def attr(n, name, default=""):
    return next((v for k, v in n.attrib.items() if local(k) == name), default) if n is not None else default


def val(n, default=""):
    return attr(n, "val", default)


def revision_info(node):
    return {"type": local(node.tag), **{local(k): v for k, v in node.attrib.items()
                                        if local(k) in {"id", "author", "date"}}}


def _revision_kind(piece):
    changes = piece.get("revisions")
    return REVISIONS[changes[-1]["type"]] if changes else None


def _shared_token(runs, start, end):
    # Word often records only changed digits. Adding an arrow between
    # the changed runs of 30 to 35 would misleadingly produce "30 → 5".
    before = runs[start - 1]["text"] if start else ""
    after = "".join(r["text"][:2] for r in runs[end:end + 2])
    if before and (before[-1].isalnum() or before[-1] in ".,_-/+−"):
        return True
    if after and (after[0].isalnum() or after[0] in "_-/"):
        return True
    # A decimal point followed by digits can span two differently styled runs.
    return len(after) > 1 and after[0] in ".," and after[1].isdigit()


def _revision_runs(runs, report):
    """Separate complete replacements and label edits inside a shared token."""
    if not any(_revision_kind(r) == "deletion" for r in runs):
        return runs
    if REVISION_WARNING not in report.warnings:
        report.warnings.append(REVISION_WARNING)
    result = []
    start = 0
    while start < len(runs):
        if not _revision_kind(runs[start]):
            result.append(runs[start])
            start += 1
            continue
        end = start + 1
        while end < len(runs) and _revision_kind(runs[end]):
            end += 1
        groups = [(kind, list(items)) for kind, items in groupby(runs[start:end], _revision_kind)]
        fragment = _shared_token(runs, start, end)
        if len(groups) == 1 and (groups[0][0] == "insertion" or not fragment):
            result.extend(runs[start:end])
        elif len(groups) == 2 and not fragment:
            result.extend(groups[0][1])
            result.append(run(" → " if groups[0][0] == "deletion" else " ← ", role="revision_boundary"))
            result.extend(groups[1][1])
        else:
            for kind, pieces in groups:
                marker = "[deleted " if kind == "deletion" else "[inserted "
                result.append(run(marker, role="revision_boundary"))
                result.extend(pieces)
                result.append(run("]", role="revision_boundary"))
        start = end
    return result


@dataclass
class TextBox:
    """A separate story at this point in the paragraph, with its anchor context."""
    node: Element
    shape: dict
    revisions: tuple
    comments: dict
    href: str | None
    marks: set


def drawing_content(node):
    """Prefer native text and descriptions, then images, then unknown objects."""
    result = 0
    for child in node.iter():
        kind = local(child.tag)
        if ((kind in {"t", "delText"} and child.text)
                or (kind == "docPr" and (child.get("descr") or child.get("title")))
                or (kind in VML_SHAPES and child.get("alt"))
                or (kind == "imagedata" and attr(child, "title"))):
            return 2
        if kind in {"blip", "imagedata"}:
            result = 1
    return result


def resolve_word_alternatives(root):
    # Resolve inner choices first and share the result with all consumers,
    # including references, controls and OCR. Never traverse both copies.
    for node in reversed(root.findall(".//{*}AlternateContent")):
        branches = node.findall("{*}Choice") + node.findall("{*}Fallback")
        if branches:
            node[:] = list(max(branches, key=drawing_content))


def shape_metadata(node, parent, links, href):
    """Keep raw source positioning, including VML units and group-local transforms."""
    kind = local(node.tag)
    shape = parent.copy()
    if kind in {"anchor", "inline"}:
        shape["placement"] = kind
        for key in ("anchorId", "relativeHeight", "behindDoc", "layoutInCell"):
            if attr(node, key):
                shape[key] = attr(node, key)
        for child in node:
            key = local(child.tag)
            if key in {"positionH", "positionV", "simplePos", "extent"} or key.startswith("wrap"):
                shape[key] = {**child.attrib, **{local(c.tag): c.text for c in child if c.text}}
    if node.get("style"):
        if "style" in shape:
            shape["group_style"] = shape["style"]
        shape["style"] = node.get("style")
    for prop, key in (("spPr", "transform"), ("grpSpPr", "group_transform")):
        transform = node.find(f"./{{*}}{prop}/{{*}}xfrm")
        if transform is not None:
            shape[key] = {**transform.attrib, **{local(c.tag): c.attrib for c in transform}}
    props = node.find("{*}docPr")
    if props is None:
        props = node.find("{*}cNvPr")
    if props is None:
        props = node.find("./{*}nvSpPr/{*}cNvPr")
    identity = attr(props, "id") or attr(node, "id")
    if identity:
        if "id" in shape:
            shape["group_id"] = shape["id"]
        shape["id"] = identity
    if attr(props, "name"):
        shape["name"] = attr(props, "name")
    if props is not None:
        href = links.get(attr(props.find("{*}hlinkClick"), "id"), href)
    return shape, node.get("href") or href


def apply(props, marks, style=False):
    if props is None:
        return
    for prop in props:
        key = local(prop.tag)
        value = val(prop, "on")
        if key in TOGGLES:
            mark = TOGGLES[key]
            enabled = value.lower() not in FALSE
            if style:
                if enabled:
                    marks.symmetric_difference_update((mark,))
            elif enabled:
                marks.add(mark)
            else:
                marks.discard(mark)
        elif key in {"u", "highlight"}:
            mark = "underline" if key == "u" else "highlight"
            if value.lower() in FALSE:
                marks.discard(mark)
            else:
                marks.add(mark)
        elif key == "vertAlign":
            marks.difference_update(("superscript", "subscript"))
            if value in {"superscript", "subscript"}:
                marks.add(value)


def numbering_levels(numbering):
    """Resolve level properties without changing definitions shared by other instances."""
    def properties(level, keys):
        return {local(p.tag): val(p) for p in level if local(p.tag) in keys}

    abstracts = {}
    for abstract in numbering.findall("{*}abstractNum"):
        levels = {attr(lvl, "ilvl"): properties(lvl, {"numFmt", "pStyle", "start", "lvlRestart"})
                  for lvl in abstract.findall("{*}lvl")}
        abstracts[attr(abstract, "abstractNumId")] = levels
    for instance in numbering.findall("{*}num"):
        levels = abstracts.get(val(instance.find("{*}abstractNumId")), {}).copy()
        for override in instance.findall("{*}lvlOverride"):
            index = attr(override, "ilvl")
            definition = override.find("{*}lvl")
            if definition is not None:
                # Word ignores start and lvlRestart inside a formatting override.
                levels[index] = {**levels.get(index, {}), **properties(definition, {"numFmt", "pStyle"})}
            start = override.find("{*}startOverride")
            if start is not None and index in levels:
                levels[index] = {**levels[index], "start": val(start)}
        yield attr(instance, "numId"), levels


def advance_list(counters, depth, definition):
    ordered = definition.get("numFmt") not in {"bullet", "none"}
    if ordered:
        # Validate before mutating the story. Omitted w:start defaults to zero.
        start = int(definition.get("start", 0))
        restart = int(definition.get("lvlRestart", depth))
        if not 0 <= start <= 2**31 - 1 or restart < 0:
            raise ValueError("Invalid list numbering")

    # lvlRestart is one-based. Word also restarts on higher ancestors.
    # The default is the parent, while zero disables restarts.
    for child, (_, threshold) in tuple(counters.items()):
        if depth < threshold:
            del counters[child]
    if not ordered:
        return None
    ordinal = counters[depth][0] + 1 if depth in counters else start
    counters[depth] = ordinal, min(restart, depth)
    return ordinal


class WordStyles:
    def __init__(self, root=None, numbering=None):
        self.drawing_runs = None
        self.styles = {}
        self.default_paragraph = ""
        self.defaults = set()
        self.list_levels = dict(numbering_levels(numbering)) if numbering is not None else {}
        if root is None:
            return
        apply(root.find("./{*}docDefaults/{*}rPrDefault/{*}rPr"), self.defaults)
        for style in root.findall("{*}style"):
            attributes = {local(k): v for k, v in style.attrib.items()}
            key = attributes.get("styleId", "")
            self.styles[key] = style
            if attributes.get("type") == "paragraph" and attributes.get("default") in {"1", "true"}:
                self.default_paragraph = key

    def style_chain(self, key):
        chain = []
        while key in self.styles and key not in chain:
            chain.append(key)
            key = val(self.styles[key].find("{*}basedOn"))
        return chain

    def apply_style(self, key, marks):
        chain = self.style_chain(key)
        for key in reversed(chain):
            apply(self.styles[key].find("{*}rPr"), marks, style=True)

    def list_properties(self, paragraph, counters=None):
        if counters is None:
            counters = {}
        key = val(paragraph.find("./{*}pPr/{*}pStyle"), self.default_paragraph)
        chain = self.style_chain(key)
        sources = [self.styles[k] for k in reversed(chain)] + [paragraph]
        number = level = None
        for source in sources:
            props = source.find("./{*}pPr/{*}numPr")
            if props is not None:
                number = val(props.find("{*}numId"), number)
                explicit = props.find("{*}ilvl")
                if explicit is not None:
                    level = val(explicit)
        if number == "0" or (number is None and level is None):
            return {}

        levels = self.list_levels.get(number, {})
        # Numbering definitions may bind a paragraph style to a specific level.
        # A level set on the paragraph itself takes priority over that binding.
        if paragraph.find("./{*}pPr/{*}numPr/{*}ilvl") is None:
            by_style = {definition["pStyle"]: idx for idx, definition in levels.items() if "pStyle" in definition}
            level = next((by_style[k] for k in chain if k in by_style), "0" if level is None else level)
        depth = int(level)
        if not 0 <= depth <= 8:
            raise ValueError("Invalid list level")
        props = {"type": "list_item", "list_level": depth}
        if number is not None:
            props["list_id"] = number
        if level in levels:
            ordinal = advance_list(counters.setdefault(number, {}), depth, levels[level])
            props["list_kind"] = "ul" if ordinal is None else "ol"
            if ordinal is not None:
                props["list_ordinal"] = ordinal
        return props

    def paragraph(self, paragraph, revisions, links, comments, report, part, box=None):
        """Yield run segments and text boxes at their original XML positions."""
        inherited = self.defaults.copy()
        if box:
            inherited.update(box.marks)
        links = links or {}
        references = {}
        self.apply_style(val(paragraph.find("./{*}pPr/{*}pStyle"), self.default_paragraph), inherited)

        def visit(n, marks, href, changes, shape=None, native=False):
            kind = local(n.tag)
            if kind in {"footnoteReference", "endnoteReference", "commentReference"}:
                references.setdefault(kind.removesuffix("Reference") + "_ids", []).append(attr(n, "id"))
                return
            if kind in {"commentRangeStart", "commentRangeEnd"}:
                key = next((v for k, v in n.attrib.items() if local(k) == "id"), None)
                if key is not None:
                    if kind == "commentRangeStart":
                        comments[key] = True
                    else:
                        comments.pop(key, None)
                return
            if kind in {"rPr", "pPr", "instrText", "delInstrText"}:
                return
            if kind == "r":
                marks = marks.copy()
                self.apply_style(val(n.find("./{*}rPr/{*}rStyle")), marks)
                apply(n.find("{*}rPr"), marks)
            elif kind in REVISIONS:
                marks = marks | {REVISIONS[kind]}
                changes = (*changes, revision_info(n))
            elif kind == "hyperlink":
                attrs = {local(k): v for k, v in n.attrib.items()}
                href = links.get(attrs.get("id")) or ("#" + attrs["anchor"] if "anchor" in attrs else None)
            if kind in {"drawing", "pict"}:
                shape = {"placement": "vml" if kind == "pict" else "drawing"}
                content = drawing_content(n)
                native = content == 2
                if not content:
                    report.skip(f"Word drawing in {part} may contain unextracted image text.")
            if shape is not None and kind in DRAWING_SHAPES:
                shape, href = shape_metadata(n, shape, links, href)
            if kind in {"txbxContent", "txBody"}:
                yield TextBox(n, shape or {}, changes, comments.copy(), href, marks)
                return

            extra = {}
            if href:
                extra["href"] = href
            if changes:
                extra["revisions"] = list(changes)
            if comments:
                extra["comment_ids"] = list(comments)
            if shape is not None and kind in {"blip", "imagedata"} and self.drawing_runs:
                for image_run in self.drawing_runs(n, marks, native):
                    yield {**image_run, **extra, "shape": shape}
                return
            if shape is not None and kind in VML_SHAPES:
                label = n.get("alt") or attr(n.find("{*}imagedata"), "title")
                if label:
                    yield run(label, marks, role="image_description", shape=shape, **extra)
            if kind in {"t", "delText", "br", "cr", "tab", "noBreakHyphen", "softHyphen", "docPr"}:
                chars = {"br": "\n", "cr": "\n", "tab": "\t", "noBreakHyphen": "\u2011", "softHyphen": "\u00ad"}
                text = chars.get(kind, n.text or "")
                if kind == "docPr":
                    text = n.get("descr") or n.get("title") or ""
                    extra["role"] = "image_description"
                    if shape:
                        extra["shape"] = shape
                    if n.get("title"):
                        extra["title"] = n.get("title")
                if text:
                    yield run(text, marks, **extra)
                return
            for child in n:
                yield from visit(child, marks, href, changes, shape, native)

        inherited.update(REVISIONS[r["type"]] for r in revisions)
        # A zero-width note reference can follow the final box. Keep just this
        # paragraph's segments until their ownership is settled before spooling.
        segments = []
        last_host = None
        runs = []
        for item in visit(paragraph, inherited, box.href if box else None, revisions):
            if isinstance(item, TextBox):
                if runs:
                    if any(r["text"].strip() for r in runs):
                        last_host, references = references, {}
                        segments.append((_revision_runs(runs, report), last_host))
                    else:
                        segments.append((runs, {}))
                    runs = []
                segments.append(item)
            else:
                runs.append(item)
        if segments and references and not any(r["text"].strip() for r in runs):
            if last_host is not None:
                for key, ids in references.items():
                    last_host.setdefault(key, []).extend(ids)
            else:
                # A box-only host has no text element. Its references describe
                # the anchor, separately from those inside the text box.
                anchor = segments[-1]
                anchor.shape = {**anchor.shape, "anchor_references": references}
            references = {}
        yield from segments
        if runs:
            yield _revision_runs(runs, report), references
