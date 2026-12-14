import io
import shutil
import unittest

from PIL import Image, ImageDraw, ImageFont
from reportlab.graphics.barcode.code128 import Code128
from reportlab.lib.utils import ImageReader
from test_formats import pdf_bytes

from converter import convert
from aidocprep.parsers.pdf_ocr import (
    grid_element,
    raster_grids,
    reread_identifier,
    reread_mask,
    resolve_glyphs,
    valid_gstin,
)
from aidocprep.parsers.scan_layout import field_interiors, ordered_boxes, unrotate
from aidocprep.parsers.visual import enhance_faint_lines, native_line_covers


def jpeg(image):
    data = io.BytesIO()
    image.save(data, "JPEG", quality=90)
    return ImageReader(io.BytesIO(data.getvalue()))


def branded_pdf(brand, title, ref, url, color):
    def draw(canvas):
        banner = Image.new("RGB", (940, 104), "white")
        brush = ImageDraw.Draw(banner)
        brush.text((15, 16), brand, font=ImageFont.load_default(40), fill=color)
        # A smaller diamond can be segmented as a comma at its left tip by Tesseract 5.3.
        brush.polygon([(252, 52), (276, 28), (300, 52), (276, 76)], fill=color)
        brush.text((555, 26), title, font=ImageFont.load_default(30), fill="black")
        canvas.drawImage(jpeg(banner), 8, 430, width=380, height=42)
        for i, value in enumerate(("Reference", ref, "12050", "60320", "ORDER", "TOTAL")):
            font = ImageFont.load_default(36)
            strip = Image.new("L", (int(font.getlength(value))+14, 50), 255)
            ImageDraw.Draw(strip).text((6, 1), value, font=font, fill=0)
            canvas.drawImage(ImageReader(strip), 20, 380-25*i, strip.width/4, strip.height/4)
        footer = Image.new("RGB", (960, 88), "white")
        brush = ImageDraw.Draw(footer)
        font = ImageFont.load_default(17)
        for x, lines in [(12, ("Contact our office", url)),
                         (470, ("Please examine your copy.", "Keep this record for your files."))]:
            for i, line in enumerate(lines):
                brush.text((x, 10+25*i), line, font=font, fill="black")
        canvas.drawImage(jpeg(footer), 8, 15, 380, 35)
    return pdf_bytes(draw)


def layered_statement(mask, ref, tax_id, footer):
    def draw(canvas):
        bg = Image.new("RGB", (1600,2000), "white")
        brush = ImageDraw.Draw(bg)
        brush.rectangle((24,1940,1576,1984), fill="#252525")
        brush.text((120,1944), footer, fill="white", font=ImageFont.load_default(26))
        canvas.drawImage(jpeg(bg),0,0,400,500)
        font = ImageFont.load_default(30)

        def stencil(text, x, y, gray=0):
            glyphs = Image.new("1",(round(font.getlength(text))+8,42))
            ImageDraw.Draw(glyphs).text((3,2),text,font=font,fill=1)
            w,h = glyphs.size
            canvas.saveState()
            canvas.setFillGray(gray)
            canvas.transform(w/4,0,0,h/4,x,y)
            canvas._code.append(f"BI /W {w} /H {h} /BPC 1 /IM true /D [1 0] /F /AHx ID "
                                + glyphs.tobytes().hex() + "> EI")
            canvas.restoreState()
            return x+w/4

        stencil("Account",20,460)
        stencil(mask,20,442)
        stencil("Payment reference",20,420)
        stencil(ref,20,405)
        end = stencil("GSTN: "+tax_id[0],20,382)
        stencil(tax_id[1:],end,382)
        code = Code128(ref)
        code.validate()
        code.encode()
        pattern = code.decompose()
        widths = [(ord(symbol.lower())-ord("a")+1)*4 for symbol in pattern]
        bars = Image.new("L",(sum(widths),50),255)
        brush = ImageDraw.Draw(bars)
        x = 0
        for symbol,width in zip(pattern,widths):
            if symbol.isupper():
                brush.rectangle((x,0,x+width-1,49),fill=0)
            x += width
        canvas.drawImage(ImageReader(bars),20,355,bars.width/4,bars.height/4)
        stencil("Please retain your copy.",20,12,.34)
    return pdf_bytes(draw)


