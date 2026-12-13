import io
import json
import unittest
from email.message import EmailMessage

from bs4 import BeautifulSoup
from test_formats import package

from converter import ParseError, convert, write_document


class HtmlVisibility(unittest.TestCase):
    def test_draft_price_is_absent_from_document_runs_and_preview(self):
        source = b"""<html><p style="display:none"><a href="#draft">Draft 100</a></p>
            <p>Price <a href="#offer"><b>80</b></a></p></html>"""
        result = convert("offer.html", source)
        output = io.BytesIO()
        write_document("offer.html", source, output)
        document = json.loads(output.getvalue())
        html = result.pop("document_html")
        self.assertEqual(document, result)
        self.assertEqual(document["elements"], [
            {"id": "e1", "type": "paragraph", "text": "Price 80",
             "runs": [{"text": "Price "}, {"text": "80", "marks": ["bold"], "href": "#offer"}]}
        ])
        dom = BeautifulSoup(html, "html.parser")
        self.assertEqual(dom.body.get_text(strip=True, separator=" "), "Price 80")
        self.assertEqual(dom.select_one('a[href="#offer"] strong').text, "80")
        self.assertNotIn("#draft", html)

    def test_cascade_is_local_to_the_inline_declarations(self):
        cases = [
            ("DiSpLaY : \n NoNe ! IMPORTANT ; display: block", False),
            ("display:none; display: inline-block", True),
            ("display:block !important; display: none !important", False),
            ("display:none; display:invalid", False),
            ("visibility: visible !important; VISIBILITY: hidden", True),
            ("visibility:visible; visibility: hidden", False),
            ("visibility:hidden; visibility: visible ! important", True),
            ("visibility:hidden; display:block !important", False),
            ("display: none; visibility:visible !important", False),
            ("/* display:none */ visibility:/* note */hidden", False),
            ("--display:none; content:';visibility:hidden;'; color: blue", True),
            ("background:url(data:text/plain;display:none;); display:inline", True),
        ]
        for style, visible in cases:
            with self.subTest(style=style):
                source = f"""<html><head><style>.offer {{display:none}}</style>
                    <link rel="stylesheet" href="https://example.invalid/style.css"></head>
                    <body><script>draft()</script><p>Price<span class="offer" style="{style}"> 80</span></p>
                    </body></html>"""
                result = convert("offer.html", source.encode())
                self.assertEqual([e["text"] for e in result["elements"]], ["Price 80" if visible else "Price"])

    def test_visibility_inherits_but_visible_descendants_keep_their_formatting(self):
        source = b"""<p>See <a href="#offer" style="visibility:hidden!important">draft
            <i><img alt="hidden alt"><span style="visibility:inherit">old</span>
            <span style="visibility:visible">new<span style="visibility:hidden">draft</span></span></i>
            <br>old</a><span hidden><span style="visibility:visible">draft</span></span>
            <span style="display:none"><b style="display:block;visibility:visible">old</b></span> price</p>"""
        result = convert("offer.html", source)
        element, = result["elements"]
        self.assertEqual(element["text"], "See new price")
        self.assertEqual("".join(r["text"] for r in element["runs"]), element["text"])
        self.assertEqual([r for r in element["runs"] if "href" in r],
                         [{"text": "new", "marks": ["italic"], "href": "#offer"}])
        dom = BeautifulSoup(result["document_html"], "html.parser")
        self.assertEqual(dom.p.text, "See new price")
        self.assertEqual(dom.select_one('a[href="#offer"] em').text, "new")

    def test_visibility_preserves_table_slots_and_display_none_removes_them(self):
        source = b"""<table><tr style="visibility:hidden"><th colspan="2">draft</th>
            <th><span style="visibility: visible">Price</span></th></tr>
            <tr><td>A</td><td style="visibility:hidden"><b>100</b></td>
            <td style="display:none">draft</td><td hidden>draft</td><td><b>80</b></td></tr>
            <tr style="display:none"><td>draft</td></tr></table>"""
        result = convert("offer.html", source)
        grid, = result["elements"]
        self.assertEqual(grid["rows"], [["", "Price"], ["A", "", "80"]])
        self.assertEqual(grid["cell_structure"], [{"row": 0, "column": 0, "header": True, "colspan": 2},
                                                  {"row": 0, "column": 1, "header": True}])
        self.assertEqual(grid["formatted_cells"], [{"row": 1, "column": 2,
                                                    "runs": [{"text": "80", "marks": ["bold"]}]}])
        dom = BeautifulSoup(result["document_html"], "html.parser")
        self.assertEqual([[c.text for c in r.select("th, td")] for r in dom.select("tr")], grid["rows"])
        self.assertEqual(dom.select_one('th[colspan="2"]').text, "")
        self.assertEqual(dom.select_one("td strong").text, "80")

    def test_email_epub_and_saved_notebook_output_use_the_same_html_filter(self):
        markup = '<p>Price <b style="visibility:hidden">100</b><b>80</b></p>'
        mail = EmailMessage()
        mail.set_content(markup, subtype="html")
        book = package({
            "mimetype": "application/epub+zip",
            "META-INF/container.xml": '<container><rootfile full-path="book.opf"/></container>',
            "book.opf": '<package><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>'
                        '</manifest><spine><itemref idref="a"/></spine></package>',
            "a.xhtml": f"<html><body>{markup}</body></html>",
        })
        cell = {"cell_type": "code", "source": "quote()", "outputs": [
            {"output_type": "display_data", "data": {"text/html": markup}}]}
        notebook = json.dumps({"nbformat": 4, "cells": [cell]}).encode()
        for name, data, owner in [
            ("offer.eml", mail.as_bytes(), {}),
            ("offer.epub", book, {"part": "a.xhtml", "spine_index": 1}),
            ("offer.ipynb", notebook, {"notebook_cell": 1, "mime_type": "text/html", "output_index": 1}),
        ]:
            with self.subTest(name=name):
                result = convert(name, data)
                self.assertEqual(result["status"], "complete")
                self.assertNotIn("100", json.dumps(result))
                item = result["elements"][-1]
                self.assertEqual({k: item[k] for k in owner}, owner)
                self.assertEqual(item["text"], "Price 80")
                self.assertEqual(item["runs"], [{"text": "Price "}, {"text": "80", "marks": ["bold"]}])
                dom = BeautifulSoup(result["document_html"], "html.parser")
                self.assertEqual(dom.select_one("p strong").text, "80")

    def test_empty_markdown_cell_fallback_never_restores_filtered_html(self):
        cells = [{"cell_type": "markdown", "source": source} for source in
                 ['<p style="display:none">Draft 100</p>', '<p hidden>Draft 100</p>', '---', '**Price 80**']]
        result = convert("offer.ipynb", json.dumps({"nbformat": 4, "cells": cells}).encode())
        self.assertEqual([(e["notebook_cell"], e["text"]) for e in result["elements"]],
                         [(1, ""), (2, ""), (3, "---"), (4, "Price 80")])
        self.assertNotIn("100", json.dumps(result))

    def test_hidden_only_html_has_no_readable_content(self):
        with self.assertRaises(ParseError) as caught:
            convert("offer.html", b'<p style="visibility:hidden">Draft 100</p>')
        self.assertEqual(caught.exception.code, "no_content")
