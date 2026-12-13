"""DrawingML and VML text stay at the anchor and in the originating Word story."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
from jsonschema import validate
from test_formats import image_bytes, package
from test_word_lists import document, item

from converter import convert, create_converter, write_document

TESTS = Path(__file__).resolve().parent
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = f'''xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="{REL}"
    xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
    xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
    xmlns:wpg="http://schemas.microsoft.com/office/word/2010/wordprocessingGroup"
    xmlns:v="urn:schemas-microsoft-com:vml"
    xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'''


def word(body, **parts):
    parts["word/document.xml"] = f"<w:document {NS}><w:body>{body}</w:body></w:document>"
    return package(parts)


def relationships(*items):
    rels = "".join(f'<Relationship Id="{rid}" Type="{REL}/{kind}" Target="{target}"/>'
                   for rid, kind, target in items)
    return f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>'


def para(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def vml(blocks, identity="box"):
    return (f'<w:pict><v:rect id="{identity}" style="position:absolute;margin-left:15pt">'
            f'<v:textbox><w:txbxContent>{blocks}</w:txbxContent></v:textbox></v:rect></w:pict>')


def drawing(blocks, placement="anchor"):
    return f"""<w:drawing><wp:{placement}>
        <wp:positionH relativeFrom="page"><wp:posOffset>-701</wp:posOffset></wp:positionH>
        <wp:positionV relativeFrom="margin"><wp:align>top</wp:align></wp:positionV>
        <wp:extent cx="1800000" cy="500000"/><wp:docPr id="9" name="Note"/>
        <a:graphic><a:graphicData>{blocks}</a:graphicData></a:graphic>
        </wp:{placement}></w:drawing>"""


def shape(blocks, props=""):
    return f"<wps:wsp>{props}<wps:txbx><w:txbxContent>{blocks}</w:txbxContent></wps:txbx></wps:wsp>"


def anchored(graphic, before="Lead", after="Tail"):
    return f"<w:p><w:r><w:t>{before}</w:t>{graphic}<w:t>{after}</w:t></w:r></w:p>"


class WordDrawings(unittest.TestCase):
    def assert_order(self, source, expected):
        doc = convert("anchor.docx", source)
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        self.assertEqual([e["text"] for e in doc["elements"]], expected)
        html = BeautifulSoup(doc["document_html"], "html.parser").body
        self.assertEqual([e.text for e in html.select("p, td")], expected)
        stream = io.BytesIO()
        write_document("anchor.docx", source, stream)
        saved = json.loads(stream.getvalue())
        validate(saved, json.loads((TESTS.parent / "web/schemas/aidocprep-document-v1.json").read_bytes()))
        self.assertEqual(saved["elements"], doc["elements"])
        return doc["elements"], html

    def test_anchor_splits_one_run_and_selects_only_native_choice(self):
        text = para("Top") + para("Bottom")
        fallback = vml(text + '<w:p><w:bookmarkStart w:name="Hidden" w:id="81"/></w:p>')
        graphic = (f'<mc:AlternateContent><mc:Choice Requires="wps">{drawing(shape(text))}</mc:Choice>'
                   f'<mc:Fallback>{fallback}</mc:Fallback></mc:AlternateContent>')
        items, html = self.assert_order(word(anchored(graphic)), ["Lead", "Top", "Bottom", "Tail"])
        self.assertEqual([e["part"] for e in items], ["body"] * 4)
        self.assertEqual([e.get("text_box_paragraph") for e in items], [None, 1, 2, None])
        first = items[1]["shape"]
        self.assertEqual((first["id"], first["name"], first["placement"]), ("9", "Note", "anchor"))
        self.assertEqual(first["positionH"], {"relativeFrom": "page", "posOffset": "-701"})
        self.assertEqual(first["positionV"], {"relativeFrom": "margin", "align": "top"})
        self.assertEqual(first["extent"], {"cx": "1800000", "cy": "500000"})
        self.assertEqual([json.loads(p["data-shape"]) for p in html.select("[data-shape]")], [first, first])

    def test_group_order_is_source_order_with_child_identity_and_offsets(self):
        children = "".join(shape(para(value), f'<wps:cNvPr id="{key}"/><wps:spPr>'
                                 f'<a:xfrm><a:off x="4" y="{y}"/></a:xfrm></wps:spPr>')
                           for key, value, y in [(22, "South", 555), (21, "North", 115)])
        transform = '<wpg:grpSpPr><a:xfrm><a:off x="60" y="30"/></a:xfrm></wpg:grpSpPr>'
        graphic = drawing(f"<wpg:wgp>{transform}{children}</wpg:wgp>", "inline")
        items, _ = self.assert_order(word(anchored(graphic)), ["Lead", "South", "North", "Tail"])
        shapes = [e["shape"] for e in items[1:3]]
        self.assertEqual([(s["placement"], s["group_id"], s["id"], s["transform"]["off"]["y"]) for s in shapes],
                         [("inline", "9", "22", "555"), ("inline", "9", "21", "115")])
        self.assertTrue(all(s["group_transform"]["off"]["x"] == "60" for s in shapes))

    def test_native_vml_fallback_and_formatted_cell_ownership(self):
        fallback = vml(para("Start") + '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Stop</w:t></w:r></w:p>')
        graphic = (f'<mc:AlternateContent><mc:Choice Requires="wps"><w:drawing/></mc:Choice>'
                   f'<mc:Fallback>{fallback}</mc:Fallback></mc:AlternateContent>{vml(para("Second"), "B")}')
        grid = f'<w:tbl><w:tr><w:tc>{para("Neighbor")}</w:tc><w:tc>{anchored(graphic)}</w:tc></w:tr></w:tbl>'
        doc = convert("grid.docx", word(grid))
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        table, = doc["elements"]
        values = ["Neighbor", "Lead\nStart\nStop\nSecond\nTail"]
        self.assertEqual(table["rows"], [values])
        cell, = table["formatted_cells"]
        self.assertEqual((cell["row"], cell["column"]), (0, 1))
        boxes = [r for r in cell["runs"] if "shape" in r]
        self.assertEqual([(r["shape"]["id"], r["text_box_paragraph"], r["text"]) for r in boxes],
                         [("box", 1, "Start"), ("box", 2, "Stop"), ("B", 1, "Second")])
        self.assertEqual(boxes[0]["shape"]["style"], "position:absolute;margin-left:15pt")
        html = BeautifulSoup(doc["document_html"], "html.parser")
        self.assertEqual([c.text for c in html.select("td")], values)
        self.assertEqual(html.strong.text, "Stop")

    def test_header_relationships_and_review_context_are_scoped_to_the_box(self):
        inside = ('<w:p><w:commentRangeStart w:id="11"/><w:hyperlink r:id="url">'
                  '<w:del w:id="71"><w:r><w:delText>Old</w:delText></w:r></w:del></w:hyperlink>'
                  '<w:r><w:footnoteReference w:id="7"/></w:r></w:p>' + para("New"))
        header = f"""<w:hdr {NS}><w:p><w:r><w:t>Before</w:t></w:r>
          <w:ins w:id="2" w:author="Editor"><w:hyperlink w:anchor="local"><w:r>
          {drawing(shape(inside))}</w:r></w:hyperlink></w:ins><w:r><w:t>After</w:t></w:r></w:p></w:hdr>"""
        body = para("Body") + '<w:sectPr><w:headerReference w:type="default" r:id="head"/></w:sectPr>'
        source = word(body, **{
            "word/_rels/document.xml.rels": relationships(("head", "header", "header1.xml"),
                                                           ("url", "hyperlink", "https://body.invalid/")),
            "word/header1.xml": header,
            "word/_rels/header1.xml.rels": relationships(("url", "hyperlink", "https://header.invalid/")),
        })
        items, html = self.assert_order(source, ["Body", "Before", "Old", "New", "After"])
        before, old, new, after = items[1:]
        for block in (old, new):
            self.assertEqual((block["part"], block["story_role"]), ("word/header1.xml", "header"))
            self.assertEqual(block["section_references"][0]["section"], 1)
            self.assertEqual(block["runs"][0]["comment_ids"], ["11"])
        self.assertNotIn("footnote_ids", before)
        self.assertEqual(old["footnote_ids"], ["7"])
        self.assertNotIn("runs", after)
        self.assertEqual([r["id"] for r in old["runs"][0]["revisions"]], ["2", "71"])
        self.assertEqual(html.select_one('a[href="https://header.invalid/"] ins del').text, "Old")
        self.assertEqual(html.select_one('a[href="#local"] ins').text, "New")

    def test_box_counter_is_separate_and_the_host_advances_once(self):
        graphic = f'<w:pict><w:txbxContent>{item("One")}{item("Two")}</w:txbxContent></w:pict>'
        second = f'<w:pict><w:txbxContent>{item("Other")}</w:txbxContent></w:pict>'
        body = item("Lead").replace("</w:r>", f"{graphic}{second}<w:t>Tail</w:t></w:r>") + item("Resume")
        doc, html = document(body)
        self.assertEqual([(e["text"], e.get("list_ordinal")) for e in doc["elements"]],
                         [("Lead", 4), ("One", 4), ("Two", 5), ("Other", 4), ("Tail", None), ("Resume", 5)])
        self.assertEqual([ol["start"] for ol in html.find_all("ol", recursive=False)], ["4", "4", "4", "5"])

    def test_host_references_survive_a_trailing_anchor_without_absorbing_box_references(self):
        for kind in ("footnote", "endnote", "comment"):
            before, after, internal = [f'<w:r><w:{kind}Reference w:id="{i}"/></w:r>' for i in (1, 2, 3)]
            notes = "".join(f'<w:{kind} w:id="{i}">{para(f"Note {i}")}</w:{kind}>' for i in (1, 2, 3))
            parts = {f"word/{kind}s.xml": f'<w:{kind}s {NS}>{notes}</w:{kind}s>'}
            inside = f'<w:p><w:r><w:t>Box</w:t></w:r>{internal}</w:p>'
            for graphic in (vml(inside), drawing(shape(inside))):
                for trailing in (True, False):
                    with self.subTest(kind=kind, vml=graphic.startswith("<w:pict"), trailing=trailing):
                        tail = "" if trailing else "<w:r><w:t>Tail</w:t></w:r>"
                        body = (f'<w:p><w:r><w:t>Lead</w:t></w:r>{before}<w:r>{graphic}</w:r>'
                                f'{after}{tail}</w:p>{para("Next")}')
                        expected = ["Lead", "Box"] + ([] if trailing else ["Tail"])
                        items, _ = self.assert_order(word(body, **parts), expected + ["Next", "Note 1", "Note 2", "Note 3"])
                        refs = [["1", "2"], ["3"]] if trailing else [["1"], ["3"], ["2"]]
                        self.assertEqual([e.get(kind + "_ids") for e in items], refs + [None] * 4)

    def test_references_stay_in_their_table_cell_and_out_of_the_box(self):
        inside = '<w:p><w:r><w:t>Box</w:t><w:footnoteReference w:id="3"/></w:r></w:p>'
        host = (f'<w:p><w:r><w:t>Lead</w:t>{vml(inside)}</w:r>'
                '<w:r><w:footnoteReference w:id="2"/></w:r></w:p>')
        grid = f'<w:tbl><w:tr><w:tc>{host}</w:tc><w:tc>{para("Neighbor")}</w:tc></w:tr></w:tbl>'
        stream = io.BytesIO()
        write_document("cell.docx", word(grid + para("After")), stream)
        table, following = json.loads(stream.getvalue())["elements"]
        self.assertEqual(table["rows"], [["Lead\nBox", "Neighbor"]])
        cell, = table["formatted_cells"]
        self.assertEqual((cell["row"], cell["column"]), (0, 0))
        self.assertEqual([r.get("footnote_ids") for r in cell["runs"]], [["2"], None, ["3"]])
        self.assertNotIn("footnote_ids", following)

    def test_box_only_host_references_belong_to_anchor_not_box(self):
        inside = '<w:p><w:r><w:t>Box</w:t><w:footnoteReference w:id="3"/></w:r></w:p>'
        for graphic in (vml(inside), drawing(shape(inside))):
            body = (f'<w:p><w:r>{graphic}</w:r><w:r><w:footnoteReference w:id="2"/></w:r></w:p>'
                    + para("Next"))
            items, _ = self.assert_order(word(body), ["Box", "Next"])
            self.assertEqual(items[0]["shape"]["anchor_references"], {"footnote_ids": ["2"]})
            self.assertEqual(items[0]["footnote_ids"], ["3"])
            self.assertNotIn("footnote_ids", items[1])

    def test_choice_and_comment_holdout(self):
        with patch.object(sys, "path", [str(TESTS / "parity"), *sys.path]):
            from next_wave_word_holdouts import build
            from next_wave import check
            case = build("DOCX-404")
            doc = convert(case.name, case.data)
            checks = check(case, doc)
        self.assertTrue(all(checks.values()), checks)
        self.assertNotIn("Archived fallback plate", doc["document_html"])
        self.assertEqual(doc["document_html"].count("Accepted visible plate"), 1)

    def test_nested_image_ocr_runs_once_in_source_order_and_keeps_description(self):
        image = ('<w:drawing><wp:inline><wp:docPr id="7" descr="Map" title="Plan"/>'
                 '<a:blip r:embed="image"/></wp:inline></w:drawing>')
        graphic = drawing(shape(anchored(image, "See ", ".")))
        source = word(anchored(graphic), **{
            "word/_rels/document.xml.rels": relationships(("image", "image", "media/scan.png")),
            "word/media/scan.png": image_bytes("PNG"),
        })
        provider = Mock(return_value=[{"text": "East", "bbox": (0, 0, 5, 5)}])
        doc = create_converter(ocr=lambda: provider).convert("map.docx", source)
        provider.assert_called_once()
        self.assertEqual([e["text"] for e in doc["elements"]], ["Lead", "See MapEast.", "Tail"])
        _, desc, ocr, _ = doc["elements"][1]["runs"]
        self.assertEqual((desc["role"], desc["title"]), ("image_description", "Plan"))
        self.assertEqual((ocr["method"], ocr["image"]), ("ocr", "word/media/scan.png"))
        off = create_converter(ocr="off").convert("map.docx", source)
        self.assertEqual(off["status"], "partial")
        self.assertIn("See Map.", [e["text"] for e in off["elements"]])
        self.assertTrue(any("disabled" in warning for warning in off["warnings"]))

    def test_unreadable_drawing_preserves_surrounding_content(self):
        bad = '<w:pict/><w:drawing><a:blip r:embed="missing"/></w:drawing>'
        doc = convert("bad.docx", word(para("Before") + anchored(bad, "", "") + para("After")))
        self.assertEqual([e["text"] for e in doc["elements"]], ["Before", "After"])
        self.assertEqual(doc["status"], "partial")
        self.assertTrue(any("Word drawing" in w for w in doc["warnings"]))
        self.assertTrue(any("missing" in w and "word/document.xml" in w for w in doc["warnings"]))

    def test_malformed_box_recovers_bare_runs_and_marks_partial(self):
        malformed = vml('<w:r><w:rPr><w:i/></w:rPr><w:t>Unwrapped</w:t></w:r>' + para("Intact"))
        doc = convert("bad.docx", word(anchored(malformed)))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual([e["text"] for e in doc["elements"]], ["Lead", "Unwrapped", "Intact", "Tail"])
        self.assertEqual(doc["elements"][1]["runs"][0]["marks"], ["italic"])
        self.assertTrue(any("malformed Word drawing" in w for w in doc["warnings"]))