class RasterDocumentOCR(unittest.TestCase):
    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is required for raster OCR")
    def test_cropped_scan_exports_only_visible_table_words_at_their_page_positions(self):
        bitmap = Image.new("RGB", (800, 1000), "white")
        brush = ImageDraw.Draw(bitmap)
        font = ImageFont.load_default(29)
        for y, row in [(305, ("HIDDEN", "ALPHA", "BRAVO")), (405, ("OMITTED", "DELTA", "ECHO"))]:
            for x, word in zip((48, 324, 561), row):
                brush.text((x, y), word, "black", font=font)

        def draw(canvas, raster):
            canvas.drawImage(raster, 0, 0, 400, 500)
            canvas.setCropBox((140, 250, 390, 375))
            canvas.setStrokeGray(.80)
            canvas.setLineWidth(.3)
            for x in (12, 140, 260, 386):
                canvas.line(x, 260, x, 360)
            for y in (260, 310, 360):
                canvas.line(12, y, 386, y)

        for encoding, raster in [("JPEG", jpeg(bitmap)), ("lossless", ImageReader(bitmap))]:
            with self.subTest(encoding=encoding):
                doc = convert("scan.pdf", pdf_bytes(lambda canvas: draw(canvas, raster)))
                self.assertEqual(doc["status"], "complete", doc["warnings"])
                self.assertEqual([e["type"] for e in doc["elements"]], ["table"])
                table = doc["elements"][0]
                self.assertEqual(table["rows"], [["ALPHA", "BRAVO"], ["DELTA", "ECHO"]])
                self.assertEqual(tuple(table["bbox"]), (140, 140, 386, 240))
                self.assertEqual(table["column_edges"], [140, 260, 386])
                for (x0, y0, x1, y1), top in zip(table["row_bboxes"], (140, 190), strict=True):
                    self.assertTrue(140 <= x0 < 260 < x1 <= 386)
                    self.assertTrue(top <= y0 < y1 <= top + 50)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is required for raster OCR")
    def test_bilevel_scan_keeps_only_printed_colons(self):
        font = ImageFont.load_default(size=42)
        for expected in ("PAYMENT RECORDED", "PAYMENT: RECORDED"):
            with self.subTest(expected=expected):
                image = Image.new("L", (617, 172), 248)
                ImageDraw.Draw(image).text((34, 54), expected, font=font, fill=16)
                data = io.BytesIO()
                image.convert("1").save(data, "PNG")
                elements = convert("receipt.png", data.getvalue())["elements"]
                self.assertEqual([element["text"] for element in elements], [expected])

    def test_column_order_restarts_after_a_spanning_line(self):
        heading = [(50,0,160,18)]
        upper = [(10,30,60,45),(110,30,175,45)]
        lower = [(10,53,58,68),(110,53,170,68)]
        footer = [(10,90,170,104)]
        self.assertEqual(list(ordered_boxes([heading,upper,lower,footer])),
                         [*heading,upper[0],lower[0],upper[1],lower[1],*footer])

    def test_field_outline_removal_preserves_contents_and_open_shapes(self):
        image = Image.new("L",(200,65),255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((10,10,82,52),outline=85,width=2)
        draw.text((22,22),"W8",fill=0)
        draw.line([(121,11),(121,50),(180,50)],fill=55,width=2)
        mask = image.point(lambda v:255 if v<208 else 0)
        clean = field_interiors(image,mask)
        self.assertEqual(clean.getpixel((10,10)),255)
        for box in [(18,18,77,48),(90,0,200,65)]:
            self.assertEqual(clean.crop(box).tobytes(),image.crop(box).tobytes())

    def test_restored_deskew_box_contains_original_marker(self):
        source = Image.new("L",(215,105))
        ImageDraw.Draw(source).rectangle((23,27,55,42),fill=255)
        rotated = source.rotate(4,Image.Resampling.NEAREST,expand=True)
        a,b,c,d = unrotate(rotated.getbbox(),4,source,rotated)
        self.assertLessEqual(a,24)
        self.assertLessEqual(b,28)
        self.assertGreaterEqual(c,54)
        self.assertGreaterEqual(d,41)

    def test_faint_ink_enhancement_preserves_neighboring_ink_and_photos(self):
        page = Image.new("RGB", (120, 60), "white")
        pen = ImageDraw.Draw(page)
        pen.rectangle((10, 8, 24, 15), fill=(173, 173, 173))
        pen.rectangle((10, 23, 24, 30), fill=(46, 46, 46))
        pen.rectangle((0, 45, 98, 55), fill=(180, 200, 175))
        result = enhance_faint_lines(page)
        self.assertEqual(result.getpixel((12, 10)), (0, 0, 0))
        self.assertEqual(result.crop((0, 17, 120, 60)).tobytes(), page.crop((0, 17, 120, 60)).tobytes())

    def test_native_line_deduplication_uses_position_and_confidence(self):
        line = [((10, 10, 100, 30), "Account 219", False)]
        word = {"text": "Account 219", "bbox": (12, 11, 99, 28), "ocr_confidence": 94}
        self.assertTrue(native_line_covers(word, line))
        self.assertFalse(native_line_covers(dict(word, bbox=(12, 41, 99, 58)), line))
        self.assertFalse(native_line_covers(dict(word, text="Branch 814"), line))
        self.assertTrue(native_line_covers(dict(word, text="Aeeounnt219", ocr_confidence=32), line))

    @unittest.skipUnless(shutil.which("tesseract"), "Requires local OCR")
    def test_independent_layered_statements(self):
        for mask,ref,prefix,footer in [
            ("52XX XXXX XXXX 7048","RF270483","19AACCD1234A1Z","Cedar Finance Limited. All rights reserved."),
            ("61XX XXXX XXXX 5627","TX584736","24AAACF8765A2Z","North Coast Services. Keep this notice.")]:
            with self.subTest(ref=ref):
                tax_id = next(prefix+digit for digit in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ" if valid_gstin(prefix+digit))
                result = convert("upload",layered_statement(mask,ref,tax_id,footer))
                self.assertEqual(result["status"],"complete")
                text = "\n".join(e["text"] for e in result["elements"])
                for expected in (mask,ref,tax_id,footer,"Please retain your copy."):
                    self.assertIn(expected,text)
                self.assertEqual(text.count(footer),1)
                self.assertEqual([(e["text"],e["barcode_format"]) for e in result["elements"] if e["type"]=="barcode"],
                                 [(ref,"Code128")])

    def test_mask_reread_preserves_visible_digits(self):
        crop = Image.new("L",(100,25),255)
        source = "52XX XXXXK XXXX 7008"
        self.assertEqual(reread_mask(source,crop,lambda *_:"52XX XXXX XXXX 7088"),source)

    def test_scanned_column_rules_preserve_empty_dates_and_credit_suffix(self):
        im = Image.new("L", (600, 800), 255)
        pen = ImageDraw.Draw(im)
        for x in (18, 75, 350, 460):
            pen.line((x, 201, x, 532), fill=32, width=1)
        pen.rectangle((464, 202, 575, 531), fill=20)
        grid, = raster_grids(im, (0,0,600,800))
        def token(text, x, y):
            return {"text": text, "bbox": (x, y, x+18, y+7), "confidence": 91}
        content = [token("Date", 23, 206), token("Details", 92, 206), token("Amount", 380, 206),
                   token("Balance", 92, 225), token("22.00", 380, 225),
                   token("05JAN", 23, 244), token("Refund", 92, 244), token("4.00", 380, 244), token("CR", 404, 244)]
        result = grid_element(content, grid, grid.bbox, "p1-t1")
        self.assertEqual(result["rows"], [["Date","Details","Amount"], ["","Balance","22.00"], ["05JAN","Refund","4.00 CR"]])
        self.assertEqual(result["column_edges"], [18,75,350,460])

    @unittest.skipUnless(shutil.which("tesseract"), "Requires local OCR")
    def test_independent_invoice_and_dispatch_documents(self):
        for brand, title, ref, url, color in [
            ("ALDER", "Invoice", "RF020347", "www.alder.example", "#164caa"),
            ("NORTH", "Dispatch", "BOX0732", "www.north.example", "#167230"),
        ]:
            with self.subTest(title=title):
                result = convert("upload", branded_pdf(brand, title, ref, url, color))
                self.assertEqual(result["status"], "complete")
                elements = result["elements"]
                self.assertEqual(elements[0]["text"].split(), [brand, title])
                self.assertIn(ref, "\n".join(e["text"] for e in elements))
                self.assertEqual(elements[-1]["text"].splitlines(), [
                    "Contact our office", url, "Please examine your copy.", "Keep this record for your files."])

    def test_matching_digit_keeps_distinct_letter_shape(self):
        evidence = [({"text": "10", "confidence": 96}, [("one", "1"), ("oval", "0")]),
                    ({"text": "20", "confidence": 93}, [("two", "2"), ("oval", "0")]),
                    ({"text": "O3O", "confidence": 58}, [("circle","O"), ("three","3"), ("oval","O")])]
        self.assertEqual(list(resolve_glyphs(evidence))[-1]["text"], "O30")
        # Conflicting clean exemplars must also leave the original character intact.
        evidence.insert(0, ({"text":"ON", "confidence":97}, [("oval","O"), ("en","N")]))
        evidence[-1][0]["text"] = "O3O"
        self.assertEqual(list(resolve_glyphs(evidence))[-1]["text"], "O3O")

    def test_checksum_cannot_supply_an_unread_character(self):
        printed = "27AAACT2786P1ZX"
        image = Image.new("L", (180, 36), "white")
        self.assertEqual(reread_identifier(printed, image, lambda *_: printed), printed)
