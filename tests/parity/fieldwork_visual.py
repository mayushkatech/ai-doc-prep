"""Document pages and scan recipes with source-labelled text and frame ownership."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from fieldwork_track import fact, specimen


def label(text, *, background="white", ink="black", size=(740, 130), xy=(24, 31)):
    image = Image.new("RGB", size, background)
    ImageDraw.Draw(image).text(xy, text, font=ImageFont.truetype("arial.ttf", 53), fill=ink)
    return image


def pdf(key, index):
    out = BytesIO()
    canvas = Canvas(out, pagesize=(480, 570), invariant=1)

    def line(value, x=45, y=490):
        canvas.setFont("Helvetica", 25)
        canvas.drawString(x, y, value)

    if index == 0:
        subject = "Duplex PDF has a blank leaf between two populated pages"
        line("Dispatch schedule")
        canvas.showPage()
        canvas.showPage()
        line("Return manifest")
        facts = [fact("Dispatch schedule", page=1), fact("", page=2, type="page", page_status="blank"), fact("Return manifest", page=3)]
        shared = ["Dispatch schedule", "Return manifest"]
        absent = []
    elif index == 1:
        subject = "Cropped proof excludes an off-page print-shop label"
        canvas.setCropBox((22, 55, 455, 520))
        line("PRINT SHOP SLUG", y=540)
        line("Customer copy", y=440)
        facts = [fact("Customer copy", page=1)]
        shared, absent = ["Customer copy"], ["PRINT SHOP SLUG"]
    elif index == 2:
        subject = "Native header with a scanned attachment reference on the same page"
        line("Freight manifest")
        canvas.drawImage(ImageReader(label("Cargo accepted")), 42, 300, width=370, height=65)
        facts = [fact("Freight manifest", page=1, method=None), fact("Cargo accepted", page=1, method="ocr")]
        shared, absent = ["Freight manifest", "Cargo accepted"], []
    else:
        subject = "Bordered form includes an empty value between populated cells"
        for x in (38, 150, 290, 415):
            canvas.line(x, 360, x, 450)
        for y in (360, 405, 450):
            canvas.line(38, y, 415, y)
        for value, x, y in [("Depot", 47, 420), ("Notes", 164, 420), ("Code", 302, 420), ("West", 47, 375), ("0047", 302, 375)]:
            line(value, x, y)
        facts = [fact(rows=[["Depot", "Notes", "Code"], ["West", "", "0047"]], page=1)]
        shared, absent = [], []
    canvas.save()
    return specimen(key, subject, out.getvalue(), facts, producer="ReportLab", shared=shared, absent=absent)


def build_visual(key, fmt, index):
    if fmt == "PDF":
        return pdf(key, index)

    output = BytesIO()
    options = {}
    absent = []
    label_text = ["WAREHOUSE RECEIPT", "CARGO DELIVERY", "DEPOT REGISTER", "CUSTOMER COPY"][index]
    image = label(label_text)
    facts = [fact(label_text, page=1, method="ocr")]
    shared = [label_text]
    warning = ""
    status = "complete"

    if index == 0:
        if fmt in {"JPEG", "PNG", "WEBP", "HEIC"}:
            subject = "Mirrored camera scan stored with an EXIF orientation correction"
            image = ImageOps.mirror(image)
            orientation = Image.Exif()
            orientation[274] = 2
            options["exif"] = orientation.tobytes()
        elif fmt == "TIFF":
            subject = "TIFF fax page stored as Group 4 bilevel data"
            image = image.convert("1")
            options["compression"] = "group4"
        elif fmt == "BMP":
            subject = "Windows monochrome scanner export with a non-aligned row width"
            image = label(label_text, size=(743, 130)).convert("1")
        else:
            subject = "Fax-style thresholded indexed GIF"
            image = image.convert("1").convert("P")
            options["optimize"] = False
    elif index == 1:
        if fmt in {"PNG", "WEBP", "TIFF", "HEIC", "GIF"}:
            subject = "Transparent margin hides stale scan marks under a valid line"
            image = image.convert("RGBA")
            ImageDraw.Draw(image).text((28, 0), "OLD STAMP", font_size=19, fill=(0, 0, 0, 0))
            absent = ["OLD STAMP"]
            if fmt == "WEBP":
                options["lossless"] = True
        elif fmt == "JPEG":
            subject = "Progressive grayscale JPEG from an email gateway"
            image = image.convert("L")
            options.update(progressive=True, quality=64)
        else:
            subject = "Indexed grayscale BMP with gamma compressed midtones"
            image = label(label_text, background=(231, 231, 231), ink=(50, 50, 50)).convert("L")
    elif index == 2:
        if fmt in {"GIF", "PNG", "TIFF", "WEBP"}:
            subject = "Multi-frame scan with an intentionally blank page between two pages"
            last = "FINAL DELIVERY"
            final_page = label(last, ink=(211, 211, 211) if fmt == "WEBP" else "black")
            options.update(save_all=True, append_images=[Image.new("RGB", image.size, "white"), final_page])
            if fmt in {"GIF", "PNG", "WEBP"}:
                options["duration"] = [400, 250, 600]
            facts.extend([fact(page=2, count=0), fact(last, page=3, method="ocr")])
            status, warning = "partial", "No OCR text on image frame 2"
            shared = []
        elif fmt == "HEIC":
            subject = "HEIC still collection excludes an alternate item from the transcript"
            from pillow_heif import from_pillow

            items = from_pillow(label("ALTERNATE VIEW"))
            items.add_from_pillow(image)
            items.save(output, primary_index=1, quality=94)
            return specimen(key, subject, output.getvalue(), facts, producer="pillow-heif", absent=["ALTERNATE VIEW"])
        elif fmt == "JPEG":
            subject = "CMYK JPEG from a prepress proof"
            image = image.convert("CMYK")
        else:
            subject = "True-color BMP has unequal horizontal and vertical density metadata"
            options["dpi"] = (200, 300)
    else:
        subject = "Two separated print lines on an oversized scanned ticket"
        image = label(label_text, size=(970, 410), xy=(95, 97))
        last = "RETAIN THIS PAGE"
        ImageDraw.Draw(image).text((95, 240), last, font=ImageFont.truetype("arial.ttf", 53), fill="black")
        facts = [fact(label_text, contains=True, page=1), fact(last, contains=True, page=1, same_element=True)]
        # An OCR engine may emit a single block for both lines. Preserve line order either way.
        shared = [label_text, last]
        if fmt == "TIFF":
            options["compression"] = "tiff_lzw"
        if fmt == "PNG":
            from array import array

            pixels = array("H", (value * 257 for value in image.convert("L").tobytes()))
            image = Image.frombytes("I;16", image.size, pixels.tobytes())
        if fmt == "GIF":
            options["interlace"] = True
    if fmt == "HEIC":
        from pillow_heif import from_pillow

        from_pillow(image).save(output, quality=94, **options)
    else:
        image.save(output, fmt, **options)
    if fmt == "GIF":
        shared = []
    return specimen(key, subject, output.getvalue(), facts, producer="pillow-heif" if fmt == "HEIC" else "Pillow",
                    status=status, warning=warning, shared=shared, absent=absent)
