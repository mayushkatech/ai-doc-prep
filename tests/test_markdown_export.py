"""Markdown replays the full conversion, including partial and formatted content."""

import io
import unittest
from pathlib import Path
from tempfile import TemporaryFile

from bs4 import BeautifulSoup
from quality.large import large_workbook

from aidocprep import saved_elements, write_document, write_markdown
from parsers.common import table
from parsers.formatting import formatted, inline_html, run
from parsers.markdown_export import markdown_parts
from parsers.textual import markdown_renderer


def render(*elements):
    return "".join(markdown_parts("sample", elements, "complete", []))


def parsed(markdown):
    return BeautifulSoup(markdown_renderer().render(markdown), "html.parser")


def paragraph(*runs):
    return {"type": "paragraph", **formatted(list(runs))}


class MarkdownExport(unittest.TestCase):
    def test_sample_payment_terms_survive_both_projections(self):
        sample = Path(__file__).resolve().parents[1] / "web/samples/payment-terms.docx"
        document, output = io.BytesIO(), io.BytesIO()
        meta, _ = write_document(sample.name, sample.read_bytes(), document)
        write_markdown(document, meta, output)
        markdown = output.getvalue().decode()
        self.assertIn("Payment due in *~~30 days~~* <u>**15 days**</u>.", markdown)
        self.assertEqual(markdown.count("Withdrawn"), 1)
        dom = parsed(markdown)
        self.assertEqual(dom.select_one("td s").text, "Withdrawn")
        self.assertEqual([td.text for td in dom.select("td")], ["Withdrawn", "Approved"])

    def test_mixed_marks_and_tracked_changes_do_not_bleed(self):
        element = paragraph(
            run("before "), run("old", ["bold", "deletion"]), run("new", ["bold", "insertion"]),
            run(" now "), run("yes", ["italic"]), run("no", ["strikethrough"]), run(" after"),
        )
        markdown = render(element)
        dom = parsed(markdown)
        self.assertEqual(dom.p.text, element["text"])
        for tag, value in (("del strong", "old"), ("ins strong", "new"), ("em", "yes"), ("s", "no")):
            self.assertEqual(dom.select_one(tag).text, value)

    def test_escaped_table_values_and_short_rows(self):
        runs = [run("old", ["deletion"]), run("new", ["insertion"])]
        grid = table([["short"], ["雪 | 😀", "1\r\n2", "oldnew"], [r"a\|b", "<u>literal</u>"]],
                     formatted_cells=[{"row": 1, "column": 2, "runs": runs}])
        markdown = render(grid)
        self.assertIn("| short |  |  |", markdown)
        self.assertIn(r"| 雪 \| 😀 | 1<br>2 | <del>old</del><ins>new</ins> |", markdown)
        self.assertNotIn("<u>", markdown)
        dom = parsed(markdown)
        self.assertEqual([th.text for th in dom.select("th")], ["", "", ""])
        self.assertEqual([td.text for td in dom.select("td")],
                         ["short", "", "", "雪 | 😀", "12", "oldnew", r"a\|b", "<u>literal</u>", ""])

    def test_designated_header_and_incremental_rows(self):
        grid = table([["first"], ["second", "late"]],
                     cell_structure=[{"row": 0, "column": 0, "header": True}])

        def elements():
            yield grid
            self.fail("Requested the next element before finishing the table.")

        parts = markdown_parts("sample", elements(), "complete", [])
        self.assertEqual(next(parts), "# sample\n\n")
        self.assertEqual(next(parts), "| first |  |\n")
        self.assertEqual(next(parts), "| --- | --- |\n")
        self.assertEqual(next(parts), "| second | late |\n")
        self.assertEqual(parsed(render(grid)).th.text, "first")

    def test_extreme_row_width_change_does_not_multiply_output_size(self):
        grid = table([["early"]] * 1000 + [[""] * 500 + ["late"]])
        md = render(grid)
        self.assertEqual(md.count("|"), (1000 + 2) * 2 + (1 + 2) * 502)
        self.assertEqual(md.count("early"), 1000)
        self.assertTrue(md.rstrip().endswith("late |"))

    def test_only_shared_safe_links_are_active(self):
        urls = ["https://example.org/a(b)?x=a&y=b", "http://example.org/", "mailto:m@example.org", "#part"]
        rejected = ["javascript:alert(1)", "data:text/html,hello", "file:///temp/file", "//host", "https://["]
        runs = [run(f"Link {i}", href=url) for i, url in enumerate(urls + rejected)]
        md = render(paragraph(*runs))
        dom = parsed(md)
        self.assertEqual(dom.p.text, "".join(r["text"] for r in runs))
        self.assertEqual([a.text for a in dom.select("a")], [f"Link {i}" for i in range(len(urls))])
        self.assertEqual(dom.a["href"], "https://example.org/a%28b%29?x=a&y=b")
        html = BeautifulSoup(inline_html(runs), "html.parser")
        self.assertEqual([a["href"] for a in html.select("a")], urls)
        self.assertEqual([s["data-href"] for s in html.select("span")], rejected)

    def test_link_and_literal_text_cannot_inject_markup(self):
        danger = '](https://extra)![img](https://other) <img src="bad"> &amp;'
        element = paragraph(run("!"), run(danger, href="https://example.org/a)\n![x](https://other)"),
                            run("\n# Fake\n1. Fake\n- Fake\n---\n```\n<div>"))
        md = render(element)
        self.assertNotIn("<img", md)
        dom = parsed(md)
        self.assertEqual([a.text for a in dom.select("a")], [danger])
        self.assertFalse(dom.select("img, li, hr, pre, div"))
        self.assertEqual([h.text for h in dom.select("h1")], ["sample"])

    def test_indented_markup_and_incomplete_runs_remain_literal(self):
        text = "Title\n==\n   ---\n    - item\n  1) item\n + item\n===\n---\n=   \n```\n<tag>"
        md = render({"type": "paragraph", "text": text, "runs": [run("Title", ["bold"])]})
        dom = parsed(md)
        self.assertFalse(dom.select("li, hr, pre, h2, tag"))
        self.assertEqual([h.text for h in dom.select("h1")], ["sample"])
        self.assertIn("1) item", dom.p.text)
        self.assertIn("<tag>", dom.p.text)

    def test_fences_contain_code_even_in_quotes(self):
        code = "```\n<script>demo()</script>\n````\n"
        md = render({"type": "code", "text": code, "language": "python", "quote_depth": 1},
                    {"type": "code", "text": "safe", "language": "```\n<img>"},
                    paragraph(run("x "), run("`a``b`", ["code"])))
        self.assertIn("> `````python", md)
        dom = parsed(md)
        self.assertEqual(dom.blockquote.code.text, code)
        self.assertEqual(dom.p.code.text, "`a``b`")
        self.assertFalse(dom.select("script, img"))

    def test_lists_ordinals_continuations_and_quotes(self):
        elements = [
            {"type": "heading", "level": 2, "text": "Steps"},
            {"type": "list_item", "list_ordinal": 10, "text": "Parent"},
            {"type": "list_item", "list_level": 1, "text": "Child"},
            {"type": "list_continuation", "list_level": 0, "text": "More"},
            {"type": "list_item", "list_kind": "ol", "text": "Next"},
            {"type": "list_item", "list_kind": "ol", "list_ordinal": 3, "text": "Restart"},
            {"type": "quoted_reply", "text": "> first\n> second"},
            {"type": "paragraph", "quote_depth": 2, "text": "Nested"},
        ]
        markdown = render(*elements)
        self.assertIn("## Steps\n\n10. Parent\n    - Child\n\n    More\n11. Next", markdown)
        self.assertIn("> first  \n> second", markdown)
        dom = parsed(markdown)
        self.assertEqual([ol.get("start") for ol in dom.select("ol")], ["10", "3"])
        self.assertEqual(dom.select_one("ol li ul li").text.strip(), "Child")
        self.assertEqual(dom.select_one("blockquote blockquote").text.strip(), "Nested")

    def test_partial_and_source_transitions(self):
        elements = [
            {"type": "paragraph", "text": "one", "source_path": ["outer.zip", "<img>.pdf"], "page": 1},
            {"type": "paragraph", "text": "two", "source_path": ["outer.zip", "<img>.pdf"], "page": 1},
            {"type": "page", "text": "", "source_path": ["outer.zip", "<img>.pdf"], "page": 2,
             "page_status": "unreadable"},
            {"type": "paragraph", "text": "three", "source_path": ["other.pdf"], "page": 2},
            {"type": "paragraph", "text": "four", "slide": 4},
        ]
        md = "".join(markdown_parts("<img>.zip", elements, "partial", ["Missing <img>\n# Fake"]))
        self.assertIn("**Partial extraction**", md)
        self.assertIn("Missing &lt;img&gt;", md)
        self.assertIn("unreadable", md)
        dom = parsed(md)
        self.assertFalse(dom.select("img"))
        self.assertEqual([h.text for h in dom.select("h2")], [
            "Attachment outer.zip / <img>.pdf", "Page 1", "Page 2", "Attachment other.pdf", "Page 2",
            "Source <img>.zip", "Slide 4",
        ])

    def test_addressed_rows_close_before_comments_and_source_changes(self):
        grid = table([["path\\x\t南\r\n```", "42"]], sheet="Records", cells=[{"cell": "A2"}, {"cell": "D2"}])
        other = table([["one", "", "two"], ["", "three"]], sheet="Records", source_path=["book.xls"],
                      cells=[{"cell": c} for c in ("A1", "C1", "B4")])
        markdown = render(grid, {"type": "comment", "cell": "D2", "sheet": "Records", "text": "check"},
                          grid, other)
        self.assertEqual(markdown.count("## Sheet Records"), 2)
        self.assertIn("```\n\n**Comment D2** check", markdown)
        self.assertIn("```\n\n## Attachment book.xls", markdown)
        self.assertEqual([c.text for c in parsed(markdown).select("pre code")],
                         ["A2=path\\\\x\\t南\\r\\n```\tD2=42\n"] * 2 + ["A1=one\tC1=two\nB4=three\n"])

    def test_sheet_with_missing_rendered_values_or_addresses(self):
        grid = table([["one"]], sheet="S", cells=[
            {"cell": "A1", "value": "one"}, {"cell": "D1", "value": 0}, {"cell": "E1", "formula": "D1+1"},
        ])
        extra = table([["two", "```", "tail"]], sheet="S", cells=[{"cell": "B2", "value": "two"}])
        md = render(grid, extra)
        self.assertEqual(parsed(md).code.text, "A1=one\tD1=0\tE1==D1+1\nB2=two\n?=```\t?=tail\n")

    def test_full_csv_replays_beyond_preview_without_mutating_json(self):
        data = b"alpha,beta,gamma,delta\n" * 12000 + "last,東京,😀,tail\n".encode()
        document, output, preview = io.BytesIO(), io.BytesIO(), []
        meta, count = write_document("data.csv", data, document, preview_elements=preview)
        self.assertEqual((count, preview), (1, []))
        original = document.getvalue()
        write_markdown(document, meta, output)
        self.assertEqual(document.getvalue(), original)
        self.assertEqual(next(saved_elements(document))["rows"][-1][-1], "tail")
        md = output.getvalue().decode()
        self.assertEqual(md.count("alpha"), 12000)
        self.assertTrue(md.rstrip().endswith("| last | 東京 | 😀 | tail |"))

    def test_large_workbook_tail_and_formula_only_sheet(self):
        with TemporaryFile() as document, TemporaryFile() as output:
            meta, count = write_document("records.xlsx", large_workbook(), document)
            self.assertEqual(count, 50002)
            write_markdown(document, meta, output)
            output.seek(-100, io.SEEK_END)
            self.assertTrue(output.read().endswith(
                b"A50001=50001\n```\n\n## Sheet Totals\n\n```tsv\nA1==Records!A50001\n```\n"))
