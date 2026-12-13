"""Native text and presentation features in small, labelled OpenDocument packages."""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from fixtures import Case, archive
from interactions import build as interact
from lxml import etree
from office_track_slides import bitmap


def ids():
    return {f"{fmt}-{n:03}" for fmt in ("ODT", "ODP") for n in (*range(1, 81), *range(177, 185))}


NS = {p: "urn:oasis:names:tc:opendocument:xmlns:" + n + ":1.0" for p, n in (
    ("office", "office"), ("text", "text"), ("draw", "drawing"), ("svg", "svg-compatible"),
    ("style", "style"), ("table", "table"), ("presentation", "presentation"),
    ("fo", "xsl-fo-compatible"), ("manifest", "manifest"))}
NS["xlink"] = "http://www.w3.org/1999/xlink"
DECL = " ".join(f'xmlns:{p}="{u}"' for p, u in NS.items()) + ' office:version="1.3"'
STYLES = """
<style:style style:name="LevelTwo" style:family="paragraph" style:default-outline-level="2"/>
<style:style style:name="Chapter" style:family="paragraph" style:parent-style-name="LevelTwo"/>
<style:style style:name="Emphasis" style:family="text"><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="Plain" style:family="text"><style:text-properties fo:font-weight="normal"/></style:style>
<text:list-style style:name="Ordinal"><text:list-level-style-number text:level="1" style:num-format="1" style:num-suffix="."/>
<text:list-level-style-number text:level="2" style:num-format="a" style:num-suffix="."/></text:list-style>
"""


def para(content):
    return "<text:p>" + content + "</text:p>"


def frame(content, name="Area", extra=""):
    return (f'<draw:frame draw:name="{name}" svg:x="1cm" svg:y="2cm" svg:width="15cm" svg:height="4cm" {extra}>'
            + content + "</draw:frame>")


def textbox(content):
    return "<draw:text-box>" + content + "</draw:text-box>"


def grid(cells, name):
    return f'<table:table table:name="{name}"><table:table-row>{cells}</table:table-row></table:table>'


def cell(text, attrs=""):
    return f'<table:table-cell office:value-type="string" {attrs}>{para(text)}</table:table-cell>'


def package(fmt, body, masters, pictures, extra_styles="", extra_masters=""):
    kind = "text" if fmt == "ODT" else "presentation"
    mime = "application/vnd.oasis.opendocument." + kind
    xml = f'<office:document-content {DECL}><office:body><office:{kind}>{body}</office:{kind}></office:body></office:document-content>'
    styles = (f'<office:document-styles {DECL}><office:styles>{STYLES}{extra_styles}</office:styles>'
              '<office:automatic-styles><style:page-layout style:name="Layout"><style:page-layout-properties '
              'fo:page-width="21cm" fo:page-height="29.7cm"/></style:page-layout></office:automatic-styles>'
              '<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="Layout">'
              + masters + '</style:master-page>' + extra_masters + '</office:master-styles></office:document-styles>')
    parts = {"content.xml": (xml.encode(), "text/xml"), "styles.xml": (styles.encode(), "text/xml"),
             **{k: (v, "image/png") for k, v in pictures.items()}}
    manifest = (f'<manifest:manifest xmlns:manifest="{NS["manifest"]}" manifest:version="1.3">'
                f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/>'
                + "".join(f'<manifest:file-entry manifest:full-path="{k}" manifest:media-type="{t}"/>'
                          for k, (_, t) in parts.items()) + "</manifest:manifest>")
    return archive([("mimetype", mime.encode(), ZIP_STORED),
                    ("META-INF/manifest.xml", manifest.encode(), ZIP_DEFLATED),
                    *((k, b, ZIP_DEFLATED) for k, (b, _) in parts.items())])


