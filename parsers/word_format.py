"""Resolve Word run styles and revisions before flattening any paragraph."""
from .formatting import run

FALSE = {"0", "false", "off", "none"}
TOGGLES = {"b": "bold", "i": "italic", "strike": "strikethrough", "dstrike": "double_strikethrough",
           "vanish": "hidden", "smallCaps": "small_caps", "caps": "all_caps"}
REVISIONS = {"ins": "insertion", "moveTo": "insertion", "del": "deletion", "moveFrom": "deletion"}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def attr(n, name, default=""):
    return next((v for k, v in n.attrib.items() if local(k) == name), default) if n is not None else default


def val(n, default=""):
    return attr(n, "val", default)


def revision_info(node):
    return {"type": local(node.tag), **{local(k): v for k, v in node.attrib.items()
                                        if local(k) in {"id", "author", "date"}}}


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

    def paragraph(self, paragraph, revisions=(), links=None, active_comments=None):
        inherited = self.defaults.copy()
        comments = active_comments if active_comments is not None else {}
        self.apply_style(val(paragraph.find("./{*}pPr/{*}pStyle"), self.default_paragraph), inherited)

        def visit(n, marks, href, changes):
            kind = local(n.tag)
            if kind == "AlternateContent":
                # Word can store a DrawingML object and a VML copy for older readers.
                # Use one representation, preferring a choice with accessible content.
                fallback = n.find("{*}Fallback")
                for choice in n.findall("{*}Choice"):
                    if any((local(el.tag) in {"t", "delText"} and el.text) or
                           (local(el.tag) == "docPr" and (el.get("descr") or el.get("title")))
                           for el in choice.iter()):
                        yield from visit(choice, marks, href, changes)
                        return
                if fallback is not None:
                    yield from visit(fallback, marks, href, changes)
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
                href = (links or {}).get(attrs.get("id")) or ("#" + attrs["anchor"] if "anchor" in attrs else None)
            if kind in {"drawing", "pict"} and self.drawing_runs:
                for image_run in self.drawing_runs(n, marks):
                    if href:
                        image_run["href"] = href
                    if changes:
                        image_run["revisions"] = list(changes)
                    if comments:
                        image_run["comment_ids"] = list(comments)
                    yield image_run
            if kind in {"t", "delText", "br", "cr", "tab", "noBreakHyphen", "softHyphen", "docPr"}:
                chars = {"br": "\n", "cr": "\n", "tab": "\t", "noBreakHyphen": "\u2011", "softHyphen": "\u00ad"}
                text = chars.get(kind, n.text or "")
                extra = {}
                if kind == "docPr":
                    text = n.get("descr") or n.get("title") or ""
                    extra["role"] = "image_description"
                    if n.get("title"):
                        extra["title"] = n.get("title")
                if href:
                    extra["href"] = href
                if changes:
                    extra["revisions"] = list(changes)
                if comments:
                    extra["comment_ids"] = list(comments)
                if text:
                    yield run(text, marks, **extra)
                return
            for child in n:
                yield from visit(child, marks, href, changes)
        return list(visit(paragraph, inherited | {REVISIONS[r["type"]] for r in revisions}, None, revisions))
