"""Word numbering is story-local evidence, separate from paragraph text and marks."""
import unittest

from bs4 import BeautifulSoup
from test_formats import package

from converter import convert


NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def item(text, number=7, level=0, style="", marks=""):
    properties = f'<w:pStyle w:val="{style}"/>' if style else ""
    if number is not None:
        properties += f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{number}"/></w:numPr>'
    return f'<w:p><w:pPr>{properties}</w:pPr><w:r><w:rPr>{marks}</w:rPr><w:t>{text}</w:t></w:r></w:p>'


def document(body, *, levels="", overrides="", **parts):
    numbering = f"""<w:numbering {NS}>
      <w:abstractNum w:abstractNumId="3">
        <w:lvl w:ilvl="0"><w:start w:val="2"/><w:numFmt w:val="decimal"/></w:lvl>
        {levels}
      </w:abstractNum>
      <w:num w:numId="7"><w:abstractNumId w:val="3"/>
        <w:lvlOverride w:ilvl="0"><w:startOverride w:val="4"/></w:lvlOverride>
        {overrides}
      </w:num>
      <w:num w:numId="8"><w:abstractNumId w:val="3"/>
        <w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>
      </w:num>
      <w:num w:numId="9"><w:abstractNumId w:val="3"/></w:num>
    </w:numbering>"""
    parts["word/document.xml"] = f"<w:document {NS}><w:body>{body}</w:body></w:document>"
    parts["word/numbering.xml"] = numbering
    doc = convert("steps.docx", package(parts))
    return doc, BeautifulSoup(doc["document_html"], "html.parser").body


