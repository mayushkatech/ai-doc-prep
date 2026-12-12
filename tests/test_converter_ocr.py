import io
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from pptx import Presentation
from reportlab.lib.utils import ImageReader

from converter import ParseError, create_converter
from test_formats import image_bytes, office_bytes, package, pdf_bytes, scan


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
        with patch("parsers.visual.ocr", side_effect=AssertionError("unexpected Tesseract")), \
             patch("parsers.photo_ocr.photo_elements", side_effect=AssertionError("unexpected photo reader")):
            result = reader.convert("nested.zip", archive)
        factory.assert_called_once_with()
        self.assertEqual(result["status"], "complete", result["warnings"])
        blocks = [el for el in result["elements"] if el.get("method") == "ocr"]
        self.assertEqual([(e["text"], e["source_path"]) for e in blocks],
                         [("custom", ["mixed.pdf"]), ("custom", ["mixed.pdf"]), ("custom", ["picture.pptx"])])
        self.assertEqual(blocks[0]["ocr_confidence"], 87)
        for v, expected in zip(blocks[0]["bbox"], (25, 265, 355, 330)):
            self.assertAlmostEqual(v, expected, delta=1)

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

    def test_restricted_tika_stops_before_launch(self):
        old = (Path(__file__).parent / "fixtures" / "tika" / "testWORD.doc").read_bytes()
        for reader in (create_converter("doc"), create_converter(ocr="off"), create_converter(ocr=provider("x"))):
            with patch("subprocess.run", side_effect=AssertionError("unexpected Java invocation")):
                with self.assertRaises(ParseError) as caught:
                    reader.convert("old.doc", old)
            self.assertEqual(caught.exception.code, "unsupported")
