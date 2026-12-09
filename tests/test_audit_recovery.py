"""PowerPoint alternate-content layouts used for native Office equations."""
import unittest

from lxml import etree
from pptx import Presentation
from pptx.util import Inches

from converter import convert
from test_formats import office_bytes


DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
DRAWING_2010 = "http://schemas.microsoft.com/office/drawing/2010/main"
MATH = "http://schemas.openxmlformats.org/officeDocument/2006/math"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


class SlideEquationRecovery(unittest.TestCase):
    def test_slide_without_extracted_content_retains_position_and_visibility(self):
        deck = Presentation()
        deck.slides.add_slide(deck.slide_layouts[6])._element.set("show", "0")
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_textbox(0, 0, Inches(2), Inches(1)).text = "Second slide"
        doc = convert("slides.pptx", office_bytes(deck), preview=False)
        self.assertEqual([(e["slide"], e["text"]) for e in doc["elements"]], [(1, ""), (2, "Second slide")])
        self.assertEqual(doc["elements"][0]["slide_status"], "no_extracted_content")
        self.assertTrue(doc["elements"][0]["slide_hidden"])

    def test_equation_in_hidden_slide_alternate_content(self):
        for wrap_shape in (True, False):
            with self.subTest(wrap_shape=wrap_shape):
                deck = Presentation()
                slide = deck.slides.add_slide(deck.slide_layouts[6])
                slide._element.set("show", "0")
                shape = slide.shapes.add_textbox(0, 0, Inches(2), Inches(1))
                shape.name = "Equation"
                paragraph = shape.text_frame.paragraphs[0]._p
                expression = etree.SubElement(paragraph, f"{{{DRAWING_2010}}}m")
                equation = etree.SubElement(expression, f"{{{MATH}}}oMath")
                for symbol in ("𝜕", "x"):
                    run = etree.SubElement(equation, f"{{{MATH}}}r")
                    etree.SubElement(run, f"{{{MATH}}}t").text = symbol
                chosen = shape._element if wrap_shape else expression
                wrapper = etree.Element(f"{{{MC}}}AlternateContent", nsmap={"a14": DRAWING_2010})
                chosen.getparent().replace(chosen, wrapper)
                etree.SubElement(wrapper, f"{{{MC}}}Choice", Requires="a14").append(chosen)
                fallback = etree.SubElement(wrapper, f"{{{MC}}}Fallback")
                if wrap_shape:
                    preview = slide.shapes.add_textbox(0, 0, Inches(2), Inches(1))
                    preview.text = "fallback"
                    fallback.append(preview._element)
                else:
                    preview = etree.SubElement(fallback, f"{{{DRAWING}}}r")
                    etree.SubElement(preview, f"{{{DRAWING}}}t").text = "fallback"

                doc = convert("formula.pptx", office_bytes(deck), preview=False)
                self.assertEqual(doc["status"], "complete")
                self.assertEqual([e["text"] for e in doc["elements"]], ["𝜕x"])
                output = doc["elements"][0]
                self.assertEqual((output["slide"], output["shape"], output["slide_hidden"]), (1, "Equation", True))
                self.assertTrue(all(run["role"] == "math" for run in output["runs"]))
