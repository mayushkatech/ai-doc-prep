"""Only raster-backed readings can satisfy required OCR fields in mixed PDFs."""
import io
import json
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader

from aidocprep import OCRField, create_converter
from aidocprep.parsers.field_recognition import MAX_CROPS
from test_formats import pdf_bytes


def mixed_page(canvas):
    canvas.setFont("Helvetica", 16)
    canvas.drawString(75, 450, "Ref: AB12")
    image = Image.new("RGB", (240, 100), "white")
    ImageDraw.Draw(image).rectangle((10, 70, 30, 90), fill="black")
    canvas.drawImage(ImageReader(image), 50, 250, width=240, height=100)
    canvas.drawString(75, 320, "Ref: XY34")  # Painted over the first image.
    canvas.drawImage(ImageReader(image), 100, 50, width=240, height=100)
    canvas.rect(30, 180, 20, 20, fill=1)  # Outside both images.


def ink(image):
    return image.convert("L").point(lambda gray: 255 if gray < 128 else 0)


class MixedPDFFieldTests(unittest.TestCase):
    def test_empty_mixed_pdf_provider_preserves_required_field_shortfall(self):
        def draw(canvas):
            mixed_page(canvas)
            canvas.showPage()
            canvas.drawString(25, 400, "Native only")

        data = pdf_bytes(draw)
        provider = Mock(return_value=[])
        rule = OCRField(label="Ref", pattern="AA99", min_occurrences=1)
        reader = create_converter(ocr=lambda: provider, ocr_fields=[rule], preview=False)
        output = io.BytesIO()
        with patch("aidocprep.parsers.visual.ocr") as native:
            doc = reader.convert("mixed.pdf", data)
            reader.write_document("mixed.pdf", data, output)
        native.assert_not_called()
        self.assertTrue(provider.called)
        self.assertEqual(json.loads(output.getvalue()), json.loads(json.dumps(doc)))
        self.assertEqual(doc["status"], "partial")
        element, = [e for e in doc["elements"] if e.get("ocr_field_checks")]
        self.assertEqual((element["page"], element["type"]), (1, "image"))
        check, = element["ocr_field_checks"]
        self.assertEqual((check["located"], check["missing"], check["unresolved"]), (0, 1, 1))
        self.assertEqual(element["ocr_review"][0]["field_issue"], "insufficient_occurrences")
        self.assertIn("Native only", [e["text"] for e in doc["elements"]])

    def test_mixed_pdf_retry_excludes_native_labels_and_retains_raster_ink(self):
        retry_ink = []
        primary_ink = []

        def recognize(crop, report):
            rect = ink(crop).getbbox()
            primary_ink.append(rect)
            return [dict(type="paragraph", text="Appendix", bbox=rect)]

        def retry(image, options):
            retry_ink.append(ink(image))
            return "level\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext"

        rules = [OCRField(label=label, pattern="AA99", min_occurrences=1) for label in ("Ref", "ID")]
        with patch("aidocprep.parsers.visual.image_page", side_effect=recognize), \
             patch("aidocprep.parsers.visual.ocr", side_effect=retry) as native:
            doc = create_converter(ocr_fields=rules).convert("mixed.pdf", pdf_bytes(mixed_page))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(native.call_count, 1)
        self.assertEqual(native.call_args.args[1], ("--psm", "6", "tsv"))
        self.assertTrue(primary_ink)
        # In both crops only the lower-left rectangle remains.
        self.assertTrue(all(x1 < 100 and y0 > 120 for _, y0, x1, _ in primary_ink))
        mask, = retry_ink
        scale = mask.width / 400
        for x, y in ((70, 230), (120, 430)):
            self.assertTrue(mask.getpixel((round(x*scale), round(y*scale))))
            mask.paste(0, tuple(round(v*scale) for v in (x-15, y-15, x+15, y+15)))
        self.assertIsNone(mask.getbbox())
        self.assertEqual([e["text"] for e in doc["elements"] if "method" not in e],
                         ["Ref: AB12", "Ref: XY34"])
        checks, = [e["ocr_field_checks"] for e in doc["elements"] if "ocr_field_checks" in e]
        self.assertEqual([c["missing"] for c in checks], [1, 1])

    def test_mixed_pdf_suggestion_budget_is_shared_across_regions(self):
        count = MAX_CROPS // 2 + 1
        readings = [dict(type="paragraph", text="0021", bbox=(10, i*20, 60, i*20+15))
                    for i in range(count)]
        rule = OCRField(pattern="AA99", min_occurrences=2*count, suggest=True)
        with patch("aidocprep.parsers.visual.image_page", return_value=readings), \
             patch("aidocprep.parsers.field_recognition.alternatives", return_value=[]) as models:
            doc = create_converter(ocr_fields=[rule]).convert("mixed.pdf", pdf_bytes(mixed_page))
        self.assertEqual(models.call_count, MAX_CROPS)
        check, = [c for e in doc["elements"] for c in e.get("ocr_field_checks", [])]
        self.assertEqual(check["located"], 2*count)
        self.assertEqual(check["readings"][-1]["suggestion_status"], "limit")
