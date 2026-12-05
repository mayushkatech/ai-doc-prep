"""Independently laid-out print scans with format-specific representation checks."""

from dataclasses import replace
from io import BytesIO
from struct import pack
from zlib import crc32

from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin

from fieldwork_track import fact


def printed(values, *, mode="RGB", size=(721, 401), foreground="black", background="white"):
    image = Image.new(mode, size, background)
    label = ImageDraw.Draw(image)
    for index, value in enumerate(values):
        font = ImageFont.truetype("verdana.ttf", 43 if index < 2 else 37)
        label.text((49, 42 + 105 * index), value, fill=foreground, font=font)
    return image


def chunk(kind, value):
    return pack(">I", len(value)) + kind + value + pack(">I", crc32(kind + value))


def png_holdout(key):
    from next_wave import specimen

    number = int(key[-3:])
    lines = ["DOCK TRIP 216", "RETURN AUTHORITY"]
    absent, extra = [], b""
    picture = printed(lines)
    output = BytesIO()
    options = {}
    if number == 397:
        picture = printed(lines, mode="L", foreground=23, background=190)
        options["transparency"] = 190
    elif number == 398:
        picture = picture.convert("RGBA")
        extra = chunk(b"sBIT", b"\x06\x07\x06\x08")
    elif number == 399:
        lines.append("DOCK TRIP 216")
        picture = ImageOps.colorize(printed(lines, mode="L").convert("L"), (37, 35, 58), (228, 230, 237))
        extra = chunk(b"gAMA", pack(">I", 48210)) + chunk(b"cHRM", pack(">8I", 31000, 32900, 64000, 33000, 30000, 60000, 15000, 6000))
    elif number == 400:
        picture = picture.convert("RGBA")
        next_label = printed(["OPEN FOR RETURN"], mode="RGBA", background=(0, 0, 0, 0), foreground=(0, 0, 0, 210), size=(721, 401))
        overlay = Image.new("RGBA", picture.size)
        overlay.paste(next_label.crop((0, 0, 721, 120)), (0, 220))
        options.update(save_all=True, append_images=[overlay], blend=[0, 1], disposal=[0, 0], duration=[120, 140])
    elif number == 401:
        info = PngImagePlugin.PngInfo()
        info.add_itxt("Batch", "RETIRED FILE 935", zip=True, lang="en")
        options["pnginfo"] = info
        lines.append("LATER ITEM 219")
        picture = printed(lines)
        absent = ["RETIRED FILE 935"]
    elif number == 402:
        picture = printed(lines, mode="1", foreground=1, background=0)
        ImageDraw.Draw(picture).rectangle((21, 24, 658, 211), outline=1, width=2)
    elif number == 403:
        lines.append("RELEASED 830")
        picture = printed(lines).convert("RGBA")
        stamp = printed(["ARCHIVED 839"], mode="RGBA", background=(0, 0, 0, 0))
        shadow = stamp.crop((30, 0, 691, 120))
        shadow.putalpha(0)
        picture.alpha_composite(shadow, (30, 205))
        absent = ["ARCHIVED 839"]
    else:
        cover = printed(["EXTERNAL COVER"], mode="1")
        first = printed(lines, mode="1")
        last = printed(["SECOND FRAME 230"], mode="1")
        options.update(save_all=True, append_images=[first, last], default_image=True, duration=[120, 160])
        picture = cover
        absent = ["EXTERNAL COVER"]
    picture.save(output, "PNG", **options)
    raw = output.getvalue()
    if extra:
        raw = raw[:33] + extra + raw[33:]
    pages = [[1, " ".join(lines)]]
    if number == 400:
        pages.append([2, " ".join([*lines, "OPEN FOR RETURN"])])
    elif number == 404:
        pages.append([2, "SECOND FRAME 230"])
    with Image.open(BytesIO(raw)) as verify:
        assert verify.width == 721
        if number == 404:
            assert verify.info.get("default_image") and verify.n_frames == 3 and raw[24] == 1
    return specimen(key, raw, "Held-out PNG dispatch form", "Independent Verdana text source and labelled PNG structure",
                    page_text=pages, absent=absent)


def tiff_holdout(key):
    import numpy as np
    import tifffile
    from next_wave import specimen

    number = int(key[-3:])
    first = ["DISPATCH LOG 527", "REVIEW BEGINS"]
    later = ["LATER MANIFEST 529"]
    output = BytesIO()
    a = printed(first)
    b = printed(later)
    if number in {397, 401, 403, 404}:
        if number == 404:
            first = ["PAGE LABEL THIRTY", "DISPATCH 527"]
            later = ["PAGE LABEL FIVE", "DISPATCH 529"]
            a = printed(first, foreground=(0, 0, 50))
            b = printed(later, foreground=(74, 0, 8))
        with tifffile.TiffWriter(output, bigtiff=number == 397, byteorder=">" if number == 397 else "<") as writer:
            if number == 401:
                index = (np.asarray(a.convert("L")) > 110).astype(np.uint8)
                palette = np.zeros((3, 256), dtype=np.uint16)
                palette[:, 1] = 65535
                writer.write(index, photometric="palette", colormap=palette, metadata=None)
                writer.write(np.asarray(b.convert("L")), photometric="minisblack", metadata=None)
            elif number == 404:
                for drawing in (a, b):
                    writer.write(np.moveaxis(np.asarray(drawing), -1, 0), photometric="rgb", planarconfig="separate", metadata=None)
            else:
                writer.write(np.asarray(a), tile=(128, 128) if number == 403 else None, photometric="rgb", metadata=None)
                writer.write(np.asarray(b), rowsperstrip=17, photometric="rgb", metadata=None)
    elif number in {398, 399}:
        a = a.convert("1", dither=Image.Dither.NONE)
        a.save(output, "TIFF", compression="group4" if number == 398 else "group3", tiffinfo={266: 2 if number == 398 else 1})
    elif number == 400:
        a = a.convert("RGBA")
        ImageDraw.Draw(a).rectangle((21, 259, 525, 352), fill=(202, 160, 89, 95))
        tifffile.imwrite(output, np.asarray(a), photometric="rgb", extrasamples="unassalpha", metadata=None)
    else:
        first.append("SIGNED SERIAL 8109")
        printed(first).save(output, "TIFF", compression="jpeg", quality=93)
    raw = output.getvalue()
    with tifffile.TiffFile(BytesIO(raw)) as verify:
        index = len(verify.pages)
        if number == 397:
            assert verify.is_bigtiff and verify.byteorder == ">"
        elif number == 403:
            assert verify.pages[0].is_tiled and not verify.pages[1].is_tiled
        elif number == 404:
            assert verify.pages[0].planarconfig == 2
    pages = [[1, " ".join(first)]]
    if index == 2:
        pages.append([2, " ".join(later)])
    case = specimen(key, raw, "Held-out TIFF delivery scan", "Independent print layout and inspected TIFF directories", page_text=pages)
    if number == 402:
        from next_wave_workflows import bundle

        return bundle(key, [("signed.tiff", replace(case, gold={**case.gold,
                       "facts": [fact("SIGNED SERIAL 8109", contains=True, page=1, method="ocr")]}))], recover=True)
    return case


RECIPES = {f"{fmt}-{number}": recipe for fmt, recipe in [("PNG", png_holdout), ("TIFF", tiff_holdout)]
           for number in range(397, 405)}
