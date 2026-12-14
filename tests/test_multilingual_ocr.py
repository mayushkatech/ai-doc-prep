import io
import os
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont, features
from reportlab.lib.utils import ImageReader
from test_formats import pdf_bytes

from converter import convert
from aidocprep.parsers.common import ParseError, Report
from aidocprep.parsers.ocr_language import (
    choose_reader, identifier_conflicts, language_data, merge_readings, recheck_identifiers, words,
)
from aidocprep.parsers.pdf_ocr import RasterGrid, grid_element, review_fields
from aidocprep.parsers.printed_text import verified_line
from aidocprep.parsers.scan_layout import separated_layout
from aidocprep.parsers.visual import image_page, region_elements


def multilingual_fonts():
    font_dir = os.environ.get("AIDOCPREP_TEST_FONTS")
    if not font_dir:
        try:
            font = ImageFont.truetype("Nirmala.ttc", 44)
            return font, font, font
        except OSError:
            pass
    folder = Path(font_dir or ".")
    return (ImageFont.truetype(folder / "NotoSansTamil-Regular.ttf", 44),
            ImageFont.truetype(folder / "NotoSansDevanagari-Regular.ttf", 44),
            ImageFont.load_default(size=44))


class MultilingualOCR(unittest.TestCase):
    def test_repeated_digit_shapes_need_unambiguous_ink(self):
        box = (0, 0, 100, 30)
        tokens = [("1010", box, 96.0, ())]
        for widths, expected in (((3, 19, 10, 16), {box}), ((9, 16, 10, 16), set()),
                                 ((9, 16, 10), set()), ((9, 16, 10, 16, 6), set())):
            with self.subTest(widths=widths):
                image = Image.new("L", (100, 30), 255)
                draw = ImageDraw.Draw(image)
                for x, width in zip(range(0, 100, 20), widths):
                    draw.rectangle((x, 3, x + width - 1, 26), fill=0)
                with patch("aidocprep.parsers.ocr_language.words", return_value=[]):
                    self.assertEqual(identifier_conflicts(image, None, tokens), expected)

    def test_ambiguous_identifier_marks_conflict_without_rewriting_text_or_score(self):
        image = Image.new("L", (120, 70), 255)
        box = (16, 21, 81, 45)
        for guess, alternate in (("oon", "0011"), ("A0l7", "A017"), ("10I3", "1OI3")):
            primary = [(guess, box, 81.559731, ("1", "1"))]
            other = [(alternate, (14, 14, 79, 38), 58, ("1", "1"))]
            with self.subTest(guess=guess), \
                    patch("aidocprep.parsers.ocr_language.layout_words", return_value=(primary, set())), \
                    patch("aidocprep.parsers.ocr_language.words", return_value=other) as read:
                block, = image_page(image, Report(), reader=lambda *_: "")
                self.assertEqual(read.call_args.args[-1], 8)
                self.assertEqual(block["text"], guess)
                self.assertEqual(block["ocr_review"], [
                    dict(text=guess, bbox=box, reason="conflicting_readings", confidence=81.559731,
                         alternative=alternate),
                ])

    def test_identifier_review_needs_a_credible_letter_digit_disagreement(self):
        image = Image.new("L", (120, 70), 255)
        box = (16, 21, 81, 45)
        token = ("book", box, 84, ())
        for other in ([], [token, token], [("BOOK", box, 90, ())], [("b00k", box, 20, ())],
                      [("look", box, 85, ())], [("9012", box, 88, ())], [("book.", box, 90, ())]):
            with self.subTest(other=other), patch("aidocprep.parsers.ocr_language.words", return_value=other):
                self.assertEqual(identifier_conflicts(image, None, [token]), set())
        with patch("aidocprep.parsers.ocr_language.words", side_effect=ParseError("limit", "Timeout")) as read:
            self.assertEqual(identifier_conflicts(image, None, [token, token]), set())
            read.assert_called_once()

    def test_identifier_review_limits_extra_ocr_calls(self):
        image = Image.new("L", (120, 70), 255)
        box = (8, 0, 100, 18)
        ignored = [("total", box, 80, ()), ("O1I1", box, 95, ()), ("IO11", box, 34, ()),
                   ("12.00", box, 75, ()), ("IO11", box, 85, ())]
        with patch("aidocprep.parsers.ocr_language.words", return_value=[]) as read:
            self.assertEqual(identifier_conflicts(image, None, ignored[:-1]), set())
            self.assertEqual(identifier_conflicts(image, None, ignored, {box}), set())
            read.assert_not_called()
            tokens = [("IO11", (8, top, 100, top+18), 85, ()) for top in (0, 20, 40)]
            self.assertEqual(identifier_conflicts(image, None, tokens), set())
            self.assertEqual(read.call_count, 2)

    def test_recheck_identifier_needs_ink_and_two_consistent_readings(self):
        image = Image.new("L", (240, 100), 255)
        draw = ImageDraw.Draw(image)
        for x in range(10, 150, 20):
            draw.rectangle((x, 20, x + 12, 79), fill=0)
        box = (10, 20, 170, 80)
        token = ("AC-/7402", box, 55, (1, 1))
        good = [("AC-7402", box, 91, (1, 1))]
        with patch("aidocprep.parsers.ocr_language.words", return_value=good) as reader:
            changed, revisions = recheck_identifiers(image, None, [token], set())
            self.assertEqual(reader.call_count, 2)
            self.assertEqual(changed, [("AC-7402", *token[1:])])
            self.assertEqual(revisions, {box})
        for second in ([], good * 2, [("AC/7402", box, 94, ())], [("AC-7402", box, 57, ())],
                       [("AC-7407", box, 99, ())], ParseError("ocr_failed", "Reread failed")):
            with patch("aidocprep.parsers.ocr_language.words", side_effect=[good, second]):
                self.assertEqual(recheck_identifiers(image, None, [token], set()), ([token], set()))
        with patch("aidocprep.parsers.ocr_language.words", side_effect=AssertionError):
            for ignored in (("-13.21", box, 20, ()), ("AC-/7402", box, 97, ())):
                self.assertEqual(recheck_identifiers(image, None, [ignored], set()), ([ignored], set()))
            self.assertEqual(recheck_identifiers(image, None, [token], {box}), ([token], set()))
            # The second separator is actually visible, even with low confidence.
            draw.rectangle((150, 20, 162, 79), fill=0)
            self.assertEqual(recheck_identifiers(image, None, [token], set()), ([token], set()))

    def test_rechecked_identifier_keeps_its_original_review_box(self):
        image = Image.new("L", (240, 100), 255)
        rect = (10, 20, 170, 80)
        for x in range(10, 150, 20):
            ImageDraw.Draw(image).rectangle((x, 20, x + 12, 79), fill=0)
        readings = [("AC-/7402", rect, 55, (1, 1))]
        with patch("aidocprep.parsers.ocr_language.layout_words", return_value=(readings, set())), \
                patch("aidocprep.parsers.ocr_language.words", return_value=[("AC-7402", rect, 98, ())]):
            block, = image_page(image, Report(), reader=lambda *_: "")
        self.assertEqual(block["text"], "AC-7402")
        self.assertEqual(block["ocr_review"], [dict(text="AC-7402", bbox=rect, reason="revised_reading")])

    def test_ocr_removes_only_the_non_joiner_after_a_final_tamil_pulli(self):
        samples = ["தமிழ்\u200c", "க்\u200cக", "क्\u200c", "தமிழ்\u200d"]
        tsv = "level\tleft\ttop\twidth\theight\tconf\ttext\tblock_num\tpar_num\n" + "".join(
            f"5\t0\t0\t30\t15\t90\t{text}\t1\t1\n" for text in samples)
        result = list(words(None, lambda *_: tsv, 7))
        self.assertEqual([w[0] for w in result], ["தமிழ்", *samples[1:]])
        native = convert("words.txt", " ".join(samples).encode())
        self.assertEqual(native["elements"][0]["text"], " ".join(samples))

    def test_conflicting_prices_retain_signs_and_separators(self):
        box = (20, 30, 77, 53)
        for first, second in [("-1.01", "1.01"), ("+1.01", "1.01"), ("1.01", "101"),
                              ("25.000", "25,000"), ("−١٫٢", "١٫٢"), ("١٫٢", "١٢"),
                              ("(32.09)", "32.09"), ("$19.99", "€19.99"), ("₹40", "40"),
                              ("5%", "5"), ("9‰", "9%"), ("١٥٪", "١٥")]:
            with self.subTest(first=first, second=second):
                primary = [(first, box, 87, ())]
                conflicts = set()
                merge_readings(primary, [(second, box, 90, ())], conflicts)
                self.assertEqual(conflicts, {0})
                self.assertEqual(primary[0][0], first)

    def test_cosmetic_punctuation_does_not_trigger_conflict(self):
        box = (20, 30, 77, 53)
        conflicts = set()
        merge_readings([("Total:", box, 87, ())], [("TOTAL", box, 90, ())], conflicts)
        self.assertFalse(conflicts)

    def test_ruled_table_preserves_reviews_and_owns_a_boundary_word_once(self):
        image = Image.new("L", (220, 120), 255)
        draw = ImageDraw.Draw(image)
        for x in (10, 110, 210):
            draw.line((x, 10, x, 110), 0)
        for y in (10, 60, 110):
            draw.line((10, y, 210, y), 0)
        tokens = [("Ref", (20, 15, 73, 44), 60, ()), ("Value", (112, 15, 155, 44), 59, ()),
                  ("REF-001", (20, 73, 77, 101), 89, ()), ("-0.51", (100, 70, 120, 100), 95, ())]
        with patch("aidocprep.parsers.ocr_language.layout_words", return_value=(tokens, {tokens[3][1]})), \
                patch("aidocprep.parsers.visual.without_zero_width_colons", return_value=(tokens, {tokens[2][1]})):
            result, = image_page(image, Report(), reader=lambda *_: "")
        self.assertEqual(result["rows"], [["Ref", "Value"], ["REF-001", "-0.51"]])
        self.assertEqual(result["column_edges"], [10, 110, 210])
        self.assertEqual(result["row_bboxes"], [(10, 10, 210, 60), (10, 60, 210, 111)])
        self.assertEqual(result["cell_ocr_confidence"], [[60, 59], [None, 95]])
        self.assertEqual(result["ocr_review"], [
            dict(text="Value", bbox=tokens[1][1], confidence=59, row=0, column=1),
            dict(text="REF-001", bbox=tokens[2][1], reason="revised_reading", row=1, column=0),
            dict(text="-0.51", bbox=tokens[3][1], confidence=95, reason="conflicting_readings", row=1, column=1),
        ])

    def test_reused_raster_table_geometry_tracks_each_pdf_placement(self):
        rendered = SimpleNamespace(original=Image.new("RGB", (480, 160), "white"),
                                   bbox=(30, 90, 270, 170), scale=2)
        grid = dict(type="table", text="A\nB", rows=[["A"], ["B"]], bbox=(10, 10, 210, 110),
                    row_bboxes=[(10, 10, 210, 60), (10, 60, 210, 110)], column_edges=[10, 210],
                    ocr_review=[dict(text="B", bbox=(20, 70, 40, 90), row=1, column=0, confidence=34)])
        cache = {}
        with patch("aidocprep.parsers.visual.rotated_raster_table", return_value=grid) as read:
            for x in (30, 150):
                result, = region_elements(rendered, (x, 100, x+110, 160), cache, Report())
                self.assertEqual(result["bbox"], (x+5, 105, x+105, 155))
                self.assertEqual(result["row_bboxes"][1], (x+5, 130, x+105, 155))
                self.assertEqual(result["column_edges"], [x+5, x+105])
                self.assertEqual(result["ocr_review"][0]["bbox"], (x+10, 135, x+20, 145))
        read.assert_called_once()
        self.assertEqual(grid["column_edges"], [10, 210])

    def test_adjacent_revisions_and_conflict_keep_individual_boxes_in_pdf_cell(self):
        readings = [
            dict(text="Due", bbox=(12, 15, 50, 35), confidence=91, reason="conflicting_readings"),
            dict(text="51", bbox=(62, 15, 97, 35), confidence=76),
            dict(text="51", bbox=(102, 15, 137, 35), confidence=59),
        ]
        strip = dict(text="Due .51 -.51", word_readings=readings, confidence=59, bbox=(12, 15, 137, 35))
        grid = RasterGrid((0, 0, 150, 40), [(0, 0, 150, 40)])
        result = grid_element([strip], grid, grid.bbox, "t1")
        self.assertEqual(result["cell_ocr_confidence"], [[None]])
        self.assertEqual(result["ocr_review"], [
            dict(readings[0], row=0, column=0),
            dict(text=".51", bbox=readings[1]["bbox"], reason="revised_reading", row=0, column=0),
            dict(text="-.51", bbox=readings[2]["bbox"], reason="revised_reading", row=0, column=0),
        ])

    def test_different_confident_spellings_at_the_same_position_need_review(self):
        box = (10,10,51,28)
        words = [("படி", box, 82, ("1","1"))]
        conflicts = set()
        merge_readings(words, [("பனி",box,84,("2","2"))], conflicts)
        self.assertEqual(conflicts, {0})
        self.assertEqual(words[0][0], "படி")

    def test_uncertain_word_survives_grouping_in_a_table(self):
        tokens = [{"text":"clear", "confidence":96, "bbox":(0,0,20,10)},
                  {"text":"सभी", "confidence":34, "bbox":(40,0,60,10)}]
        grid = RasterGrid((0,0,80,15), [(0,0,40,15), (40,0,80,15)])
        result = grid_element(tokens, grid, grid.bbox, "t1")
        self.assertEqual(result["rows"], [["clear","सभी"]])
        self.assertEqual(result["ocr_review"], [dict(tokens[1], row=0, column=1)])

    def test_word_confidence_after_strip_correction(self):
        word = {"text":"code", "bbox":(1,2,15,11), "confidence":95}
        uncertain = {"text":"7X", "bbox":(17,2,30,11), "confidence":40}
        strip = {"text":"code 7X", "bbox":(1,2,30,11), "word_readings":[word, uncertain]}
        self.assertEqual(review_fields([strip])["ocr_review"], [uncertain])
        strip["text"] = "code 7K"
        self.assertEqual(review_fields([strip])["ocr_review"], [
            {"text":"7K", "bbox":uncertain["bbox"], "reason":"revised_reading"}])

    def test_missing_models_are_reported(self):
        report = Report()
        with patch("aidocprep.parsers.ocr_language.language_data", return_value=((), ())):
            reader = lambda *_: ""
            self.assertIs(choose_reader(Image.new("L",(40,30)), reader, report), reader)
        self.assertIn("setup_ocr.py", report.warnings[0])

    def test_mixed_pdf_review_boxes_follow_the_image_position(self):
        image = Image.new("RGB",(160,40),"white")
        ImageDraw.Draw(image).text((4,5),"embedded words", fill="black")
        def draw(c):
            for x in (20, 92):
                c.drawString(10,450,"Digital heading")
                c.drawImage(ImageReader(image), x,200,width=160,height=40)
                c.showPage()
        block = {"type":"paragraph", "text":"clear faint", "bbox":(0,0,90,24), "ocr_confidence":85,
                 "ocr_review":[{"text":"faint","bbox":(50,1,90,23),"confidence":38}]}
        with patch("aidocprep.parsers.visual.image_page", return_value=[block]):
            doc = convert("mixed.pdf",pdf_bytes(draw),preview=False)
        marked = [e for e in doc["elements"] if e.get("ocr_review")]
        self.assertEqual([e["page"] for e in marked], [1,2])
        x1, x2 = [e["ocr_review"][0]["bbox"][0] for e in marked]
        self.assertAlmostEqual(x2-x1, 72, delta=.5)
        self.assertTrue(any("ocr_review" in msg for msg in doc["warnings"]))

    @unittest.skipUnless(shutil.which("tesseract") and features.check_feature("raqm"), "requires local OCR and complex text shaping")
    def test_mixed_language_image_and_pdf(self):
        if len(language_data()[0]) != 2:
            self.skipTest("install Tamil and Hindi OCR models")
        try:
            tamil, hindi, english = multilingual_fonts()
        except OSError:
            self.skipTest("requires Nirmala UI or the Noto Sans Tamil and Devanagari fonts")
        img = Image.new("RGB",(900,290),"white")
        draw = ImageDraw.Draw(img)
        lines = [("தமிழ் மொழி தகவல்", tamil), ("भारत सरकार विभाग", hindi), ("English sample", english)]
        for y, (line, font) in enumerate(lines):
            draw.text((30,15+82*y), line, font=font, fill="black")
        png = io.BytesIO()
        img.save(png,"PNG")
        pdf = pdf_bytes(lambda c:c.drawImage(ImageReader(img), 8, 250, width=385, height=124))
        for name, payload in [("sample.png",png.getvalue()),("sample.pdf",pdf)]:
            with self.subTest(name=name):
                doc = convert(name, payload, preview=False)
                text = " ".join(e["text"] for e in doc["elements"])
                for anchor in ["தமிழ்", "தகவல்", "भारत", "सरकार", "English", "sample"]:
                    self.assertIn(anchor, text)


