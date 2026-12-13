"""Locally generated development sources. Keep these independent of the labels."""

import io
from datetime import datetime
from zipfile import ZipFile, ZipInfo

from PIL import Image, ImageDraw, ImageFont, features
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


class MissingFont(Exception):
    pass


def word():
    from docx import Document

    document = Document()
    document.add_paragraph("Dispatch")
    document.add_paragraph("Collect parcel", style="List Number")
    document.add_paragraph("Sign receipt", style="List Number")
    data = io.BytesIO()
    document.save(data)
    # Repack with constant timestamps.
    result = io.BytesIO()
    with ZipFile(data) as original, ZipFile(result, "w") as archive:
        for name in sorted(original.namelist()):
            archive.writestr(ZipInfo(name), original.read(name))
    return result.getvalue()


def sheet():
    from xlsxwriter import Workbook

    out = io.BytesIO()
    with Workbook(out, {"in_memory": True}) as book:
        book.set_properties({"created": datetime(2020, 1, 1)})
        sheet = book.add_worksheet("Sales")
        sheet.write("A1", "Ref")
        sheet.write("D1", "Net")
        sheet.write("A7", "0016")
        sheet.write("D7", "-70.25")
    return out.getvalue()


def raster(text, *, font_name=None, color=0):
    if font_name:
        if not features.check_feature("raqm"):
            raise MissingFont("Pillow needs RAQM for complex scripts")
        try:
            font = ImageFont.truetype(font_name, 44)
        except OSError as exc:
            raise MissingFont(f"requires {font_name}") from exc
    else:
        font = ImageFont.load_default(size=44)
    page = Image.new("L", (900, 124), 255)
    ImageDraw.Draw(page).text((30, 25), text, fill=color, font=font)
    return page


def pdf(name):
    buf = io.BytesIO()
    doc = Canvas(buf, pagesize=(400, 500), invariant=True, pageCompression=0)
    if name == "native.pdf":
        lines = [("Product", "Qty", "Amount"), ("Pens", "3", "30.00"),
                 ("Ruler", "", "10.00"), ("Box", "1", "2.00")]
        for i, line in enumerate(lines):
            for x, value in zip((35, 180, 290), line, strict=True):
                if value:
                    doc.drawString(x, 430 - 25*i, value)
    elif name == "mixed.pdf":
        doc.drawString(20, 440, "Account statement")
        doc.drawImage(ImageReader(raster("Balance 754.25")), 20, 300, width=360, height=49.6)
    elif name == "scan.pdf":
        page = Image.new("L", (900, 1125), 255)
        page.paste(raster("Dispatch 00728"), (0, 100))
        page.paste(raster("Total 89.50"), (0, 500))
        doc.drawImage(ImageReader(page), 0, 0, width=400, height=500)
    else:
        raise KeyError(name)
    doc.save()
    return buf.getvalue()


def generate(name):
    if name == "offer.html":
        return b'<p>Offer</p><p style="display:none">Draft 100</p><p>Price 80</p>'
    if name == "orders.csv":
        return b"BM Ref,Net\n0012,-12.30\n0013,12.03\n"
    if name == "dispatch.docx":
        return word()
    if name == "sales.xlsx":
        return sheet()
    if name.endswith(".pdf"):
        return pdf(name)
    if name == "credit.png":
        try:
            font = ImageFont.truetype("consola.ttf", 38)
        except OSError as exc:
            raise MissingFont("requires consola.ttf") from exc
        image = Image.new("RGB", (780, 225), "white")
        draw = ImageDraw.Draw(image)
        for i, line in enumerate(("Invoice INV-00015", "Due -0.11", "Invoice INV-00015")):
            draw.text((30, 15 + 65*i), line, fill="black", font=font)
    elif name == "invoice-id.png":
        image = Image.new("RGB", (780, 95), "white")
        ImageDraw.Draw(image).text((30, 15), "Invoice INV-001I5", fill="black",
                                   font=ImageFont.load_default(size=38))
    elif name == "refund.jpeg":
        image = raster("Refund -12.30", color=170).crop((20, 15, 340, 93))
    elif name == "invoice.png":
        image = raster("Invoice 00127 Total 10.75")
    elif name == "tamil.png":
        image = raster("தமிழ் மொழி தகவல் 123", font_name="Nirmala.ttc")
    elif name == "hindi.png":
        image = raster("भारत सरकार विभाग 456", font_name="Nirmala.ttc")
    elif name == "arabic.png":
        image = raster("قيمة الفاتورة النهائية", font_name="arial.ttf")
    elif name == "receipt.png":
        image = raster("Jumlah belanja 25.000")
    else:
        raise KeyError(name)
    out = io.BytesIO()
    image.save(out, "JPEG" if name.endswith(".jpeg") else "PNG")
    return out.getvalue()