class WordLists(unittest.TestCase):
    def test_nested_styles_overrides_bullets_and_cancellation(self):
        styles = f"""<w:styles {NS}><w:style w:type="paragraph" w:styleId="Step">
          <w:pPr><w:numPr><w:numId w:val="7"/></w:numPr></w:pPr></w:style>
          <w:style w:type="paragraph" w:styleId="Check"><w:basedOn w:val="Step"/></w:style>
        </w:styles>"""
        levels = """<w:lvl w:ilvl="1"><w:start w:val="1"/><w:pStyle w:val="Step"/></w:lvl>
                    <w:lvl w:ilvl="2"><w:numFmt w:val="bullet"/></w:lvl>"""
        body = (item("Pack") + item("Seal", None, style="Check", marks="<w:b/>")
                + item("Label", level=2) + item("Weigh", level=1) + item("Ship", style="Check")
                + item("Track", level=1) + item("Cancelled", 0, style="Check"))
        doc, html = document(body, levels=levels, **{"word/styles.xml": styles})
        self.assertEqual(doc["status"], "complete")
        items = doc["elements"]
        self.assertEqual([e["text"] for e in items], ["Pack", "Seal", "Label", "Weigh", "Ship", "Track", "Cancelled"])
        self.assertEqual([(e["list_kind"], e["list_level"], e.get("list_ordinal")) for e in items[:-1]],
                         [("ol", 0, 4), ("ol", 1, 1), ("ul", 2, None), ("ol", 1, 2), ("ol", 0, 5), ("ol", 1, 1)])
        self.assertEqual(items[1]["runs"], [{"text": "Seal", "marks": ["bold"]}])
        self.assertEqual(items[-1]["type"], "paragraph")
        self.assertNotIn("list_ordinal", items[-1])
        self.assertEqual(html.ol["start"], "4")
        self.assertEqual(html.select_one("ol > li > ol > li > strong").text, "Seal")
        self.assertEqual(html.select_one("ol > li > ol > li > ul > li").text.strip(), "Label")
        self.assertFalse(html.select("ul[start], ul > li[value]"))
        self.assertEqual([li.get("value") for li in html.select("li")], ["4", "1", None, "2", "5", "1"])
        self.assertEqual(list(html.stripped_strings), [e["text"] for e in items])

    def test_scopes_instances_and_continuation_after_prose(self):
        body = (item("First") + item("Break", None) + item("Resume") + item("Restart", 8)
                + item("Gap", None) + item("New", 9) + item("Independent", 8) + item("Back"))
        doc, html = document(body)
        items = [e for e in doc["elements"] if e["type"] == "list_item"]
        self.assertEqual([(e["list_id"], e["list_ordinal"]) for e in items],
                         [("7", 4), ("7", 5), ("8", 1), ("9", 2), ("8", 2), ("7", 6)])
        self.assertEqual([ol["start"] for ol in html.find_all("ol", recursive=False)], ["4", "5", "1", "2", "2", "6"])
        self.assertEqual(list(html.stripped_strings), [e["text"] for e in doc["elements"]])

    def test_restart_threshold_and_never_restart(self):
        levels = """<w:lvl w:ilvl="1"><w:start w:val="3"/><w:lvlRestart w:val="0"/></w:lvl>
                    <w:lvl w:ilvl="2"><w:start w:val="1"/><w:lvlRestart w:val="1"/></w:lvl>"""
        overrides = """<w:lvlOverride w:ilvl="2"><w:startOverride w:val="6"/>
                       <w:lvl w:ilvl="2"><w:numFmt w:val="lowerLetter"/><w:lvlRestart w:val="0"/>
                       </w:lvl></w:lvlOverride>"""
        body = "".join(item(text, level=depth) for text, depth in zip("ABCDEFGH", [0, 1, 2, 1, 2, 0, 1, 2]))
        doc, html = document(body, levels=levels, overrides=overrides)
        self.assertEqual([e["list_ordinal"] for e in doc["elements"]], [4, 3, 6, 4, 7, 5, 5, 6])
        self.assertEqual([ol["start"] for ol in html.select("li > ol")], ["3", "6", "7", "5", "6"])

    def test_bullet_parent_resets_children_to_zero_when_start_is_omitted(self):
        levels = """<w:lvl w:ilvl="1"><w:numFmt w:val="bullet"/></w:lvl>
                    <w:lvl w:ilvl="2"><w:numFmt w:val="decimal"/></w:lvl>"""
        body = "".join(item(text, level=depth) for text, depth in zip("ABCDE", [1, 2, 2, 1, 2]))
        doc, html = document(body, levels=levels)
        self.assertEqual([e.get("list_ordinal") for e in doc["elements"]], [None, 0, 1, None, 0])
        self.assertEqual([ol["start"] for ol in html.select("ul > li > ol")], ["0", "0"])

    def test_stories_reset_but_wrappers_share_counters(self):
        body = item("Before") + f'<w:sdt><w:sdtContent><w:ins w:id="1">{item("Inside")}</w:ins></w:sdtContent></w:sdt>'
        notes = "".join(f'<w:footnote w:id="{i}">{item("Note")}</w:footnote>' for i in (1, 2))
        doc, html = document(body + item("After"), **{
            "word/footnotes.xml": f"<w:footnotes {NS}>{notes}</w:footnotes>",
            "word/header1.xml": f'<w:hdr {NS}>{item("Header")}</w:hdr>',
        })
        self.assertEqual([(e["text"], e["list_ordinal"]) for e in doc["elements"]],
                         [("Before", 4), ("Inside", 5), ("After", 6), ("Note", 4), ("Note", 4), ("Header", 4)])
        self.assertEqual([e.get("note_id") for e in doc["elements"][3:5]], ["1", "2"])
        self.assertEqual(html.ins.text, "Inside")
        self.assertEqual([ol["start"] for ol in html.find_all("ol", recursive=False)], ["4"] * 4)

    def test_unrendered_items_and_cell_paragraphs_advance_the_list(self):
        def table(content):
            return f"<w:tbl><w:tr><w:tc>{content}</w:tc></w:tr></w:tbl>"

        body = item("Before") + item("") + item("Visible") + table(item("Cell") + table(item("Nested"))) + item("After")
        doc, html = document(body)
        self.assertEqual([e.get("list_ordinal") for e in doc["elements"]], [4, 6, None, None, 9])
        self.assertEqual([li["value"] for li in html.select("ol > li")], ["4", "6", "9"])
        self.assertEqual(list(html.stripped_strings), ["Before", "Visible", "Cell", "Nested", "After"])

    def test_bad_numbering_is_local_and_keeps_marks(self):
        body = item("First") + item("Review", level=1, marks="<w:i/>") + item("Last")
        for invalid in ('<w:start w:val="bad"/>', '<w:lvlRestart w:val="-1"/>', '<w:start/>'):
            with self.subTest(invalid=invalid):
                doc, html = document(body, levels=f'<w:lvl w:ilvl="1">{invalid}</w:lvl>')
                self.assertEqual(doc["status"], "partial")
                self.assertTrue(any("body" in message and "list" in message for message in doc["warnings"]))
                self.assertEqual([e.get("list_ordinal") for e in doc["elements"]], [4, None, 5])
                self.assertEqual(html.p.em.text, "Review")

    def test_invalid_parent_override_does_not_reset_valid_children(self):
        levels = '<w:lvl w:ilvl="1"/><w:lvl w:ilvl="2"><w:start w:val="7"/></w:lvl>'
        overrides = '<w:lvlOverride w:ilvl="1"><w:startOverride w:val="invalid"/></w:lvlOverride>'
        body = item("Before", level=2) + item("Damaged", level=1) + item("After", level=2)
        doc, html = document(body, levels=levels, overrides=overrides)
        self.assertEqual(doc["status"], "partial")
        self.assertEqual([e.get("list_ordinal") for e in doc["elements"]], [7, None, 8])
        self.assertEqual(list(html.stripped_strings), ["Before", "Damaged", "After"])