class PrintedNumbers(unittest.TestCase):
    def printed_line(self, image, top, label, printed, observed):
        font = ImageFont.load_default(size=38)
        ImageDraw.Draw(image).text((18, top), f"{label} {printed}", font=font, fill=0)
        split = round(18 + font.getlength(label + " "))
        box = image.crop((0, top, image.width, top + 56)).point(lambda v: 255 if v < 208 else 0).getbbox()
        left, y, right, bottom = box
        return [(label, (left, top+y, split-3, top+bottom), 96, ("1", "1")),
                (observed, (split, top+y, right, top+bottom), 59, ("1", "1"))]

    def test_numeric_revisions_follow_the_ink_in_both_directions(self):
        pairs = [("Dispatch", "BOX-001I5", "BOX-00115"), ("Total", "-105.00", "10500"),
                 ("Jumlah", "25.000", "25000"), ("Total", "10.500", "105.00")]
        for label, a, b in pairs:
            for printed, observed in ((a, b), (b, a)):
                with self.subTest(printed=printed, observed=observed):
                    image = Image.new("L", (580, 84), 255)
                    line = self.printed_line(image, 10, label, printed, observed)
                    tokens = [{"text": s, "bbox": box} for s, box, _, _ in line]
                    self.assertEqual(verified_line(image, (0, 0, *image.size), tokens), f"{label} {printed}")
                    image.paste(255, line[1][1])
                    self.assertIsNone(verified_line(image, (0, 0, *image.size), tokens))

    def test_repeated_corrected_ids_remain_at_their_own_positions(self):
        image = Image.new("L", (580, 215), 255)
        top = self.printed_line(image, 10, "Dispatch", "BOX-001I5", "BOX-00115")
        middle = self.printed_line(image, 74, "Total", "-105.00", "10500")
        bottom = self.printed_line(image, 138, "Dispatch", "BOX-001I5", "BOX-00115")
        with patch("aidocprep.parsers.scan_layout.words", return_value=top + middle + bottom):
            paragraph, = separated_layout(image, None)
        self.assertEqual(paragraph["text"], "Dispatch BOX-001I5 Total -105.00 Dispatch BOX-001I5")
        self.assertEqual(paragraph["ocr_review"], [
            dict(text="BOX-001I5", bbox=top[1][1], reason="revised_reading"),
            dict(text="-105.00", bbox=middle[1][1], reason="revised_reading"),
            dict(text="BOX-001I5", bbox=bottom[1][1], reason="revised_reading"),
        ])


