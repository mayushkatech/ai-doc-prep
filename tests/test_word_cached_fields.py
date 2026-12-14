"""Regression for binary Word links wrapping cached page fields."""
import unittest

from aidocprep.parsers.legacy_word import attach_stories


class WordCachedFieldTests(unittest.TestCase):
    def test_nested_page_result_retains_heading_order_and_link_runs(self):
        text = '\x13 TOC \x14\x13HYPERLINK \\l "target"\x14Topic\t\x13 PAGEREF target \\h \x1412\x15\x15\r'
        stories = {"paragraphs":[{"text":text, "start":0, "end":len(text)},
                                 {"text":"\x15\r", "start":len(text), "end":len(text)+2}],
                   "footnote":[], "endnote":[]}
        elements = [{"type":"paragraph", "text":"12Topic",
                     "runs":[{"text":"1"}, {"text":"2T","marks":["underline"]},
                             {"text":"opic","href":"target"}]}]
        repaired, = attach_stories(elements, stories)
        self.assertEqual(repaired["text"], "Topic\t12")
        self.assertEqual(repaired["runs"], [{"text":"T","marks":["underline"]},{"text":"opic","href":"target"},
                                             {"text":"\t"},{"text":"1"},{"text":"2","marks":["underline"]}])

    def test_literal_reversed_label_keeps_its_order(self):
        field = '\x13HYPERLINK \\l "t"\x14Topic\t\x13 PAGEREF t \x141\x15\x15\r'
        stories = {"paragraphs":[{"text":field,"start":0,"end":len(field)},
                                 {"text":"1Topic\r","start":len(field),"end":len(field)+7}],
                   "footnote":[], "endnote":[]}
        elements = [{"type":"paragraph","text":t} for t in ["Topic\t1","1Topic"]]
        self.assertEqual(list(attach_stories(elements,stories))[1]["text"], "1Topic")