def build(key):
    fmt, number = key.split("-")
    if int(number) >= 177:
        return boundary(key, fmt, int(number))
    group = (int(number) - 1) // 8
    def writer(units, alternate=False):
        body, footers, gold, pictures = [], [], [], {}
        master = ""
        for i, (target, label) in enumerate(units, 1):
            v = escape(label)
            meta = {"slide": i} if fmt == "ODP" else {}
            page = f"Page_{i}"
            def expect(text, *, meta=meta, **props):
                gold.append({"text": text, **meta, **props})
            if not target:
                content = para(v)
                if fmt == "ODP":
                    content = frame(textbox(content))
                expect(label)
            elif fmt == "ODT":
                if group == 0:
                    content = f'<text:p text:style-name="Chapter">{v}</text:p>'
                    expect(label, type="heading", level=2)
                elif group == 1:
                    content = para("Body " + v)
                    footers.append("Footer " + v)
                    expect("Body " + label)
                elif group == 2:
                    content = para(v + '<text:s text:c="4"/>units')
                    expect(label + "    units")
                elif group == 3:
                    content = para('<text:span text:style-name="Emphasis">Left<text:span text:style-name="Plain">'
                                   + v + '</text:span>Right</text:span>')
                    expect("Left" + label + "Right", bold=["Left", "Right"])
                elif group == 4:
                    path = f"Pictures/item{i}.png"
                    pictures[path] = bitmap()
                    content = para(frame(f'<draw:image xlink:href="{path}"/><svg:desc>{v}</svg:desc>', name=f"Diagram{i}"))
                    gold.append({"description": label, "frame_name": f"Diagram{i}"})
                elif group == 5:
                    note = f'<text:note text:id="n{i}" text:note-class="footnote"><text:note-citation>{i}</text:note-citation>'
                    content = para(v + note + '<text:note-body>' + para("Note " + v) + '</text:note-body></text:note>')
                    expect(label, footnote_ids=[f"n{i}"])
                    expect("Note " + label, part="footnote", note_id=f"n{i}", citation=str(i))
                elif group == 6:
                    content = para("Left<text:tab/>" + v)
                    expect("Left\t" + label)
                elif group == 7:
                    content = grid(cell(v, 'table:number-columns-spanned="2"') + '<table:covered-table-cell/>' + cell("East " + v), f"Grid{i}")
                    expect("", rows=[[label, "", "East " + label]])
                elif group == 8:
                    content = para(f'Be<text:bookmark-start text:name="b{i}"/>{v}<text:bookmark-end text:name="b{i}"/>End')
                    expect("Be" + label + "End")
                else:
                    content = (f'<text:list xml:id="list{i}" text:style-name="Ordinal"><text:list-item>' + para("West " + v)
                               + f'</text:list-item></text:list><text:list text:continue-list="list{i}" text:style-name="Ordinal"><text:list-item>'
                               + para("East " + v) + '</text:list-item></text:list>')
                    expect("West " + label, type="list_item", list_ordinal=1)
                    expect("East " + label, type="list_item", list_ordinal=2)
            else:
                if group == 0:
                    content = frame(textbox(para("Title " + v)), extra='presentation:class="title"')
                    expect("Title " + label, slide_role="title", slide_name=page)
                elif group == 1:
                    content = (frame(textbox(para("Body " + v))) + '<presentation:notes>'
                               + f'<draw:page-thumbnail draw:page-number="{i}" svg:x="1cm" svg:y="1cm" svg:width="5cm" svg:height="4cm"/>'
                               + frame(textbox(para("Note " + v))) + '</presentation:notes>')
                    expect("Body " + label)
                    expect("Note " + label, part="speaker_notes")
                elif group == 2:
                    content = '<draw:g>' + frame(textbox(para("West " + v)), "West") + frame(textbox(para("East " + v)), "East") + '</draw:g>'
                    expect("West " + label)
                    expect("East " + label)
                elif group == 3:
                    path = f"Pictures/sign{i}.png"
                    pictures[path] = bitmap(label)
                    content = frame(f'<draw:image xlink:href="{path}"/>')
                    expect(label, image=path)
                elif group == 4:
                    content = frame(textbox(para('Left<text:span text:style-name="Emphasis">' + v + '</text:span>Right')))
                    expect("Left" + label + "Right", bold=[label])
                elif group == 5:
                    content = frame(grid(cell(v, 'table:number-columns-repeated="3"') + cell("East"), f"Grid{i}"))
                    expect("", rows=[[label, label, label, "East"]])
                elif group == 6:
                    content = frame(grid(cell(v, 'table:number-columns-spanned="2"') + '<table:covered-table-cell/>' + cell("East"), f"Grid{i}"))
                    expect("", rows=[[label, "", "East"]])
                elif group == 7:
                    content = '<draw:custom-shape>' + para("Shape " + v) + '</draw:custom-shape>' + frame(textbox(para("Body " + v)))
                    expect("Shape " + label)
                    expect("Body " + label)
                elif group == 8:
                    content = frame(textbox('<text:list text:style-name="Ordinal"><text:list-item>' + para("Top " + v)
                                    + '<text:list><text:list-item>' + para(v) + '</text:list-item></text:list></text:list-item></text:list>'))
                    expect("Top " + label, type="list_item", list_level=0)
                    expect(label, type="list_item", list_level=1)
                else:
                    master = frame(textbox(para("Reporting office")), extra='presentation:class="footer"')
                    content = frame(textbox(para("Body " + v)))
                    expect("Body " + label)
            if fmt == "ODP":
                content = f'<draw:page draw:name="{page}" draw:master-page-name="Standard">{content}</draw:page>'
                if group == 9:
                    expect("Reporting office", part="footer")
            body.append(content)
        if footers:
            master = "<style:footer>" + "".join(para(s) for s in footers) + "</style:footer>"
            gold.extend({"text": s, "part": "footer", "page_style": "Standard"} for s in footers)
        if alternate:
            from odf_second_producer import build as second
            data = second(fmt, group, units)
        else:
            data = package(fmt, "".join(body), master, pictures)
        case = Case(key, data, "odf-native", gold)
        if int(number) % 8 == 0:
            verify_feature(fmt, group, data)
            case.producer = "ODFPy" if alternate else "AIDocPrep native ODF fixture writer"
        return case
    return interact(key, writer)


