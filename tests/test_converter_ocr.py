import base64
import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw
from pptx import Presentation
from reportlab.lib.utils import ImageReader
from test_formats import image_bytes, office_bytes, package, pdf_bytes, scan

from converter import ParseError, create_converter


def provider(text):
    def recognize(image):
        w, h = image.size
        yield {"text": text, "bbox": (0, 0, w, h), "confidence": 87}
    return Mock(return_value=recognize)


def slide_with(picture):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.shapes.add_picture(io.BytesIO(picture), 0, 0)
    return office_bytes(deck)


class OCRPolicyTests(unittest.TestCase):
    def test_provider_in_pdf_and_slide_in_archive(self):
        factory = provider("custom")
        reader = create_converter(["txt", "zip", "pdf", "pptx"], ocr=factory, preview=False)
        reader.convert("x.txt", b"native text")
        reader.convert("native.pdf", pdf_bytes(lambda c: c.drawString(20, 450, "Native")))
        factory.assert_not_called()

        def draw(c):
            c.drawString(20, 450, "Native")
            c.drawImage(ImageReader(scan()), 25, 170, width=330, height=65)
            c.showPage()
            c.drawImage(ImageReader(scan()), 25, 170, width=330, height=65)

        archive = package({"mixed.pdf": pdf_bytes(draw), "picture.pptx": slide_with(image_bytes("PNG"))})
        with patch("aidocprep.parsers.visual.ocr", side_effect=AssertionError("unexpected Tesseract")), \
             patch("aidocprep.parsers.photo_ocr.photo_elements", side_effect=AssertionError("unexpected photo reader")):
            result = reader.convert("nested.zip", archive)
        factory.assert_called_once_with()
        self.assertEqual(result["status"], "complete", result["warnings"])
        blocks = [el for el in result["elements"] if el.get("method") == "ocr"]
        self.assertEqual([(e["text"], e["source_path"]) for e in blocks],
                         [("custom", ["mixed.pdf"]), ("custom", ["mixed.pdf"]), ("custom", ["picture.pptx"])])
        self.assertEqual(blocks[0]["ocr_confidence"], 87)
        for v, expected in zip(blocks[0]["bbox"], (25, 265, 355, 330)):
            self.assertAlmostEqual(v, expected, delta=1)

    def test_custom_boxes_on_cropped_scan_and_mixed_page(self):
        image = Image.new("RGB", (100, 100), "white")
        ImageDraw.Draw(image).rectangle((10, 15, 49, 54), fill="black")

        def draw(c):
            c.setCropBox((50, 80, 350, 380))
            for mixed in (False, True):
                if mixed:
                    c.drawString(70, 350, "Native")
                c.drawImage(ImageReader(image), 110, 140, width=100, height=100)
                c.showPage()

        def recognize(bitmap):
            ink = bitmap.convert("L").point(lambda gray: 255 if gray < 128 else 0)
            return [{"text": "ink", "bbox": ink.getbbox()}]

        doc = create_converter("pdf", ocr=lambda: recognize).convert("cropped.pdf", pdf_bytes(draw))
        blocks = [e for e in doc["elements"] if e["text"] == "ink"]
        self.assertEqual([e["page"] for e in blocks], [1, 2])
        for block in blocks:
            for value, expected in zip(block["bbox"], (120, 275, 160, 315)):
                self.assertAlmostEqual(value, expected, delta=1)

    def test_off_propagates_to_open_document_and_slides(self):
        image = image_bytes("PNG")
        content = """<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
          xmlns:d="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:x="http://www.w3.org/1999/xlink">
          <office:body><office:presentation><d:page><d:frame><d:image x:href="Pictures/i.png"/>
          </d:frame></d:page></office:presentation></office:body></office:document-content>"""
        odp = package({"mimetype": "application/vnd.oasis.opendocument.presentation",
                       "content.xml": content, "Pictures/i.png": image})
        for name, payload in (("i.odp", odp), ("i.pptx", slide_with(image))):
            with self.subTest(name=name):
                doc = create_converter(ocr="off").convert(name, payload)
                self.assertEqual(doc["status"], "partial")
                self.assertTrue(any("disabled" in w for w in doc["warnings"]))
                doc = create_converter(ocr=provider("from image")).convert(name, payload)
                self.assertTrue(any(e["text"] == "from image" for e in doc["elements"]))

    def test_concurrent_providers_and_new_instance_per_document(self):
        image = image_bytes("PNG")
        factories = [provider("red"), provider("blue")]
        readers = [create_converter("png", ocr=factory) for factory in factories]
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(reader.convert, "i.png", image) for reader in readers * 2]
        self.assertEqual([f.result()["elements"][0]["text"] for f in futures], ["red", "blue"] * 2)
        for factory in factories:
            self.assertEqual(factory.call_count, 2)
        self.assertEqual(futures[0].result()["parser"], "custom-ocr")

    def test_vector_only_page_uses_selected_recognizer(self):
        data = pdf_bytes(lambda c: c.rect(50, 75, 20, 40, fill=True))
        factory = provider("vector lettering")
        result = create_converter("pdf", ocr=factory).convert("vector.pdf", data)
        factory.assert_called_once_with()
        self.assertEqual(result["elements"][0]["text"], "vector lettering")
        result = create_converter("pdf", ocr="off").convert("vector.pdf", data)
        self.assertTrue(any("disabled" in w for w in result["warnings"]))

    def test_visible_vector_with_raster_outside_crop(self):
        def draw(c):
            c.setCropBox((50, 80, 350, 380))
            c.rect(200, 200, 80, 30, fill=True)
            c.drawImage(ImageReader(scan()), 2, 4, width=30, height=30)

        data = pdf_bytes(draw)
        custom = create_converter("pdf", ocr=provider("visible vector")).convert("crop.pdf", data)
        self.assertEqual(custom["elements"][0]["text"], "visible vector")
        with patch("aidocprep.parsers.visual.image_page", return_value=[
            {"type": "paragraph", "text": "auto vector", "bbox": (10, 10, 45, 20)}
        ]):
            auto = create_converter("pdf").convert("crop.pdf", data)
        self.assertEqual(auto["elements"][0]["text"], "auto vector")

    def test_notebook_keeps_native_alternative_to_disabled_picture(self):
        bundle = {"image/png": base64.b64encode(image_bytes("PNG")).decode(), "text/plain": "native answer"}
        cell = {"cell_type": "code", "source": "plot()", "outputs": [{"output_type": "display_data", "data": bundle}]}
        data = json.dumps({"nbformat": 4, "cells": [cell]}).encode()
        doc = create_converter(ocr="off").convert("output.ipynb", data)
        self.assertIn("native answer", [e["text"] for e in doc["elements"]])
        self.assertTrue(any("disabled" in w for w in doc["warnings"]))

    def test_stream_serializes_provider_numbers(self):
        def recognize(image):
            return [{"text": "caption", "bbox": (Fraction(1, 3), 1, 4, 4), "confidence": Fraction(175, 2)}]
        stream = io.BytesIO()
        create_converter("png", ocr=lambda: recognize).write_document("scan.png", image_bytes("PNG"), stream)
        el, = json.loads(stream.getvalue())["elements"]
        self.assertAlmostEqual(el["bbox"][0], 1 / 3)
        self.assertEqual(el["ocr_confidence"], 87.5)

    def test_provider_review_uses_exact_block_and_unrounded_score(self):
        def recognize(image):
            yield {"text": "unclear total", "bbox": (0, 0, 4, 4), "confidence": 59.99}
            yield {"text": "boundary", "bbox": (5, 0, 9, 4), "confidence": 60}
            yield {"text": "unscored", "bbox": (0, 5, 9, 9)}

        result = create_converter("png", ocr=lambda: recognize).convert("scan.png", image_bytes("PNG"))
        weak, boundary, unscored = result["elements"]
        self.assertEqual(weak["ocr_review"], [dict(text="unclear total", bbox=weak["bbox"], confidence=59.99)])
        self.assertNotIn("ocr_review", boundary)
        self.assertNotIn("ocr_review", unscored)
        self.assertTrue(any("ocr_review" in warning for warning in result["warnings"]))

    def test_provider_requires_numeric_confidence_within_bounds(self):
        for score in (True, -1, 101, float("nan"), float("inf")):
            with self.subTest(score=score), self.assertRaises(ParseError) as caught:
                def recognize(image):
                    yield {"text": "test", "bbox": (0, 0, 4, 4), "confidence": score}
                create_converter("png", ocr=lambda: recognize).convert("scan.png", image_bytes("PNG"))
            self.assertEqual(caught.exception.code, "provider")

    def test_restricted_tika_stops_before_launch(self):
        old = (Path(__file__).parent / "fixtures" / "tika" / "testWORD.doc").read_bytes()
        for reader in (create_converter("doc"), create_converter(ocr="off"), create_converter(ocr=provider("x"))):
            with (
                patch("subprocess.run", side_effect=AssertionError("unexpected Java invocation")),
                self.assertRaises(ParseError) as caught,
            ):
                reader.convert("old.doc", old)
            self.assertEqual(caught.exception.code, "unsupported")
