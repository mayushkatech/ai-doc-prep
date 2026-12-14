"""Presentation features authored as actual shapes, links, placeholders and notes."""
import base64
import json
import struct
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import olefile
from fixtures import Case
from interactions import build as interact
from office_track_export import desktop_export
from office_track_slides import bitmap
from office_track_slides import check as slide_check
from pilot import stable_package
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Inches


def ids():
    modern = {f"PPTX-{n:03}" for n in range(1, 81)}
    binary = {f"PPT-{n:03}" for n in range(1, 161) if (n-1)//8 in {2, 3, 5, 8, 17, 18}}
    return modern | binary | {f"{fmt}-{n}" for fmt in ("PPTX", "PPT") for n in (179,180,182,183,184)} | {
        "PPTX-177", "PPTX-178", "PPTX-181"}


def item(kind, text, **props):
    return dict(kind=kind, text=text, **props)


def graph_object(label):
    root = Path(__file__).resolve().parents[2]
    name = "testMSChart-govdocs-428996.pptx"
    seed = root / ".runtime/corpus/files" / name
    if not seed.is_file():
        raise FileNotFoundError(f"Run python tests/fetch_corpus.py {name} to install the graph sample")
    data = seed.read_bytes()
    sources = json.loads((root / "tests/corpus_sources.json").read_bytes())
    if sha256(data).hexdigest() != sources[name]["sha256"]:
        raise ValueError(f"Corpus digest mismatch for {name}")
    with ZipFile(BytesIO(data)) as deck:
        storage = BytesIO(deck.read("ppt/embeddings/oleObject1.bin"))
    title = "Grant " + label
    amount = int(label[-2:])
    matrix = [[""] * 5 for _ in range(4)]
    with olefile.OleFileIO(storage, write_mode=True) as obj:
        workbook = bytearray(obj.openstream("Workbook").read())
        pos, changes = 0, 0
        while pos + 4 <= len(workbook):
            kind, size = struct.unpack_from("<HH", workbook, pos)
            start = pos + 4
            pos = start + size
            if kind not in {3, 4}:
                continue
            row, col = struct.unpack_from("<HH", workbook, start)
            if kind == 4:
                encoding = "utf-16-le" if workbook[start+8] & 1 else "latin-1"
                if (row, col) == (1, 0):
                    if len(title.encode(encoding)) != pos - start - 9:
                        raise ValueError("Graph replacement label must preserve the record length")
                    workbook[start+9:pos] = title.encode(encoding)
                    changes += 1
                matrix[row][col] = workbook[start+9:pos].decode(encoding)
            else:
                if (row, col) == (1, 1):
                    struct.pack_into("<d", workbook, start+7, amount)
                    changes += 1
                matrix[row][col] = str(int(struct.unpack_from("<d", workbook, start+7)[0]))
        if changes != 2:
            raise ValueError("The MS Graph datasheet must contain both source cells")
        obj.write_stream("Workbook", bytes(workbook))
    return storage.getvalue(), matrix


def make_deck(key, units, alternate=False):
    fmt, num = key.split("-")
    n = int(num)
    g = (n - 1) // 8
    deck = Presentation()
    expected = []

    def add_unit(target, v):
        body = []
        slide = deck.slides.add_slide(deck.slide_layouts[1 if target and g in (2,3) else 6])
        shapes = slide.shapes
        def box(value, y=1, x=1, group=None):
            parent = shapes if group is None else group.shapes
            shape = parent.add_textbox(Inches(x), Inches(y), Inches(4), Inches(.7))
            shape.text = value
            return shape
        def line(value, y=1):
            box(value, y)
            body.append(item("p", value))
        def table(rows, y=2, x=1, width=6):
            tab = shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(width), Inches(1)).table
            for r, row in enumerate(rows):
                for c, value in enumerate(row):
                    tab.cell(r,c).text = value
            body.append(item("table", "", rows=rows))
            return tab
        def note(value):
            slide.notes_slide.notes_text_frame.text = value
            body.append(item("notes", value))
        def image(value):
            shapes.add_picture(BytesIO(bitmap(value)), Inches(1), Inches(2), Inches(4), Inches(1))
            body.append(item("image", value))
        if not target:
            line(v)
        elif n == 177:
            line("Before picture " + v)
            shapes.add_picture(BytesIO(bitmap()), Inches(1), Inches(2))
            line("After picture " + v, 3)
        elif n == 178:
            line("Object cover " + v)
            shapes.add_ole_object(BytesIO(b"Private object " + v.encode()), "AIDocPrep.Sample",
                                  Inches(1), Inches(2), icon_file=BytesIO(bitmap()))
        elif n == 181:
            label = "Quarterly accounts"
            stamp = box(label, 6)
            deck.slide_master.shapes._spTree.insert_element_before(stamp._element, "p:extLst")
            line("Opening " + v)
            body.append(item("master", label))
            expected.append(body)
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            shapes, body = slide.shapes, []
            line("Closing " + v)
            body.append(item("master", label))
        elif n == 179:
            image(v)
        elif n == 180:
            line("Travel " + v)
            table([["Rail", v], ["Tax", "17"]])
            note("Check " + v)
        elif n == 182:
            box("Vertical " + v).text_frame._txBody.bodyPr.set("vert", "vert270")
            body.append(item("p", "Vertical " + v))
            line("Horizontal " + v, 3)
        elif n == 183:
            line("First " + v)
            note("Opening " + v)
            expected.append(body)
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            shapes, body = slide.shapes, []
            line("Middle " + v)
            expected.append(body)
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            shapes, body = slide.shapes, []
            line("Last " + v)
            note("Closing " + v)
        elif n == 184:
            deck.slide_width, deck.slide_height = Inches(8), Inches(6)
            table([["A", "B"], ["C", v]], 5, 6, 2)
        elif fmt == "PPT" and g == 2:
            shape = slide.placeholders[1]
            shape.text = v
            body.append(item("p", v))
        elif fmt == "PPT" and g in {5,17}:
            line(v)
            note(v if g == 17 else "Résumé 東 " + v)
        elif g in {1,18}:
            from pptx.chart.data import CategoryChartData
            from pptx.enum.chart import XL_CHART_TYPE
            chart = CategoryChartData()
            chart.categories = ["West", "East"]
            for i,name in enumerate(("Revenue","Cost","Tax"), 1):
                chart.add_series(name + " " + v, (i,i+4))
            s = shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(6), Inches(4), chart)
            s.chart.has_legend = True
            body.append(item("chart", v))
        elif g == 0:
            group = shapes.add_group_shape()
            child = box(v, group=group)
            child.name = "Rotated " + v
            child.rotation = 30
            group.left, group.top = Inches(3), Inches(2)
            body.append(item("region", v, shape=child.name, center=[Inches(5), Inches(2.35)]))
        elif g == 2:
            line("Caption " + v)
            table([["West", v], ["East", "37"]])
            line("After " + v, 4)
        elif g == 3:
            shape = slide.placeholders[1]
            layout = slide.slide_layout.placeholders.get(idx=1)
            props = layout.text_frame.paragraphs[0]._p.get_or_add_pPr()
            props.set("lvl", "2")
            shape.text = v
            body.append(item("level", v, level=2))
        elif g == 4:
            line("Body " + v)
            notes = slide.notes_slide.notes_text_frame
            p = notes.paragraphs[0]
            p.clear()
            for text,bold in (("Note ",False),(v,True)):
                run = p.add_run()
                run.text, run.font.bold = text,bold
            body.append(item("notes", "Note " + v))
        elif g == 5:
            line("Body " + v)
            image(v)
        elif g == 6:
            blob, matrix = graph_object(v)
            shapes.add_ole_object(BytesIO(blob), "MSGraph.Chart.8", Inches(1), Inches(1),
                                  Inches(5), Inches(3), icon_file=BytesIO(bitmap()))
            body.append(item("table", "", rows=matrix))
        elif g == 7:
            tab = table([[v, "", "East " + v]])
            tab.cell(0,0).merge(tab.cell(0,1))
        elif g == 8:
            shape = box("")
            run = shape.text_frame.paragraphs[0].add_run()
            run.text = "Open " + v
            href = "https://example.org/reports/" + v
            run.hyperlink.address = href
            body.append(item("link", run.text, href=href))
        elif g == 9:
            shape = box("")
            p = shape.text_frame.paragraphs[0]
            p.add_run().text = "West " + v
            p.add_line_break()
            p.add_run().text = "East " + v
            body.append(item("p", "West " + v + "\nEast " + v))
        expected.append(body)

    for target, value in units:
        add_unit(target, value)
    out = BytesIO()
    deck.save(out)
    def remove_picture(parts):
        picture, = [p for p in parts if p.startswith("ppt/media/")]
        del parts[picture]
    data = stable_package(out.getvalue(), remove_picture if n == 177 else None)
    if fmt == "PPT" or alternate:
        from office_track_export import libreoffice_export
        exporter = libreoffice_export if alternate and fmt == "PPT" else desktop_export
        data = exporter(data, "pptx", fmt.lower())
    if fmt == "PPTX" and g == 6:
        from aidocprep.parsers.graph import graph_table
        reopened = Presentation(BytesIO(data))
        observed = [graph_table(shape.ole_format.blob)["rows"] for slide in reopened.slides for shape in slide.shapes
                    if shape.shape_type == MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT
                    and str(shape.ole_format.prog_id).startswith("MSGraph.")]
        if observed != [o["rows"] for slide in expected for o in slide if o["kind"] == "table"]:
            raise ValueError("MS Graph datasheet did not survive the presentation export")
    if n in (177, 178):
        warning = "Slide 1, picture" if n == 177 else "Slide 1: embedded object"
        return Case(key, data, "deck-native", expected, "partial", warning)
    return Case(key, data, "deck-native", expected)