def verify_feature(fmt, group, data):
    with ZipFile(BytesIO(data)) as pkg:
        root = etree.Element("package")
        for name in ("content.xml", "styles.xml"):
            root.append(etree.fromstring(pkg.read(name)))
        predicates = {
            "ODT": [
                "//text:p[@text:style-name=//style:style[@style:parent-style-name=//style:style[@style:default-outline-level='2']/@style:name]/@style:name]",
                "//style:master-page/style:footer/text:p",
                "//text:s[@text:c='4']",
                "//text:span[text:span[@text:style-name=//style:style[style:text-properties[@fo:font-weight='normal']]/@style:name]]",
                "//draw:frame[draw:image and svg:desc]",
                "//text:note[@text:id and text:note-body/text:p and text:note-citation]",
                "//text:p/text:tab",
                "//table:table-cell[@table:number-columns-spanned='2']/following-sibling::table:covered-table-cell",
                "//text:p[text:bookmark-start/@text:name=text:bookmark-end/@text:name]",
                "//text:list[@text:continue-list=//text:list/@xml:id]",
            ],
            "ODP": [
                "//draw:page[@draw:name]/draw:frame[@presentation:class='title']//text:p",
                "//presentation:notes[draw:page-thumbnail and draw:frame]",
                "//draw:g[count(draw:frame)>=2]",
                "//draw:frame/draw:image[@xlink:href]",
                "//draw:text-box//text:span[@text:style-name]",
                "//table:table-cell[@table:number-columns-repeated='3']",
                "//table:table-cell[@table:number-columns-spanned='2']/following-sibling::table:covered-table-cell",
                "//draw:page[draw:custom-shape/text:p and draw:frame]",
                "//text:list[@text:style-name]/text:list-item/text:list[not(@text:style-name)]",
                "//style:master-page[draw:frame[@presentation:class='footer'] and @style:name=//draw:page/@draw:master-page-name]",
            ]}
        if not root.xpath(predicates[fmt][group], namespaces=NS):
            raise ValueError(f"{fmt} producer did not encode native feature {group + 1}")
        for path in root.xpath("//draw:image/@xlink:href", namespaces=NS):
            if not pkg.read(path).startswith(b"\x89PNG"):
                raise ValueError(f"Missing PNG in ODF producer output: {path}")


