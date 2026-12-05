"""Resolve Word run styles and revisions before flattening any paragraph."""
from .formatting import run

FALSE = {"0", "false", "off", "none"}
TOGGLES = {"b": "bold", "i": "italic", "strike": "strikethrough", "dstrike": "double_strikethrough",
           "vanish": "hidden", "smallCaps": "small_caps", "caps": "all_caps"}
REVISIONS = {"ins": "insertion", "moveTo": "insertion", "del": "deletion", "moveFrom": "deletion"}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def val(n, default=""):
    return next((v for k, v in n.attrib.items() if local(k) == "val"), default) if n is not None else default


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


class WordStyles:
    def __init__(self, root=None):
        self.drawing_runs = None
        self.styles = {}
        self.default_paragraph = ""
        self.defaults = set()
        if root is None:
            return
        apply(root.find("./{*}docDefaults/{*}rPrDefault/{*}rPr"), self.defaults)
        for style in root.findall("{*}style"):
            attributes = {local(k): v for k, v in style.attrib.items()}
            key = attributes.get("styleId", "")
            self.styles[key] = style
            if attributes.get("type") == "paragraph" and attributes.get("default") in {"1", "true"}:
                self.default_paragraph = key

    def apply_style(self, key, marks):
        chain = []
        while key in self.styles and key not in chain:
            chain.append(key)
            key = val(self.styles[key].find("{*}basedOn"))
        for key in reversed(chain):
            apply(self.styles[key].find("{*}rPr"), marks, style=True)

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
