"""Pixel and page sources that model printed forms and multi-page intake scans."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from fieldwork_track import fact


PRINT = ("PAYMENT RECEIVED", "INVOICE APPROVED", "STOCK RELEASED",
         "TRANSFER COMPLETE", "RECEIPT VERIFIED")
END = "FILED AT DEPOT"


def sheet_image(text, variant, feature=0):
    size = 724 + variant * 23, 188 + variant * 5
    sheet = Image.new("L", size, 248)
    font = ImageFont.truetype("arial.ttf", [39, 42, 43, 37, 44][variant])
    brush = ImageDraw.Draw(sheet)
    labels = [text]
    x, y = 31 + variant * 5, 39
    if feature == 1:
        y = 71
    if feature == 2:
        sheet = Image.new("L", size, 226)
        brush = ImageDraw.Draw(sheet)
    if feature == 3:
        x = 135 + variant * 2
    if feature == 4:
        labels += [END]
    for i, line in enumerate(labels):
        brush.text((x, y + i * 61), line, font=font, fill=82 if feature == 2 else 14)
    if feature == 1:
        brush.line((20, 48, size[0] - 20, 48), fill=100, width=2)
    if feature == 3:
        sheet = sheet.rotate([-.55, .75, -.8, .5, -.6][variant], Image.Resampling.BICUBIC, fillcolor=248)
    return sheet, labels


def raster(fmt, feature, variant):
    value = PRINT[variant]
    sheet, labels = sheet_image(value, variant, feature if feature < 5 else 0)
    tail, _ = sheet_image("PAID BALANCE", variant)
    out = BytesIO()
    pages = [[1, " ".join(labels)]]
    status = {}
    mode = "RGB" if variant % 2 == 0 else "L"
    if feature < 5:
        # Pair page conditions with realistic native encoder settings.
        image = sheet.convert(mode)
        if fmt == "HEIC":
            from next_wave_heic import encode
            out.write(encode(image.convert("RGB")))
        elif fmt == "GIF":
            image.save(out, "GIF", interlace=variant % 2 == 0, optimize=False)
        elif fmt == "TIFF":
            image.save(out, "TIFF", compression="tiff_lzw" if variant % 2 else "packbits")
        elif fmt == "JPEG":
            image.save(out, "JPEG", quality=[95, 91, 94, 90, 93][variant], progressive=bool(variant % 2))
        elif fmt == "WEBP":
            image.save(out, "WEBP", quality=92, lossless=variant % 2 == 0)
        else:
            image.save(out, fmt)
        subject = ("Ordinary machine print with offset label", "Black registration rule above the text",
                   "Gray background and faded print", "Slight rotation of an off-center receipt",
                   "Two horizontal receipt lines")[feature]
    elif fmt == "BMP":
        from next_wave_bmp import indexed, packed
        if feature == 5:
            out.write(indexed(sheet.convert("RGB"), 3, bool(variant % 2)))
        elif feature == 6:
            out.write(indexed(sheet.convert("RGB"), 4, bool(variant % 2)))
        elif feature == 7:
            out.write(packed(sheet.convert("RGB"), 2, bool(variant % 2)))
        elif feature == 8:
            ImageOps.colorize(sheet, (0, 24, 39), (245, 236, 218)).save(out, fmt)
        else:
            ImageOps.invert(sheet).convert("RGB").save(out, fmt)
        subject = ("Native indexed bitmap", "Native RLE palette storage", "Packed BMP color masks",
                   "Tinted export from a scanner", "Reverse-video print")[feature - 5]
    elif fmt == "GIF":
        from next_wave_visual import gif87
        if feature == 5:
            out.write(gif87(sheet, bool(variant % 2)))
        elif feature == 6:
            pal = sheet.point(lambda p: 0 if p < 128 else 255)
            pal.save(out, fmt, transparency=255, optimize=False)
        else:
            image = sheet
            next_frames = [tail]
            if feature == 9:
                next_frames = [Image.new("L", sheet.size, 255), tail]
                status = {"status": "partial", "warning": "No OCR text on image frame 2."}
            image.save(out, fmt, save_all=True, append_images=next_frames, loop=0,
                       duration=[120] * (len(next_frames) + 1), disposal=2 if feature == 8 else 1)
            pages += [[3 if feature == 9 else 2, "PAID BALANCE"]]
        subject = ("GIF87a still", "Indexed transparency", "Animated next frame",
                   "Animated background restoration", "Blank animation frame before readable continuation")[feature - 5]
    elif fmt == "HEIC":
        from next_wave_heic import assets, encode, rotate_mirror, stored_extents
        if feature == 5:
            rgba = sheet.convert("RGBA")
            rgba.putalpha(ImageOps.invert(sheet).point(lambda x: 255 if x > 126 else 0))
            data = encode(rgba)
        elif feature == 6:
            data = assets(tail.convert("RGB"), sheet.convert("RGB"), selected=1)
        elif feature == 7:
            data = rotate_mirror(sheet.convert("RGB"), bool(variant % 2))
        else:
            data = stored_extents(sheet.convert("RGB"), idat=feature == 8, alternate=bool(variant % 2))
        out.write(data)
        subject = ("Associated alpha image", "Select the preferred still over an alternate view",
                   "Container rotation and mirroring", "Item contents in inline data", "Split storage extents")[feature - 5]
    elif fmt == "JPEG":
        if feature == 5:
            sheet.convert("CMYK").save(out, fmt, quality=94)
        elif feature in {6, 7}:
            orientation = Image.Exif()
            orientation[274] = 3 if feature == 6 else 8
            transpose = Image.Transpose.ROTATE_180 if feature == 6 else Image.Transpose.ROTATE_270
            sheet.transpose(transpose).save(out, fmt, exif=orientation, quality=94, dpi=(300, 300))
        elif feature == 8:
            ImageOps.colorize(sheet, (9, 31, 44), (253, 239, 218)).save(out, fmt, quality=86, subsampling=2)
        else:
            sheet.save(out, fmt, quality=94, comment=b"Unprinted archive comment")
        subject = ("CMYK scanner export", "Upside-down storage with EXIF orientation", "Sideways storage with EXIF orientation",
                   "Warm background and JPEG subsampling", "Metadata comment excluded")[feature - 5]
    elif fmt == "PNG":
        from PIL.PngImagePlugin import PngInfo
        if feature == 5:
            sheet.point(lambda x: x * 257, "I").convert("I;16").save(out, fmt)
        elif feature == 6:
            sheet.point(lambda x: 0 if x < 128 else 255).save(out, fmt, transparency=255)
        elif feature == 7:
            info = PngInfo()
            info.add_itxt("Description", "Unprinted archive comment", lang="en", zip=True)
            sheet.save(out, fmt, pnginfo=info)
        else:
            control = feature == 9
            base = tail if control else sheet
            images = [sheet, tail] if control else [tail]
            base.save(out, fmt, save_all=True, append_images=images, default_image=control,
                      duration=[130] * (2 if control else len(images) + 1), disposal=0, blend=0)
            pages.append([2, "PAID BALANCE"])
        subject = ("16-bit grayscale export", "Transparent grayscale paper", "International metadata excluded",
                   "APNG later page", "APNG cover image outside the animated sequence")[feature - 5]
    elif fmt == "TIFF":
        from next_wave_visual import big_tiff
        if feature == 5:
            sheet.convert("1").save(out, fmt, compression="group4")
        elif feature == 6:
            sheet.convert("CMYK").save(out, fmt, compression="tiff_adobe_deflate")
        elif feature == 7:
            sheet.save(out, fmt, compression="packbits", save_all=True, append_images=[tail])
            pages.append([2, "PAID BALANCE"])
        elif feature == 8:
            out.write(big_tiff([sheet, tail], bool(variant % 2)))
            pages.append([2, "PAID BALANCE"])
        else:
            blank = Image.new("L", sheet.size, 255)
            sheet.save(out, fmt, compression="tiff_lzw", save_all=True, append_images=[blank, tail])
            pages.append([3, "PAID BALANCE"])
            status = {"status": "partial", "warning": "No OCR text on image frame 2."}
        subject = ("Group 4 fax compression", "CMYK deflated print export", "PackBits multiple directories",
                   "BigTIFF directories in native byte order", "Blank fax page followed by readable continuation")[feature - 5]
    else:
        from next_wave_visual import webp_unknown_chunk
        if feature == 5:
            out.write(webp_unknown_chunk(sheet.convert("RGB"), bool(variant % 2)))
        elif feature == 6:
            rgba = ImageOps.colorize(sheet, "black", "white").convert("RGBA")
            rgba.putalpha(ImageOps.invert(sheet).point(lambda x: 255 if x > 126 else 0))
            rgba.save(out, fmt, lossless=True)
        else:
            sheet.convert("RGB").save(out, fmt, save_all=True, append_images=[tail.convert("RGB")],
                                      lossless=feature == 7, duration=[125, 180], quality=92 if feature != 9 else 76, loop=0)
            pages.append([2, "PAID BALANCE"])
        subject = ("RIFF extended chunk layout", "Lossless transparent ink", "Lossless pages in an animation",
                   "Lossy animation frames", "Lower-quality source with frame transitions")[feature - 5]
    data = out.getvalue()
    if fmt == "HEIC":
        from pillow_heif import open_heif
        assert len(open_heif(data)) >= 1
    elif fmt != "TIFF" or feature != 8:
        with Image.open(BytesIO(data)) as checked:
            checked.load()
            assert checked.format == fmt
            assert getattr(checked, "n_frames", 1) >= len(pages)
    return data, subject, f"Labelled print rendered to {fmt}", {
        "page_text": pages, "ocr_pages": [page for page, _ in pages], "absent": ["Unprinted archive comment"],
        "shared": [value] if feature < 5 else [], **status}


def pdf(fmt, feature, variant):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject

    value = PRINT[variant]
    width, height = 530 + variant * 12, 640 + variant * 14
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=(width, height), invariant=1, pageCompression=bool(variant % 2))
    labels, excluded, extra = [fact(value, contains=True, page=1)], [], {}

    def write(text, x=45, y=532):
        canvas.setFont("Helvetica", 22)
        canvas.drawString(x, y, text)

    if feature == 0:
        canvas.setSubject("Unprinted draft approval")
        write(value)
        write(END, 45, 460)
        excluded = ["Unprinted draft approval"]
        labels.append(fact(END, contains=True, same_element=True, page=1))
    elif feature == 1:
        first = canvas.beginPath()
        first.rect(30, 470, width - 55, 115)
        second = canvas.beginPath()
        second.rect(35, 495, 360, 62)
        canvas.saveState()
        canvas.clipPath(first, stroke=0, fill=0)
        canvas.clipPath(second, stroke=0, fill=0)
        write(value)
        write("EXCLUDED SOURCE COPY", 45, 565)
        canvas.restoreState()
        excluded = ["EXCLUDED SOURCE COPY"]
    elif feature == 2:
        image, _ = sheet_image(value, variant)
        canvas.drawImage(ImageReader(image), 0, 0, width, height, preserveAspectRatio=True, anchor="n")
        extra["page_text"] = [[1, value]]
        canvas.showPage()
        write(END)
        labels.append(fact(END, page=2))
    elif feature == 3:
        write(value)
        canvas.showPage()
        canvas.showPage()
        write(END)
        labels += [fact("", type="page", page=2, page_status="blank"), fact(END, page=3)]
    elif feature == 4:
        write(value)
        text = canvas.beginText(45, 445)
        text.setFont("Helvetica", 22)
        text.setTextRenderMode(3)
        text.textOut("INVISIBLE RETIRED VERSION")
        canvas.drawText(text)
        excluded = ["INVISIBLE RETIRED VERSION"]
    elif feature == 5:
        write(END, 45, 424)
        write(value, 45, 510)
        labels.append(fact(END, contains=True, same_element=True, page=1))
    elif feature == 6:
        canvas.beginForm("Receipt")
        write(value, 0, 0)
        canvas.endForm()
        for y in (530, 390):
            canvas.saveState()
            canvas.translate(45, y)
            canvas.doForm("Receipt")
            canvas.restoreState()
        labels = [fact(value, page=1, count=2)]
    elif feature == 7:
        write("OFF SHEET PRINTER COPY", 20, 605)
        write(value, 105, 480)
        excluded = ["OFF SHEET PRINTER COPY"]
    elif feature == 8:
        write(value)
        canvas.textAnnotation("Unprinted archived remark", (100, 210, 130, 250))
        excluded = ["Unprinted archived remark"]
    else:
        canvas.saveState()
        canvas.translate(44, 520)
        canvas.scale(.95 + .05 * variant, 1.2)
        write(value, 0, 0)
        canvas.restoreState()
        canvas.showPage()
        canvas.setPageSize((width + 36, height - 28))
        write(END, 74, 380)
        labels.append(fact(END, page=2))
    canvas.save()
    data = buffer.getvalue()
    if feature == 7:
        writer = PdfWriter(clone_from=BytesIO(data))
        writer.pages[0].cropbox = RectangleObject((80, 200, width - 30, 550))
        output = BytesIO()
        writer.write(output)
        data = output.getvalue()
    inspected = PdfReader(BytesIO(data))
    assert len(inspected.pages) == {2: 2, 3: 3, 9: 2}.get(feature, 1)
    if feature != 2:
        assert value in inspected.pages[0].extract_text()
    return data, ("Metadata separated from page text", "Clipping paths intersect", "Scanned and native-text pages",
        "Blank page preserved between printed pages", "Invisible text layer discarded",
        "Reading order differs from print commands", "Repeated form XObject at two vendor locations",
        "Cropped page excludes printer marks", "Unprinted annotation comment", "Transformed text and page size change"
    )[feature], "ReportLab and independently inspected pypdf page source", {
        "facts": labels, "absent": excluded, "shared": [value], **extra}


BUILDERS = dict.fromkeys(("BMP", "GIF", "HEIC", "JPEG", "PNG", "TIFF", "WEBP"), raster) | {"PDF": pdf}
