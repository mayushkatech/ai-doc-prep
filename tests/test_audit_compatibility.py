"""Compatibility regressions from the first three Docker audit rounds."""
import io
import shutil
import struct
import unittest
from zipfile import ZipFile

from lxml import etree
from openpyxl import Workbook
from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Inches

from converter import convert
from setup_tika import JAR
from test_formats import image_bytes, office_bytes, package, scan


DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
DIAGRAM = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
JAVA_READER = JAR.is_file() and shutil.which("java")


def smartart_deck():
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    frame = slide.shapes.add_table(1, 1, 0, 0, Inches(3), Inches(2))
    frame.name = "Review workflow"
    graphic = frame._element.find(".//{*}graphicData")
    graphic.remove(graphic[0])
    graphic.set("uri", DIAGRAM)
    etree.SubElement(graphic, f"{{{DIAGRAM}}}relIds", {f"{{{REL}}}dm": "rIdDiagram"})
    with ZipFile(io.BytesIO(office_bytes(deck))) as z:
        parts = {path: z.read(path) for path in z.namelist()}
    rel_path = "ppt/slides/_rels/slide1.xml.rels"
    rels = etree.fromstring(parts[rel_path])
    etree.SubElement(rels, rels[0].tag, Id="rIdDiagram", Type=RT.DIAGRAM_DATA, Target="../diagrams/data1.xml")
    parts[rel_path] = etree.tostring(rels)
    types = etree.fromstring(parts["[Content_Types].xml"])
    etree.SubElement(types, etree.QName(etree.QName(types).namespace, "Override"),
                     PartName="/ppt/diagrams/data1.xml",
                     ContentType="application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml")
    parts["[Content_Types].xml"] = etree.tostring(types)
    model = etree.Element(f"{{{DIAGRAM}}}dataModel")
    points = etree.SubElement(model, f"{{{DIAGRAM}}}ptLst")
    for ident, lines in [("node-A", ["Intake", "Triage"]), ("node-B", ["Approve"])]:
        point = etree.SubElement(points, f"{{{DIAGRAM}}}pt", modelId=ident)
        text = etree.SubElement(point, f"{{{DIAGRAM}}}t")
        for line in lines:
            paragraph = etree.SubElement(text, f"{{{DRAWING}}}p")
            run = etree.SubElement(paragraph, f"{{{DRAWING}}}r")
            etree.SubElement(run, f"{{{DRAWING}}}t").text = line
    parts["ppt/diagrams/data1.xml"] = etree.tostring(model)
    return package(parts)


def bitmap_metafile():
    # EMR_HEADER, a single SRCCOPY EMR_STRETCHDIBITS, and EMR_EOF. The only
    # text is painted into the bitmap, as in the embedded drawing in round 2.
    image = scan("PAID IN FULL")
    width, height = image.size
    bmp = image_bytes("BMP", image)
    pixel_offset = struct.unpack_from("<I", bmp, 10)[0]
    info, pixels = bmp[14:pixel_offset], bmp[pixel_offset:]
    dib = struct.pack("<II4i6i6I2i", 81, 80 + len(info) + len(pixels),
                      0, 0, width, height, 0, 0, 0, 0, width, height,
                      80, len(info), 80 + len(info), len(pixels), 0, 0x00CC0020, width, height)
    eof = struct.pack("<5I", 14, 20, 0, 0, 20)
    header = struct.pack("<II4i4i4I2H3I4i", 1, 88, 0, 0, width, height, 0, 0, width * 25, height * 25,
                         0x464D4520, 0x10000, 88 + len(dib + info + pixels + eof), 3, 1, 0, 0, 0, 0,
                         width, height, round(width / 4), round(height / 4))
    return header + dib + info + pixels + eof


class AuditCompatibility(unittest.TestCase):
    def test_smartart_paragraphs_retain_source_nodes_and_shape(self):
        doc = convert("process.pptx", smartart_deck(), preview=False)
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        self.assertEqual([(e["slide"], e["shape"], e["diagram_node"], e["text"])
                          for e in doc["elements"] if e.get("part") == "diagram"],
                         [(1, "Review workflow", "node-A", "Intake"),
                          (1, "Review workflow", "node-A", "Triage"),
                          (1, "Review workflow", "node-B", "Approve")])

    def test_embedded_workbook_keeps_slide_cell_and_native_value(self):
        book = Workbook()
        book.active.title = "Ledger"
        book.active["C5"] = "Approved amount"
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        shape = slide.shapes.add_ole_object(io.BytesIO(office_bytes(book)), "Excel.Sheet.12", 0, 0,
                                            Inches(3), Inches(2), icon_file=io.BytesIO(image_bytes("PNG")))
        shape.name = "Monthly figures"
        doc = convert("report.pptx", office_bytes(deck), preview=False)
        self.assertEqual(doc["status"], "complete", doc["warnings"])
        rows = [e for e in doc["elements"] if e.get("part") == "embedded_object"]
        self.assertEqual([(e["slide"], e["shape"], e["sheet"], e["source_format"]) for e in rows],
                         [(1, "Monthly figures", "Ledger", "xlsx")])
        self.assertEqual([(c["cell"], c["value"]) for c in rows[0]["cells"]], [("C5", "Approved amount")])

    @unittest.skipUnless(JAVA_READER and shutil.which("wpd2text"), "Requires Tika, Java, and libwpd")
    def test_wordperfect_42_dos_formatting_and_disguised_extension(self):
        # Paired WP4.2 formatting controls before and after the authored text.
        page_format = bytes.fromhex("cb0a01f601cb")
        settings = bytes.fromhex("c00a4a094ac0ce0c0ace")
        doc = convert("archive.doc", page_format + settings + b"Archive totals confirmed" + page_format, preview=False)
        self.assertEqual(doc["format"], "application/vnd.wordperfect; version=4.2")
        self.assertEqual(doc["parser"], "libwpd")
        self.assertEqual([e["text"] for e in doc["elements"]], ["Archive totals confirmed"])

    @unittest.skipUnless(JAVA_READER and shutil.which("tesseract"), "Requires Tika, Java, and OCR")
    def test_word_metafile_keeps_text_from_embedded_bitmap(self):
        source = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                  f'xmlns:a="{DRAWING}" xmlns:r="{REL}"><w:body><w:p><w:r><w:drawing>'
                  '<a:blip r:embed="scan"/></w:drawing></w:r></w:p></w:body></w:document>')
        rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="scan" Type="{REL}/image" Target="media/stamp.emf"/></Relationships>')
        doc = convert("stamp.docx", package({"word/document.xml": source, "word/_rels/document.xml.rels": rels,
                                             "word/media/stamp.emf": bitmap_metafile()}), preview=False)
        runs = [run for e in doc["elements"] for run in e.get("runs", []) if run.get("image") == "word/media/stamp.emf"]
        self.assertEqual(" ".join(r["text"] for r in runs).strip(), "PAID IN FULL")
        self.assertTrue(all(r["method"] == "ocr" for r in runs))
