import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from aidocprep.parsers.graph import slide_supplements
from aidocprep.parsers.textual import html_elements


class LegacySlideTests(unittest.TestCase):
    def test_only_the_native_chart_preview_is_suppressed(self):
        records = [
            {"X-TIKA:embedded_depth": 1, "Content-Type": "image/png", "X-TIKA:digest:SHA256": "image",
             "X-TIKA:embedded_resource_path": "/preview", "X-TIKA:content": "<p>Visible label</p>"},
            {"X-TIKA:embedded_depth": 1, "Content-Type": "application/vnd.ms-excel",
             "X-TIKA:digest:SHA256": "chart", "X-TIKA:embedded_resource_path": "/chart"},
            {"X-TIKA:embedded_depth": 1, "Content-Type": "application/vnd.ms-excel",
             "X-TIKA:digest:SHA256": "other", "X-TIKA:embedded_resource_path": "/other"},
        ]
        media = [
            {"slide": 1, "part": "object_preview", "object_id": 1, "image_digest": "image"},
            {"slide": 1, "part": "chart_series", "object_id": 1, "workbook_digest": "chart"},
            {"slide": 1, "shape_id": 2, "image_digest": "image"},
            {"slide": 2, "part": "object_preview", "object_id": 1, "image_digest": "image"},
        ]
        slides, used = slide_supplements(media, records)
        self.assertEqual(used, {"/preview", "/chart"})
        self.assertEqual(slides[1][0], {"slide": 1, "part": "chart_series", "object_id": 1})
        self.assertEqual((slides[1][1]["text"], slides[1][1]["shape_id"]), ("Visible label", 2))
        self.assertEqual(slides[2][0]["text"], "Visible label")

    def test_wrapped_token_requires_unique_native_alignment(self):
        layout = {1: {"title": "", "tables": [], "wrapped": [["Line AB-", "17"]]}}
        pair = "<p>Line <b>AB-</b></p><p>17</p>"
        def extract(markup):
            body = f'<div class="slide"><div class="slide-content">{markup}</div></div>'
            return list(html_elements(body, "ppt", slide_layout=layout))
        merged, = extract(pair)
        self.assertEqual(merged["text"], "Line AB-\n17")
        self.assertIn({"text": "AB-", "marks": ["bold"]}, merged["runs"])
        self.assertEqual(len(extract(pair + pair)), 4)
        layout[1]["wrapped"] = []
        self.assertEqual(len(extract(pair)), 2)

    def test_native_comment_requires_matching_rendered_author_and_text(self):
        markup = ('<div class="slide"><div class="slide-comments"><p class="slide-comment">'
                  '<b>Ali (A) - </b>One\r\n\r\nTwo</p></div></div>')
        comment = {"author": "Ali", "initials": "A", "text": "One\r\n\r\nTwo"}
        layout = {1: {"comments": [comment]}}
        element, = html_elements(markup, "ppt", slide_layout=layout)
        self.assertEqual(element, {"type": "comment", "part": "comment", "slide": 1,
                                   "author": "Ali", "text": "One\n\nTwo"})
        comment["author"] = "Sam"
        fallback, = html_elements(markup, "ppt", slide_layout=layout)
        self.assertEqual(fallback["text"], "Ali (A) - One Two")
        self.assertNotIn("author", fallback)

    def test_positions_count_primary_content_on_owning_slide(self):
        with patch.object(sys, "path", [str(Path(__file__).parent / "parity"), *sys.path]):
            from fixtures import Case
            from holdouts import anchor_check
        anchors = [{"text": "Opening", "owner": {"slide": 2, "type": "heading"}, "position": 0},
                   {"text": "Closing", "owner": {"slide": 2}, "position": -1}]
        case = Case("PPT-193", b"", "heldout-anchors", {"anchors": anchors})
        elements = [
            {"slide": 1, "type": "paragraph", "text": "Earlier"},
            {"slide": 2, "type": "paragraph", "text": "Master", "part": "slide_master"},
            {"slide": 2, "type": "paragraph", "text": "Opening", "slide_role": "title"},
            {"slide": 2, "type": "paragraph", "text": "Closing"},
            {"slide": 2, "type": "speaker_notes", "text": "Note", "part": "speaker_notes"},
        ]
        self.assertTrue(all(anchor_check(case, elements, False).values()))
        misplaced = {"slide": 2, "type": "table", "part": "chart_series", "text": "Chart"}
        self.assertFalse(all(anchor_check(case, [misplaced, *elements], False).values()))
        self.assertFalse(all(anchor_check(case, [*elements, misplaced], False).values()))
        elements[2].pop("slide_role")
        self.assertFalse(all(anchor_check(case, elements, False).values()))
