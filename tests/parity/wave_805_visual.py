"""Source-labelled print from warehouse scanners, receipts, and bound PDF packets."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from fieldwork_track import fact


LABELS = ("STOCK POSTED", "RECEIPT CHECKED", "RELEASE SIGNED", "INVOICE CLOSED", "FREIGHT ENTERED")
TAIL = "COUNTER COPY"
DECOY = "WITHDRAWN COPY"


def receipt(label, feature, variant):
    width, height = 720 + 16 * variant, 192 + 8 * variant
    paper = Image.new("L", (width, height), 251 if feature != 2 else 230)
    brush = ImageDraw.Draw(paper)
    font = ImageFont.truetype("arialbd.ttf", (43, 37, 44, 40, 42)[variant])
    y = 26 + variant * 2 if feature == 4 else 55
    x = (width - brush.textlength(label, font=font)) // 2 if feature == 1 else 46 + variant * 3
    brush.text((x, y), label, font=font, fill=92 if feature == 2 else 19)
    if feature == 3:
        brush.line((12, 14, width - 13, 14), fill=119, width=2)
        brush.line((12, height - 16, width - 13, height - 16), fill=140, width=2)
    if feature == 4:
        brush.text((x, 108), "BATCH 0057", font=font, fill=19)
    return paper


def transparent_ink(image):
    layer = image.convert("RGBA")
    layer.putalpha(ImageOps.invert(image).point(lambda x: 255 if x >= 128 else 0))
    return layer


def raster(fmt, feature, variant):
    label = LABELS[variant]
    image = receipt(label, feature, variant)
    tail = receipt(TAIL, 0, variant)
    blank = Image.new("L", image.size, 255)
    out = BytesIO()
    pages = [[1, f"{label} BATCH 0057" if feature == 4 else label]]
    status = {}
    if feature < 5:
        subject = ("Heavy type on a narrow dispatch receipt", "Centered vendor sign-off on a wide scan",
                   "Faded thermal paper", "Cut lines surrounding the printed region",
                   "Machine print and a leading-zero batch ID")[feature]
        image = image.convert("RGB") if variant % 2 == 0 else image
        if fmt == "HEIC":
            from next_wave_heic import encode

            out.write(encode(image.convert("RGB")))
        else:
            options = {
                "GIF": {"interlace": bool(variant % 2), "optimize": False},
                "JPEG": {"quality": 83 + 2 * variant, "progressive": variant % 2 == 0},
                "PNG": {"compress_level": 1 + variant},
                "TIFF": {"compression": "packbits" if variant % 2 else "tiff_lzw"},
                "WEBP": {"quality": 85, "lossless": bool(variant % 2)},
            }
            image.save(out, fmt, **options.get(fmt, {}))
    elif fmt == "BMP":
        from next_wave_bmp import indexed, packed

        subject = ("OS/2 palette export", "Palette entries with reserved bytes", "Native top-down RGB565 scan",
                   "32-bit masked export", "Hard threshold black-and-white export")[feature - 5]
        if feature in (5, 6):
            out.write(indexed(image, 1 if feature == 5 else 8, bool(variant % 2)))
        elif feature in (7, 8):
            out.write(packed(image.convert("RGB"), 2 if feature == 7 else 7, bool(variant % 2)))
        else:
            image.convert("1", dither=Image.Dither.NONE).save(out, fmt)
    elif fmt == "GIF":
        from next_wave_visual import gif87

        subject = ("Legacy GIF87a still", "Palette with transparent paper", "Different frame durations",
                   "Restore-to-previous animation disposal", "Blank page between scanned frames")[feature - 5]
        if feature == 5:
            out.write(gif87(image, bool(variant % 2)))
        elif feature == 6:
            image.point(lambda px: 0 if px < 128 else 255).save(out, fmt, transparency=255, optimize=False)
        else:
            frames = [tail] if feature < 9 else [blank, tail]
            image.save(out, fmt, save_all=True, append_images=frames, loop=0,
                       duration=[100, 220, 150][:len(frames) + 1], disposal=3 if feature == 8 else 2)
            pages.append([len(frames) + 1, TAIL])
    elif fmt == "HEIC":
        from next_wave_heic import assets, encode, rotate_mirror, stored_extents

        subject = ("Alternate view listed ahead of the primary image", "Partially transparent paper",
                   "Limited-range color profile from a mobile camera", "Mirrored container rotation",
                   "Stored extents split around unrelated container data")[feature - 5]
        rgb = image.convert("RGB")
        if feature == 5:
            out.write(assets(receipt(DECOY, 0, variant).convert("RGB"), rgb, selected=1))
        elif feature == 6:
            out.write(encode(transparent_ink(image)))
        elif feature == 7:
            tint = ImageOps.colorize(image, (10, 21, 44), (253, 239, 204))
            out.write(encode(tint, save_nclx_profile=True, full_range_flag=0, matrix_coefficients=1))
        elif feature == 8:
            out.write(rotate_mirror(rgb, bool(variant % 2)))
        else:
            out.write(stored_extents(rgb, idat=variant % 2 == 0, alternate=variant > 1))
    elif fmt == "JPEG":
        subject = ("Mirrored storage with EXIF orientation", "Transposed sensor raster",
                   "Low-quality subsampled scan", "CMYK platen export", "Gallery comment omitted from page text")[feature - 5]
        if feature in {5, 6}:
            exif = Image.Exif()
            exif[274] = 2 if feature == 5 else 5
            transform = Image.Transpose.FLIP_LEFT_RIGHT if feature == 5 else Image.Transpose.TRANSPOSE
            image.transpose(transform).save(out, fmt, exif=exif, dpi=(300, 300), quality=89)
        elif feature == 7:
            ImageOps.colorize(image, (26, 45, 54), (255, 242, 220)).save(out, fmt, subsampling=2, quality=65)
        elif feature == 8:
            image.convert("CMYK").save(out, fmt, quality=87)
        else:
            image.save(out, fmt, comment=DECOY.encode(), dpi=(180, 180), optimize=True)
    elif fmt == "PNG":
        from PIL.PngImagePlugin import PngInfo

        subject = ("Transparent ink layer", "Unprinted international image metadata", "High-bit-depth scanner output",
                   "APNG with non-animated cover image", "APNG with a blank middle frame")[feature - 5]
        if feature == 5:
            transparent_ink(image).save(out, fmt)
        elif feature == 6:
            info = PngInfo()
            info.add_itxt("Title", DECOY, lang="en-US", zip=True)
            image.save(out, fmt, pnginfo=info, dpi=(300, 300))
        elif feature == 7:
            image.point(lambda px: px * 257, "I").convert("I;16").save(out, fmt)
        elif feature == 8:
            receipt(DECOY, 0, variant).save(out, fmt, save_all=True, append_images=[image, tail], default_image=True,
                                          duration=[120, 160], disposal=0, blend=0)
            pages.append([2, TAIL])
        else:
            image.save(out, fmt, save_all=True, append_images=[blank, tail], duration=[110, 155, 200], blend=0)
            pages.append([3, TAIL])
    elif fmt == "TIFF":
        from next_wave_visual import big_tiff

        subject = ("Group 3 fax output", "Rational image resolution on a deflated CMYK scan",
                   "BigTIFF directories in different byte orders", "Separate grayscale and fax directories",
                   "Blank sheet between double-sided scans")[feature - 5]
        if feature == 5:
            image.convert("1", dither=Image.Dither.NONE).save(out, fmt, compression="group3")
        elif feature == 6:
            image.convert("CMYK").save(out, fmt, dpi=(203, 196), compression="tiff_adobe_deflate")
        elif feature == 7:
            out.write(big_tiff([image, tail], bool(variant % 2)))
            pages.append([2, TAIL])
        else:
            later = [tail.convert("1")] if feature == 8 else [blank, tail]
            image.save(out, fmt, save_all=True, append_images=later, compression="tiff_lzw")
            pages.append([len(later) + 1, TAIL])
    else:
        from next_wave_visual import webp_unknown_chunk

        subject = ("Extended RIFF packet with a vendor chunk", "Lossless alpha-only paper background",
                   "Lossless multi-frame scan", "Lossy frames from a scanned label",
                   "Blank restoration frame with readable continuation")[feature - 5]
        if feature == 5:
            out.write(webp_unknown_chunk(image.convert("RGB"), bool(variant % 2)))
        elif feature == 6:
            transparent_ink(image).save(out, fmt, lossless=True)
        else:
            later = [tail] if feature < 9 else [blank, tail]
            image.save(out, fmt, save_all=True, append_images=[frame.convert("RGB") for frame in later],
                       quality=78, lossless=feature == 7, duration=[105, 150, 200][:len(later) + 1], loop=0)
            pages.append([len(later) + 1, TAIL])

    data = out.getvalue()
    if fmt == "HEIC":
        from pillow_heif import open_heif

        assert len(open_heif(data)) == (2 if feature == 5 else 1)
    elif fmt != "TIFF" or feature != 7:
        with Image.open(BytesIO(data)) as checked:
            assert checked.format == fmt
            for page, _ in pages:
                checked.seek(page - 1)
                checked.load()
    if pages[-1][0] == 3:
        status = {"status": "partial", "warning": "No OCR text on image frame 2."}
    return data, subject, f"Labelled dispatch receipt encoded and reopened as {fmt}", {
        "page_text": pages, "ocr_pages": [page for page, _ in pages], "absent": [DECOY], **status}


def pdf(fmt, feature, variant):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject

    label = LABELS[variant]
    width, height = 556 + variant * 12, 620 + variant * 16
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=(width, height), invariant=1, pageCompression=bool(variant % 2))
    facts = [fact(label, contains=True, page=1)]
    extra = {}

    def write(text, x=62, y=500, mode=0):
        obj = canvas.beginText(x, y)
        obj.setFont("Helvetica-Bold", 22)
        obj.setTextRenderMode(mode)
        obj.textOut(text)
        canvas.drawText(obj)

    if feature == 0:
        write(label)
        write("BATCH 0057", y=440)
        facts += [fact("BATCH 0057", contains=True, same_element=True, page=1)]
    elif feature == 1:
        write(label, x=120, y=412)
        write(DECOY, x=12, y=551)
    elif feature == 2:
        path = canvas.beginPath()
        path.rect(54, 473, 330, 54)
        canvas.saveState()
        canvas.clipPath(path, stroke=0, fill=0)
        write(label)
        write(DECOY, y=403)
        canvas.restoreState()
    elif feature == 3:
        image = receipt(label, 0, variant)
        scale = (width - 80) / image.width
        canvas.drawImage(ImageReader(image), 40, 410, width - 80, image.height * scale)
        canvas.saveState()
        write(label, 40 + (46 + 3 * variant) * scale, 410 + (image.height - 85) * scale, mode=3)
        canvas.restoreState()
        write(DECOY, y=270, mode=3)
    elif feature == 4:
        canvas.saveState()
        write(DECOY, y=540, mode=3)
        canvas.restoreState()
        write(label, y=370)
    elif feature == 5:
        canvas.beginForm("StockReceipt", 0, 0, 380, 110)
        write(label, 12, 50)
        canvas.endForm()
        canvas.saveState()
        canvas.translate(73, 409)
        canvas.doForm("StockReceipt")
        canvas.restoreState()
        write(TAIL, y=370)
        facts += [fact(TAIL, contains=True, same_element=True, page=1)]
    elif feature == 6:
        write(label)
        canvas.showPage()
        canvas.setPageSize((width + 32, height - 30))
        write(TAIL, y=408)
        facts += [fact(TAIL, page=2)]
    elif feature == 7:
        write(label)
        canvas.showPage()
        canvas.showPage()
        write(TAIL)
        facts += [fact("", type="page", page=2, page_status="blank"), fact(TAIL, page=3)]
    elif feature == 8:
        write(label)
        canvas.textAnnotation(DECOY, (14, 72, 40, 100))
    else:
        image = receipt(label, 3, variant)
        canvas.drawImage(ImageReader(image), 35, 396, width - 70, 135)
        canvas.showPage()
        write(TAIL)
        facts += [fact(TAIL, page=2)]
        extra["page_text"] = [[1, label]]
    canvas.save()
    data = buffer.getvalue()
    if feature == 1:
        writer = PdfWriter(clone_from=BytesIO(data))
        writer.pages[0].cropbox = RectangleObject((95, 190, width - 26, 520))
        out = BytesIO()
        writer.write(out)
        data = out.getvalue()
    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) == {6: 2, 7: 3, 9: 2}.get(feature, 1)
    if feature != 9:
        assert label in reader.pages[0].extract_text()
    return data, ("Native dispatch receipt with leading-zero identifier", "Printing marks beyond shifted crop box",
                  "Native text inside a clipping path", "Scanned text layer with an unrelated off-image line",
                  "Graphics state restores visible print after invisible text", "Bounded form and its outer-page sign-off",
                  "A continuation printed on a different size page", "A blank sheet inside a stapled packet",
                  "Comment kept apart from printed text", "Scanned receipt followed by native text")[feature], (
                      "ReportLab page source independently reopened with pypdf"), {
                          "facts": facts, "absent": [DECOY], **extra}


BUILDERS = dict.fromkeys(("BMP", "GIF", "HEIC", "JPEG", "PNG", "TIFF", "WEBP"), raster) | {"PDF": pdf}