def boundary(key, fmt, n):
    if n == 177:
        data = Path(__file__).with_name("encrypted-boundary." + fmt.lower()).read_bytes()
        return Case(key, data, "error", [422, "encrypted"], "failed")
    master, styles, extra_masters, pictures = "", "", "", {}
    warning = ""
    if n == 178:
        path = "Pictures/missing.png"
        image = frame(f'<draw:image xlink:href="{path}"/>')
        if fmt == "ODT":
            body = para("Before diagram") + para(image) + para("After diagram")
            gold = [{"text": t} for t in ("Before diagram", "After diagram")]
        else:
            body = frame(textbox(para("Before diagram"))) + image + frame(textbox(para("After diagram")))
            gold = [{"text": t, "slide": 1} for t in ("Before diagram", "After diagram")]
        warning = path
    elif fmt == "ODT":
        next_page = '<style:paragraph-properties fo:break-before="page"/>'
        if n == 179:
            extra_masters = ('<style:master-page style:name="Running" style:page-layout-name="Layout">'
                             '<style:header>' + para("Quarterly ledger") + '</style:header></style:master-page>')
            styles = ('<style:style style:name="ChapterPage" style:family="paragraph" style:master-page-name="Running">'
                      + next_page + '</style:style>')
            body = para("Opening page") + '<text:p text:style-name="ChapterPage">Second page</text:p>'
            gold = [{"text": "Opening page"}, {"text": "Second page", "page_style": "Running"},
                    {"text": "Quarterly ledger", "part": "header", "page_style": "Running"}]
        elif n == 180:
            note = ('<text:note text:id="n47" text:note-class="footnote"><text:note-citation>1</text:note-citation>'
                    '<text:note-body>' + para("Final balance confirmed") + '</text:note-body></text:note>')
            body = para("Closing entry 047" + note)
            gold = [{"text": "Closing entry 047", "footnote_ids": ["n47"]},
                    {"text": "Final balance confirmed", "part": "footnote", "note_id": "n47"}]
        elif n == 181:
            styles = ('<style:style style:name="RTL" style:family="paragraph">'
                      '<style:paragraph-properties style:writing-mode="rl-tb"/></style:style>')
            body = '<text:p text:style-name="RTL">رصيد الحساب <text:span>AC-0047</text:span></text:p>'
            gold = [{"text": "رصيد الحساب AC-0047"}]
        elif n == 182:
            body = (grid(cell("Amount") + cell("47"), "Charges") +
                    '<text:list text:style-name="Ordinal"><text:list-item>' + para("Pay by Friday") +
                    '</text:list-item></text:list>')
            gold = [{"rows": [["Amount", "47"]]}, {"text": "Pay by Friday", "type": "list_item", "list_ordinal": 1}]
        elif n == 183:
            body = para("Ledger entry 47")
            master = '<style:footer>' + para('Page <text:page-number text:select-page="current">1</text:page-number>') + '</style:footer>'
            gold = [{"text": "Ledger entry 47"}, {"text": "Page 1", "part": "footer"}]
        else:
            styles = ('<style:style style:name="LowHeading" style:family="paragraph">'
                      '<style:paragraph-properties fo:margin-top="22cm" fo:keep-with-next="auto"/></style:style>'
                      '<style:style style:name="NextPage" style:family="paragraph">' + next_page + '</style:style>')
            body = (para("Closing entries") + '<text:h text:outline-level="2" text:style-name="LowHeading">Settlement</text:h>'
                    '<text:p text:style-name="NextPage">Due on Friday</text:p>')
            gold = [{"text": "Closing entries"}, {"text": "Settlement", "type": "heading", "level": 2}, {"text": "Due on Friday"}]
    else:
        def caption(s):
            return frame(textbox(para(s)))
        def notes(s):
            return '<presentation:notes>' + caption(s) + '</presentation:notes>'
        if n == 179:
            path = "Pictures/title.png"
            pictures[path] = bitmap("Ledger")
            body = frame(f'<draw:image xlink:href="{path}"/>')
            gold = [{"text": "Ledger", "slide": 1, "image": path}]
        elif n == 180:
            body = caption("Rail charges") + frame(grid(cell("Fare") + cell("47"), "Fares")) + notes("Includes tax")
            gold = [{"text": "Rail charges", "slide": 1}, {"rows": [["Fare", "47"]], "slide": 1},
                    {"text": "Includes tax", "slide": 1, "part": "speaker_notes"}]
        elif n == 181:
            master = frame(textbox(para("Finance office")), extra='presentation:class="footer"')
            body = [caption("Opening"), caption("Closing")]
            gold = [{"text": text, "slide": i} for i, label in enumerate(("Opening", "Closing"), 1)
                    for text in (label, "Finance office")]
        elif n == 182:
            styles = ('<style:style style:name="Vertical" style:family="graphic">'
                      '<style:graphic-properties style:writing-mode="tb-rl"/></style:style>')
            body = frame(textbox(para("North axis")), extra='draw:style-name="Vertical"') + caption("Horizontal legend")
            gold = [{"text": s, "slide": 1} for s in ("North axis", "Horizontal legend")]
        elif n == 183:
            body = [caption("Opening") + notes("Opening memo"), caption("Middle"), caption("Closing") + notes("Closing memo")]
            gold = [{"text": "Opening", "slide": 1}, {"text": "Opening memo", "slide": 1, "part": "speaker_notes"},
                    {"text": "Middle", "slide": 2}, {"text": "Closing", "slide": 3},
                    {"text": "Closing memo", "slide": 3, "part": "speaker_notes"}]
        else:
            body = ('<draw:frame svg:x="15.2cm" svg:y="28.6cm" svg:width="6cm" svg:height="1.2cm">'
                    + grid(cell("Tax") + cell("47.09"), "Amounts") + '</draw:frame>')
            gold = [{"rows": [["Tax", "47.09"]], "slide": 1}]
    if fmt == "ODP":
        pages = body if isinstance(body, list) else [body]
        body = "".join(f'<draw:page draw:name="Page{i}" draw:master-page-name="Standard">{p}</draw:page>'
                       for i, p in enumerate(pages, 1))
    data = package(fmt, body, master, pictures, styles, extra_masters)
    return Case(key, data, "odf-native", gold, "partial" if warning else "complete", warning)


def check(case, elements, reference):
    from run import table_rows
    output = [e for e in elements if e["type"] != "PageBreak"]
    tests = {"block count": len(output) == len(case.gold)}
    for i, (e, expected) in enumerate(zip(output, case.gold), 1):
        meta = e.get("metadata", {})
        for prop, value in expected.items():
            actual = e.get(prop)
            if prop == "text" and "rows" in expected:
                continue
            if prop == "rows":
                matches = table_rows([e], reference) == [value]
            elif prop == "bold":
                actual = meta.get("emphasized_text_contents", []) if reference else [
                    r["text"] for r in e.get("runs", []) if "bold" in r.get("marks", [])]
                matches = actual == value
            else:
                if reference:
                    actual = {"slide": meta.get("page_number"), "level": meta.get("category_depth", -1) + 1,
                              "type": {"Title": "heading", "ListItem": "list_item"}.get(e["type"], e["type"]),
                              "part": {"Footer": "footer"}.get(e["type"], meta.get("part"))}.get(prop, actual)
                if prop in {"frame_name", "description"} and not reference:
                    actual = next((r.get(prop) for r in e.get("runs", []) if prop in r), actual)
                matches = actual == value
            tests[f"block {i} {prop}"] = matches
    return tests