def build(key):
    if key.startswith("PPT-") and (int(key[-3:])-1)//8 in (3, 8):
        return interact(key, lambda units, alternate=False: binary_object_deck(key, units, alternate))
    if int(key[-3:]) > 160:
        return make_deck(key, [(True, "North47")])
    return interact(key, lambda units, alternate=False: make_deck(key, units, alternate))


def binary_object_deck(key, units, alternate):
    from markup_track_ppt import b64, encode

    from aidocprep.parsers.graph import ppt_media
    recipe, expected, matrices, previews = [], [], [], []
    deck = Presentation() if alternate else None
    with_preview = int(key[-3:]) >= 65
    for number, (target, label) in enumerate(units, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6]) if alternate else None
        recipe.append("slide")
        body = []
        if not target or with_preview:
            value = "Caption " + label if target else label
            recipe.append("p\t" + b64(value))
            body.append(item("p", value))
            if alternate:
                slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(.6)).text = value
        if target:
            data, rows = graph_object(label)
            preview = bitmap("Figure " + label if with_preview else None)
            previews.append((number, sha256(preview).hexdigest()))
            recipe.append("graph\t" + base64.b64encode(data).decode() + "\t" + base64.b64encode(preview).decode())
            if alternate:
                slide.shapes.add_ole_object(BytesIO(data), "MSGraph.Chart.8", Inches(1), Inches(3),
                                            Inches(5), Inches(2), icon_file=BytesIO(preview))
            if with_preview:
                body.append(item("preview", "Figure " + label))
            body.append(item("table", "", rows=rows))
            matrices.append((number, rows))
        expected.append(body)
    if alternate:
        output = BytesIO()
        deck.save(output)
        data = desktop_export(stable_package(output.getvalue()), "pptx", "ppt")
    else:
        data = encode("\n".join(recipe))
    with TemporaryDirectory() as folder:
        path = Path(folder) / "native.ppt"
        path.write_bytes(data)
        media = list(ppt_media(path))
        actual = [(e["slide"], e["rows"]) for e in media if "rows" in e]
        if actual != matrices:
            raise ValueError("Producer did not retain the labelled MS Graph data on the expected slides")
        if [(e["slide"], e["image_digest"]) for e in media if e.get("part") == "object_preview"] != previews:
            raise ValueError("Producer did not retain the labelled preview bytes on the expected slides")
    case = Case(key, data, "deck-native-object", expected)
    case.producer = "Microsoft PowerPoint" if alternate else "Apache POI HSLF"
    return case


