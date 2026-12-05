"""Pixel-authored image fixtures and PDF page/visibility fixtures."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.pdfgen.canvas import Canvas

from fieldwork_track import fact


LINES = ("RECEIPT APPROVED", "RELEASE VERIFIED", "REGISTRY UPDATED", "PAYMENT RECORDED", "TRANSFER POSTED")
TAIL = "ARCHIVE CLOSED"


def render(text, variant, *, mode="L", reverse=False):
    width, height = (596 + 7 * variant, 166 + 2 * variant)
    paper, ink = (23, 239) if reverse else (248, 16)
    im = Image.new("L", (width, height), paper)
    font = ImageFont.truetype("arial.ttf", [38, 41, 43, 39, 44][variant])
    ImageDraw.Draw(im).text((25 + variant * 3, 48 + variant * 2), text, font=font, fill=ink)
    return im.convert(mode)


def raster(fmt, group, variant):
    mode = ["RGB", "L", "RGB", "L", "RGB"][variant]
    text = LINES[variant]
    original = render(text, variant, mode=mode)
    following = render(TAIL, variant, mode=mode)
    out = BytesIO()
    pages = [[1, text]]
    producer = f"Pillow {fmt}"
    if fmt == "BMP":
        from next_wave_visual import bmp_core
        if group == 0:
            original.convert("1").save(out, "BMP")
        elif group == 1:
            ImageOps.colorize(original.convert("L"), (10, 30, 50), (242, 238, 223)).save(out, "BMP")
        elif group == 2:
            out.write(bmp_core(original, bool(variant % 2)))
        elif group == 3:
            original.convert("P").save(out, "BMP")
        else:
            render(text, variant, reverse=True, mode="RGB").save(out, "BMP")
        subjects = ("One-bit scan", "Tinted 24-bit scan", "Core-header bitmap", "Indexed palette", "Reverse-video bitmap")
    elif fmt == "GIF":
        from next_wave_visual import gif87
        if group == 0:
            out.write(gif87(original, bool(variant % 2)))
        elif group == 1:
            original.convert("RGB").save(out, "GIF", interlace=False, optimize=False)
        elif group == 2:
            narrow = original.convert("L").point(lambda x: 255 if x > 128 else 0)
            narrow.save(out, "GIF", transparency=255, optimize=False)
        else:
            original.save(out, "GIF", save_all=True, append_images=[following],
                          disposal=2 if group == 3 else 1, duration=[100, 160], loop=0)
            pages.append([2, TAIL])
        subjects = ("GIF87a still", "Noninterlaced palette", "Transparent high palette index",
                    "Animation restores background", "Animation preserves the preceding disposal state")
    elif fmt == "HEIC":
        import pillow_heif
        from next_wave_heic import assets, stored_extents

        if group == 0:
            pillow_heif.from_pillow(original.convert("RGB")).save(out, quality=92)
        elif group == 1:
            rgba = original.convert("RGBA")
            rgba.putalpha(ImageOps.invert(original.convert("L")).point(lambda x: 255 if x > 125 else 0))
            pillow_heif.from_pillow(rgba).save(out, quality=94)
        elif group == 2:
            out.write(assets(following.convert("RGB"), original.convert("RGB"), selected=1))
        else:
            out.write(stored_extents(original.convert("RGB"), idat=group == 3, alternate=bool(variant % 2)))
        producer = "libheif and independent HEIF item editor"
        subjects = ("Primary still", "Associated alpha plane", "Primary item is selected after the first item",
                    "Item data stored in idat", "Primary item split across extents")
    elif fmt == "JPEG":
        from next_wave_visual import jpeg_centimetres

        if group == 0:
            original.convert("L").save(out, "JPEG", quality=93, progressive=True)
        elif group == 1:
            original.convert("CMYK").save(out, "JPEG", quality=94)
        elif group == 2:
            exif = Image.Exif()
            exif[274] = 6
            original.transpose(Image.Transpose.ROTATE_90).save(out, "JPEG", exif=exif, quality=94)
        elif group == 3:
            out.write(jpeg_centimetres(original, bool(variant % 2)))
        else:
            original.convert("RGB").save(out, "JPEG", quality=88, subsampling=2, optimize=True)
        subjects = ("Progressive grayscale", "CMYK colorspace", "Exif orientation on rotated storage",
                    "Centimetre density units", "Chroma subsampling with optimized tables")
    elif fmt == "PNG":
        from PIL.PngImagePlugin import PngInfo

        if group == 0:
            original.convert("1").save(out, "PNG")
        elif group == 1:
            narrow = original.convert("L").point(lambda x: 255 if x > 128 else 0)
            narrow.save(out, "PNG", transparency=255)
        elif group == 2:
            info = PngInfo()
            info.add_itxt("Description", "PRIVATE TRANSPORT DESCRIPTION", lang="en", zip=True)
            original.save(out, "PNG", pnginfo=info)
        elif group == 3:
            original.save(out, "PNG", save_all=True, append_images=[following], duration=[100, 160],
                          disposal=[0, 1], blend=[0, 0])
            pages.append([2, TAIL])
        else:
            original.convert("L").point(lambda n: n * 257, "I").convert("I;16").save(out, "PNG")
        subjects = ("Bilevel IHDR", "Grayscale transparency key", "Compressed international metadata excluded",
                    "Independent APNG frames", "Sixteen-bit grayscale samples")
    elif fmt == "TIFF":
        from next_wave_visual import big_tiff

        if group == 0:
            original.convert("1").save(out, "TIFF", compression="group4")
        elif group == 1:
            original.convert("L").save(out, "TIFF", compression="packbits")
        elif group == 2:
            original.save(out, "TIFF", compression="tiff_lzw", save_all=True, append_images=[following])
            pages.append([2, TAIL])
        elif group == 3:
            out.write(big_tiff([original, following], bool(variant % 2)))
            pages.append([2, TAIL])
        else:
            original.convert("CMYK").save(out, "TIFF", compression="tiff_adobe_deflate")
        subjects = ("Group 4 bilevel compression", "PackBits row encoding", "LZW multiple IFDs",
                    "BigTIFF extended directory offsets", "Deflated separated color samples")
    else:
        from next_wave_visual import webp_unknown_chunk

        if group == 0:
            original.convert("RGB").save(out, "WEBP", lossless=True)
        elif group == 1:
            original.convert("RGB").save(out, "WEBP", quality=89)
        elif group == 2:
            rgba = original.convert("RGBA")
            rgba.putalpha(ImageOps.invert(original.convert("L")).point(lambda x: 255 if x > 125 else 0))
            rgba.save(out, "WEBP", lossless=True)
        elif group == 3:
            out.write(webp_unknown_chunk(original.convert("RGB"), bool(variant % 2)))
        else:
            original.convert("RGB").save(out, "WEBP", lossless=True, save_all=True,
                                         append_images=[following.convert("RGB")], duration=[90, 150])
            pages.append([2, TAIL])
        subjects = ("Lossless VP8L", "Lossy VP8", "Transparent lossless pixels",
                    "Unknown RIFF chunk", "Two independently labelled animation frames")
    data = out.getvalue()
    if fmt == "HEIC":
        assert pillow_heif.open_heif(data).size == original.size
    elif fmt != "TIFF" or group != 3:
        with Image.open(BytesIO(data)) as inspected:
            inspected.load()
            assert inspected.format == fmt and getattr(inspected, "n_frames", 1) == len(pages)
    return data, subjects[group], producer, {
        "page_text": pages, "absent": ["PRIVATE TRANSPORT DESCRIPTION"],
        "shared": [text] if len(pages) == 1 else []}


def pdf(fmt, group, variant):
    from pypdf import PdfReader

    memory = BytesIO()
    width, height = 520 + variant * 13, 595 + variant * 21
    source = Canvas(memory, pagesize=(width, height), invariant=1, pageCompression=variant % 2)
    value = LINES[variant]
    facts = [fact(value, contains=True, page=1)]
    absent = []

    def line(text, x=44, y=480):
        source.setFont("Helvetica", 24)
        source.drawString(x, y, text)

    if group == 0:
        source.setTitle("PRIVATE PDF TITLE")
        line(value)
        absent = ["PRIVATE PDF TITLE"]
    elif group == 1:
        source.saveState()
        source.translate(40 + variant, 500)
        source.scale(1.1, 1.2)
        line(value, 0, 0)
        source.restoreState()
    elif group == 2:
        clipping = source.beginPath()
        clipping.rect(30, 420, 400, 100)
        source.saveState()
        source.clipPath(clipping, stroke=0, fill=0)
        line(value)
        line("EXCLUDED SOURCE LINE", 44, 300)
        source.restoreState()
        absent = ["EXCLUDED SOURCE LINE"]
    elif group == 3:
        line(value)
        source.showPage()
        source.setPageSize((width + 80, height - 70))
        line(TAIL, 76, 300)
        facts.append(fact(TAIL, contains=True, page=2))
    else:
        line(TAIL, 44, 350)
        line(value, 44, 485)
        facts.append(fact(TAIL, contains=True, page=1, same_element=True))
    source.save()
    data = memory.getvalue()
    inspected = PdfReader(BytesIO(data))
    assert len(inspected.pages) == (2 if group == 3 else 1) and value in inspected.pages[0].extract_text()
    return data, (
        "PDF metadata title separate from page text", "Page text transformation matrix",
        "Clipping rectangle excludes text outside it", "Page size changes between ordered pages",
        "Visual line order differs from stream order"
    )[group], "ReportLab with pypdf structural inspection", {"facts": facts, "absent": absent, "shared": [value]}


BUILDERS = dict.fromkeys(("BMP", "GIF", "HEIC", "JPEG", "PNG", "TIFF", "WEBP"), raster) | {"PDF": pdf}
