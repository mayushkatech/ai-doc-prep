import unittest

from bs4 import BeautifulSoup
from test_formats import pdf_bytes

from converter import create_converter


ROWS = [["Product", "Qty", "Amount"], ["Pens", "3", "30.00"],
        ["Ruler", "", "10.00"], ["Box", "1", "2.00"]]


def draw_rows(c, rows=ROWS, *, top=430, step=25):
    for i, row in enumerate(rows):
        for x, text in zip((35, 180, 290), row, strict=True):
            if text:
                c.drawString(x, top - step * i, text)


class NativePDFLayout(unittest.TestCase):
    def read(self, draw):
        result = create_converter("pdf", ocr="off").convert("layout.pdf", pdf_bytes(draw))
        self.assertEqual(result["status"], "complete", result["warnings"])
        html = BeautifulSoup(result["document_html"], "html.parser")
        self.assertEqual([[cell.get_text() for cell in row.find_all(["th", "td"])]
                          for row in html.find_all("tr")],
                         [row for el in result["elements"] for row in el.get("rows", [])])
        return result["elements"]

    def test_borderless_cells_and_coordinates(self):
        item, = self.read(draw_rows)
        self.assertEqual((item["type"], item["page"], item["table_ref"]), ("table", 1, "p1-t1"))
        self.assertEqual(item["rows"], ROWS)
        self.assertEqual(item["text"], "\n".join(" | ".join(row) for row in ROWS))
        self.assertEqual(tuple(map(round, item["bbox"])), (35, 60, 331, 147))
        self.assertEqual([round(box[1]) for box in item["row_bboxes"]], [60, 85, 110, 135])

    def test_centered_headings_stay_with_right_aligned_amounts(self):
        rows = [["Product", "Quantity", "Amount"], ["Pens", "3", "30.00"],
                ["Ruler", "12", "2.00"], ["Pencil", "6", "6.00"]]

        def draw(c):
            c.drawString(35, 450, rows[0][0])
            c.drawCentredString(190, 450, rows[0][1])
            c.drawCentredString(298, 450, rows[0][2])
            for i, (product, qty, amount) in enumerate(rows[1:], 1):
                y = 450 - 20 * i
                c.drawString(35, y, product)
                c.drawRightString(200, y, qty)
                c.drawRightString(310, y, amount)

        item, = self.read(draw)
        self.assertEqual(item["rows"], rows)
        self.assertEqual([round(box[1]) for box in item["row_bboxes"]], [40, 60, 80, 100])
        self.assertEqual(len(item["column_edges"]), 4)

    def test_headings_outside_column_spans_do_not_join_table(self):
        def draw(c):
            c.drawString(35, 455, "Region")
            c.drawString(115, 455, "North")
            c.drawString(240, 455, "Office")
            draw_rows(c)

        items = self.read(draw)
        self.assertEqual([item["rows"] for item in items if item["type"] == "table"], [ROWS])
        self.assertEqual([item["text"] for item in items if item["type"] == "paragraph"],
                         ["Region", "North", "Office"])

    def test_coincidental_left_alignment_does_not_cut_off_shorter_amounts(self):
        def draw(c):
            c.drawString(35, 450, "Product")
            c.drawCentredString(295, 450, "Amount")
            for y, name, amount in ((430, "Pens", "30.00"), (410, "Ruler", "2.00"), (390, "Pencil", "6.00")):
                c.drawString(35, y, name)
                c.drawRightString(305, y, amount)

        item, = self.read(draw)
        self.assertEqual(item["rows"], [["Product", "Amount"], ["Pens", "30.00"],
                                        ["Ruler", "2.00"], ["Pencil", "6.00"]])

    def test_close_baselines_repeated_values_and_clipped_text(self):
        rows = [ROWS[0], ["Blue pens", "02", "-3.00"], ["", "02", "-3.00"], ["Pencil", "3", ""]]

        def draw(c):
            c.drawString(35, 465, "Invoice")
            c.saveState()
            clip = c.beginPath()
            clip.rect(10, 360, 380, 90)
            c.clipPath(clip, stroke=0, fill=0)
            c.drawString(35, 344, "Hidden row")
            draw_rows(c, rows, step=15)
            c.restoreState()
            c.drawString(35, 325, "Receipt")

        start, item, end = self.read(draw)
        self.assertEqual((start["text"], item["rows"], end["text"]), ("Invoice", rows, "Receipt"))

    def test_reading_order_restarts_at_spanning_heading(self):
        for spacing in (15, 25):
            def draw(c):
                for x, side in ((230, "Right"), (20, "Left")):
                    for y, section in ((450, "top"), (300, "bottom")):
                        for i in range(3):
                            c.drawString(x, y - spacing * i, f"{side} {section} {i}")
                c.drawCentredString(200, 350, "READ THIS BEFORE THE NEXT SECTION")

            with self.subTest(spacing=spacing):
                elements = self.read(draw)
                self.assertEqual({el["type"] for el in elements}, {"paragraph"})
                self.assertEqual([line for el in elements for line in el["text"].splitlines()],
                                 [*(f"{side} top {i}" for side in ("Left", "Right") for i in range(3)),
                                  "READ THIS BEFORE THE NEXT SECTION",
                                  *(f"{side} bottom {i}" for side in ("Left", "Right") for i in range(3))])

    def test_ambiguous_rows_remain_paragraphs(self):
        for rows in (ROWS[:2], [["Left text", "Middle note", "Final line"]] * 4,
                     [["The text is ordinary prose.", "", str(i)] for i in range(4)],
                     [["Part", "Qty", "Cost"], ["A", "", "1"], ["B", "", "2"]]):
            with self.subTest(rows=rows):
                items = self.read(lambda c: draw_rows(c, rows))
                self.assertEqual({item["type"] for item in items}, {"paragraph"})
                self.assertCountEqual([line for item in items for line in item["text"].splitlines()],
                                      [text for row in rows for text in row if text])

    def test_paragraph_gaps_do_not_restart_columns(self):
        left = ["First, preheat the oven", "and grease the pan.",
                "Second, beat the eggs", "and stir in the sugar."]
        right = ["Third, add the flour", "and mix until smooth.",
                 "Fourth, bake until golden", "and serve warm."]
        heading = "READ THIS BEFORE THE NEXT SECTION"

        def draw(c):
            for top in (450, 310):
                for x, column in ((20, left), (230, right)):
                    for offset, text in zip((0, 15, 45, 60), column, strict=True):
                        c.drawString(x, top - offset, text)
            c.drawCentredString(200, 350, heading)

        items = self.read(draw)
        self.assertEqual({item["type"] for item in items}, {"paragraph"})
        self.assertEqual([line for item in items for line in item["text"].splitlines()],
                         [*left, *right, heading, *left, *right])

    def test_three_columns_across_paragraph_gaps_and_sparse_lines(self):
        def draw(c):
            for x, side in ((285, "R"), (150, "M"), (20, "L")):
                for i, y in enumerate((450, 435, 405, 390, 375, 360)):
                    if i != 4 or side == "M":
                        c.drawString(x, y, f"{side}{i}")
            c.drawString(20, 330, "READ THE WHOLE SECTION BEFORE CONTINUING")
            for x, side in ((285, "R"), (150, "M"), (20, "L")):
                for i, y in enumerate((300, 285)):
                    c.drawString(x, y, f"{side}{i}")

        items = self.read(draw)
        self.assertEqual({item["type"] for item in items}, {"paragraph"})
        self.assertEqual([line for item in items for line in item["text"].splitlines()],
                         ["L0", "L1", "L2", "L3", "L5", "M0", "M1", "M2", "M3", "M4", "M5",
                          "R0", "R1", "R2", "R3", "R5", "READ THE WHOLE SECTION BEFORE CONTINUING",
                          "L0", "L1", "M0", "M1", "R0", "R1"])

    def test_adjacent_table_with_same_margins_stays_separate_from_prose(self):
        rows = [["Stock", "Quantity"], ["Pens", "3"], ["Ruler", "2"]]

        def draw(c):
            for x, side in ((20, "L"), (230, "R")):
                for i, y in enumerate((450, 435, 405, 390, 285, 270, 240, 225)):
                    c.drawString(x, y, f"{side}{i}")
            for i, row in enumerate(rows):
                for x, text in zip((20, 230), row, strict=True):
                    c.drawString(x, 360 - 20 * i, text)

        items = self.read(draw)
        self.assertEqual([line for item in items for line in item["text"].splitlines()],
                         ["L0", "L1", "L2", "L3", "R0", "R1", "R2", "R3",
                          "Stock | Quantity", "Pens | 3", "Ruler | 2",
                          "L4", "L5", "L6", "L7", "R4", "R5", "R6", "R7"])
        self.assertEqual([item["rows"] for item in items if item["type"] == "table"], [rows])

    def test_ruled_grid_breaks_prose_across_a_short_gap(self):
        def draw(c):
            for x, side in ((20, "L"), (230, "R")):
                for i, y in enumerate((450, 435, 393, 378)):
                    c.drawString(x, y, f"{side}{i}")
            for x in (20, 200, 360):
                c.line(x, 404, x, 430)
            for y in (404, 417, 430):
                c.line(20, y, 360, y)
            c.setFont("Helvetica", 8)
            c.drawString(30, 420, "A")
            c.drawString(210, 407, "B")

        self.assertEqual([line for item in self.read(draw) for line in item["text"].splitlines()],
                         ["L0", "L1", "R0", "R1", "A | ", " | B", "L2", "L3", "R2", "R3"])

    def test_uneven_prose_keeps_column_order(self):
        def draw(c):
            for x, side, ys in ((230, "R", (450, 425, 400, 375)), (20, "L", (450, 425, 410, 385))):
                for i, y in enumerate(ys):
                    c.drawString(x, y, f"{side}{i}")
            c.drawCentredString(200, 350, "READ THIS BEFORE THE NEXT SECTION")

        self.assertEqual([line for item in self.read(draw) for line in item["text"].splitlines()],
                         ["L0", "L1", "L2", "L3", "R0", "R1", "R2", "R3",
                          "READ THIS BEFORE THE NEXT SECTION"])

    def test_ruled_grid_takes_precedence_and_refs_follow_page_order(self):
        def draw(c):
            draw_rows(c)
            for x in (20, 150, 260, 380):
                c.line(x, 100, x, 200)
            for y in (100, 125, 150, 175, 200):
                c.line(20, y, 380, y)
            draw_rows(c, top=185)

        inferred, ruled = self.read(draw)
        self.assertEqual([item["rows"] for item in (inferred, ruled)], [ROWS, ROWS])
        self.assertEqual([inferred["table_ref"], ruled["table_ref"]], ["p1-t1", "p1-t2"])
        self.assertEqual(tuple(ruled["bbox"]), (20, 300, 380, 400))

    def test_ruled_grid_claims_only_glyphs_inside_edge(self):
        def draw(c):
            for x in (20, 150, 260):
                c.line(x, 100, x, 160)
            for y in (100, 130, 160):
                c.line(20, y, 260, y)
            c.setFont("Courier", 10)
            c.drawString(242, 140, "ABCD")
            c.drawString(254, 110, "WXYZ")

        grid, top, bottom = self.read(draw)
        self.assertEqual(grid["rows"], [["", "ABC"], ["", "W"]])
        self.assertEqual((top["text"], bottom["text"]), ("D", "XYZ"))
        self.assertEqual((top["bbox"][0], bottom["bbox"][0]), (260, 260))

    def test_free_text_in_unruled_corner_of_grid_survives(self):
        def draw(c):
            for x in (20, 150):
                c.line(x, 100, x, 160)
            c.line(260, 130, 260, 160)
            c.line(20, 100, 150, 100)
            for y in (130, 160):
                c.line(20, y, 260, y)
            c.drawString(30, 140, "A")
            c.drawString(160, 140, "B")
            c.drawString(30, 110, "C")
            c.drawString(160, 110, "Outside")

        grid, free = self.read(draw)
        self.assertEqual(grid["rows"], [["A", "B"], ["C", ""]])
        self.assertEqual(free["text"], "Outside")

    def test_crop_through_column_excludes_only_hidden_glyphs(self):
        def draw(c):
            c.setCropBox((10, 330, 308, 450))
            c.setFont("Courier", 10)
            draw_rows(c, [["Stock", "Qty", "Ref"], ["Pens", "01", "123456"],
                          ["Ruler", "02", "789ABC"]])

        item, = self.read(draw)
        self.assertEqual(item["rows"], [["Stock", "Qty", "Ref"], ["Pens", "01", "123"],
                                        ["Ruler", "02", "789"]])
        self.assertEqual(item["bbox"][2], 308)

    def test_cropped_borderless_table_uses_media_coordinates(self):
        def draw(c):
            c.setCropBox((10, 330, 365, 450))
            c.drawString(35, 460, "Off crop")
            draw_rows(c)
            c.drawString(35, 300, "Off crop")

        item, = self.read(draw)
        self.assertEqual(item["rows"], ROWS)
        self.assertEqual(tuple(map(round, item["bbox"])), (35, 60, 331, 147))

    def test_continuation_requires_adjacent_page_and_repeated_header(self):
        def draw(c):
            draw_rows(c, top=110)
            c.showPage()
            draw_rows(c)
            draw_rows(c, top=110)
            c.showPage()
            draw_rows(c, [["Stock", "Units", "Cost"], *ROWS[1:]])

        first, next_page, bottom, different = self.read(draw)
        self.assertEqual((next_page["page"], next_page["possible_continuation_of"]),
                         (2, first["table_ref"]))
        self.assertNotIn("possible_continuation_of", bottom)
        self.assertNotIn("possible_continuation_of", different)