def check(case, elements, reference):
    if case.kind == "deck-native-object":
        from run import table_rows
        checks = {}
        projected = []
        for number, body in enumerate(case.gold, 1):
            observed = [e for e in elements if (e.get("metadata", {}).get("page_number") if reference else e.get("slide")) == number]
            projected.extend(observed)
            checks[f"slide {number} exact datasheets"] = table_rows(observed, reference) == [
                e["rows"] for e in body if e["kind"] == "table"]
            prose = [e for e in observed if e["type"] not in {"Table", "table", "PageBreak"} and e.get("text")]
            checks[f"slide {number} caption and preview"] = [e["text"] for e in prose] == [
                e["text"] for e in body if e["kind"] != "table"]
            for target in body:
                if target["kind"] == "preview":
                    checks[f"slide {number} preview owner"] = any(
                        e["text"] == target["text"] and (e.get("part") == "object_preview" or
                        (reference and e["type"] == "Image")) for e in prose)
        checks["all content has a labelled slide"] = len(projected) == len(elements)
        checks["slide reading order"] = projected == elements
        return checks
    checks = slide_check(case, elements, reference)
    for i, body in enumerate(case.gold, 1):
        for item in body:
            if item["kind"] not in {"level", "link", "region"}:
                continue
            matching = [e for e in elements if e["text"] == item["text"] and
                        (e.get("metadata",{}).get("page_number") if reference else e.get("slide")) == i]
            if item["kind"] == "level":
                ok = any(e.get("list_level", e.get("metadata",{}).get("category_depth")) == item["level"] for e in matching)
            elif item["kind"] == "region":
                ok = any(e.get("shape") == item["shape"] and
                         all(abs(a-b) < 9144 for a,b in zip(e.get("shape_center_emu", []), item["center"], strict=True))
                         for e in matching if len(e.get("shape_center_emu", [])) == 2)
            else:
                ok = any(item["href"] in e.get("metadata",{}).get("link_urls",[]) or
                         any(r.get("href")==item["href"] and r["text"]==item["text"] for r in e.get("runs",[]))
                         for e in matching)
            checks[f"slide {i} {item['kind']} {item['text']}"] = bool(ok)
    return checks