class PhotographicPrintTests(unittest.TestCase):
    def test_receipt_initial_reread_requires_visible_ink_and_retains_punctuation(self):
        from unittest.mock import patch

        from aidocprep.parsers.receipt_initials import _WORD, _reread

        text = "ubur Polos + Telur"
        first = _WORD.match(text)
        crop = Image.new("L", (120, 24), 255)
        with patch("aidocprep.parsers.receipt_initials._read_line", side_effect=[
                ["Bubur", "Polos", "Telur"], ["Bubur", "Polos", "Telur"], ["Ubur", "Polos", "Telur"]]):
            self.assertEqual(_reread(text, first, crop, 8, {"polos", "telur"}, None), "Bubur Polos + Telur")
        with patch("aidocprep.parsers.receipt_initials._read_line", return_value=["Bubur", "Polos", "Telur"]):
            self.assertEqual(_reread(text, first, crop, 8, {"polos", "telur"}, None), text)
        with patch("aidocprep.parsers.receipt_initials._read_line", side_effect=[
                ["Bubur", "Polos", "Telur"], ["Bubur", "Palas", "Telur"]]):
            self.assertEqual(_reread(text, first, crop, 8, {"polos", "telur"}, None), text)

    def test_midline_marker_and_decimal_point(self):
        from PIL import Image, ImageDraw

        from aidocprep.parsers.photo_detail import separate_number_marker

        quad = [(0,0), (78,0), (78,39), (0,39)]
        for y, expected in [(17, ". 125"), (28, ".125")]:
            with self.subTest(y=y):
                image = Image.new("L", (79,40), 255)
                ink = ImageDraw.Draw(image)
                ink.rectangle((5,y,9,y+4), fill=0)
                for x in (22,41,60):
                    ink.rectangle((x,8,x+8,31), fill=0)
                self.assertEqual(separate_number_marker(image, ".125", quad), expected)

    def test_receipt_amount_spacing_preserves_non_amount_fields(self):
        from types import SimpleNamespace

        import numpy as np

        from aidocprep.parsers.receipt_ocr import refine_receipt

        texts = ("12,000", "23,000", "Change:60,000", "Time:12:30", "Order:1024")
        quad = np.array([[10, 10], [80, 10], [80, 40], [10, 40]])
        output = SimpleNamespace(txts=texts, boxes=[quad] * len(texts), scores=[.99] * len(texts))
        image = Image.new("L", (100, 60), 255)

        lines, revisions = refine_receipt(image, output, None, lambda: None, None)

        self.assertEqual([line[0] for line in lines], ["12,000", "23,000", "Change: 60,000", "Time:12:30", "Order:1024"])
        self.assertEqual(revisions, set())

    def test_receipt_item_reread_preserves_quantity_and_rejects_ties(self):
        from unittest.mock import patch

        import numpy as np

        from aidocprep.parsers.receipt_ocr import _ITEM, _item_text

        text = "2 NANGO DRINK"
        quad = np.zeros((4, 2))
        crop = np.zeros((32, 200), dtype=np.uint8)
        readings = ("2 MANGO DRINK", "2 MANGO DRINK", "7 MANGO DRINK", "2 NANGO DRINK")
        tied = ("2 MANGO DRINK", "2 MANGO DRINK", "2 VANGO DRINK", "2 VANGO DRINK", "7 MANGO DRINK")
        with patch("aidocprep.parsers.receipt_ocr._crop", return_value=crop):
            for views, expected in ((readings, "2 MANGO DRINK"), (tied, text)):
                with self.subTest(readings=views), patch("aidocprep.parsers.receipt_ocr._tesseract", side_effect=views):
                    self.assertEqual(_item_text(text, _ITEM.match(text), [crop] * 4, quad, None), expected)

    def test_unit_price_repair_requires_matching_arithmetic_and_visual_evidence(self):
        from unittest.mock import patch

        import numpy as np

        from aidocprep.parsers.receipt_prices import discounted_unit_prices

        rows = [("1X", "3000"), ("RICE CAKE", "8,000"), ("DISC ITEM", "-40.000%"), ("AMOUNT", "-3,200")]
        variants = (
            (rows, True, {1: "8000"}),
            (rows, False, {}),
            ([*rows[:3], ("AMOUNT", "-3,100")], True, {}),
            ([*rows[:3], ("AMOUNT", "-3.200")], True, {}),
            ([("1X", "03000"), *rows[1:]], True, {}),
            ([("2X", "3000"), *rows[1:]], True, {}),
            ([*rows[:2], ("SALES TAX", "-40.000%"), rows[-1]], True, {}),
            ([*rows[:3], ("AMOUNT", "3,200")], True, {}),
        )
        for printed, visible, expected in variants:
            with self.subTest(rows=printed, visible=visible):
                lines = []
                for index, pair in enumerate(printed):
                    top = index * 25
                    for left, text in zip((10, 130), pair, strict=True):
                        quad = np.array([[left, top], [left+45, top], [left+45, top+21], [left, top+21]])
                        lines.append((text, quad, .99))
                with patch("aidocprep.parsers.receipt_prices._matches_visible_digit", return_value=visible):
                    self.assertEqual(discounted_unit_prices(None, lines), expected)
