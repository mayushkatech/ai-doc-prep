"""JPEG transport metadata and independently drawn print artifacts."""

from io import BytesIO
from struct import pack, unpack_from

from PIL import Image, ImageDraw, ImageFont, ImageOps

from fixtures import PairedCase


def segment(marker, data):
    return bytes([255, marker]) + pack(">H", len(data) + 2) + data


def dump(image, **options):
    target = BytesIO()
    image.save(target, "JPEG", **options)
    return target.getvalue()


def without_jfif(data):
    assert data[2:4] == b"\xff\xe0" and data[6:11] == b"JFIF\0"
    length = unpack_from(">H", data, 4)[0]
    return data[:2] + data[4 + length:]


def metadata(group, im, alternate):
    if group == 1:
        data = without_jfif(dump(im, quality=95 if alternate else 90))
        with Image.open(BytesIO(data)) as check:
            assert "jfif" not in check.info
    elif group == 2:
        data = dump(im, keep_rgb=True, quality=96 if alternate else 91)
        with Image.open(BytesIO(data)) as check:
            assert check.info["adobe_transform"] == 0 and check.mode == "RGB"
    elif group == 3:
        proof = ImageOps.colorize(im.convert("L"), (32, 12, 23), (250, 236, 217))
        y, cb, cr = ImageOps.invert(proof).convert("YCbCr").split()
        components = Image.merge("CMYK", (ImageOps.invert(y), ImageOps.invert(cb), ImageOps.invert(cr),
                                           Image.new("L", proof.size, 0)))
        encoded = dump(components, quality=96 if alternate else 93)
        tag = encoded.index(b"Adobe") + 11
        assert encoded[tag] == 0
        data = encoded[:tag] + b"\x02" + encoded[tag + 1:]
        with Image.open(BytesIO(data)) as check:
            assert check.info["adobe_transform"] == 2 and check.mode == "CMYK"
            pixel = check.convert("RGB").getpixel((10, 10))
            assert all(abs(want - actual) <= 6 for want, actual in zip(proof.getpixel((10, 10)), pixel))
    elif group == 4:
        from next_wave_visual import render

        preview = render(["DRAFT PROOF"], dimensions=(380, 100))
        old = dump(preview, quality=80 if alternate else 74)
        data = dump(im, quality=92)
        size = unpack_from(">H", data, 4)[0]
        data = data[:4 + size] + segment(224, b"JFXX\0\x10" + old) + data[4 + size:]
        assert b"JFXX\0\x10\xff\xd8" in data
    elif group == 5:
        rotated = im.transpose(Image.Transpose.ROTATE_90 if not alternate else Image.Transpose.ROTATE_270)
        exif = Image.Exif()
        exif[274] = 6 if not alternate else 8
        data = dump(rotated, quality=92, exif=exif.tobytes())
        notes = b'http://ns.adobe.com/xap/1.0/\0<packet>PREVIOUS PHOTOGRAPH</packet>'
        data = data[:2] + segment(225, notes) + data[2:]
        with Image.open(BytesIO(data)) as check:
            assert ImageOps.exif_transpose(check).size == im.size
    elif group == 6:
        data = dump(im, quality=92, comment=b"RETIRED CAPTION" if not alternate else b"RETIRED CAPTION: other time")
        assert b"\xff\xfe" in data and b"RETIRED CAPTION" in data
    elif group == 7:
        grayscale = im.convert("L")
        colored = ImageOps.colorize(grayscale, (170, 8, 22), (255, 250, 250))
        im.paste(colored.crop((0, 20, im.width, 95)), (0, 20))
        data = dump(im, quality=89, subsampling=1 if alternate else 2)
    elif group == 8:
        data = dump(im.convert("L"), quality=93 if alternate else 96)
        with Image.open(BytesIO(data)) as checked:
            assert checked.mode == "L" and checked.width % 8 != 0
    else:
        data = dump(im, progressive=True, quality=93 if alternate else 96)
        entries = [data[i + 4] for i in range(0, len(data) - 5) if data[i:i + 2] == b"\xff\xda"]
        assert 1 in entries and len(entries) > 1
    return data


def printed(group, im, lines, alternate):
    from next_wave_visual import render

    width, height = im.size
    font = lambda value: ImageFont.truetype("arial.ttf", value)
    draw = ImageDraw.Draw(im)
    fore = "black"
    new = None
    if group == 10:
        new = "TYPE NO. A47"
        draw.text((43, height - 65), new, font=font(32 if alternate else 28), fill=fore)
    elif group == 11:
        new = "PAID 47"
        draw.rectangle((26, height - 73, 281, height - 19), fill=(255, 236, 90))
        draw.text((39, height - 69), new, font=font(42), fill=fore)
    elif group == 12:
        new = "APPROVED AT EAST DESK"
        separate = render([new], dimensions=(width, 115))
        im.paste(Image.open(BytesIO(dump(separate, quality=96 if alternate else 82))), (0, height - 115))
    elif group == 13:
        draw.rectangle((width - 110, 17, width - 25, height - 13), outline=(0, 0, 0), width=5 if alternate else 2)
    elif group == 14:
        new = "AMOUNT 47.25"
        for y in range(height - 118, height - 14, 14):
            for x in range(28, 386, 14):
                if (x // 14 + y // 14) % 2:
                    draw.rectangle((x, y, x + 13, y + 13), fill=(245, 232, 193) if alternate else (231, 226, 210))
        draw.text((36, height - 95), new, font=font(43), fill=fore)
    elif group == 15:
        for j in range(45):
            shade = min(255, 217 + j)
            draw.line((width - 62 - j, 11, width - 46 - j, height - 30),
                      fill=(shade, shade, 255 if alternate else shade))
    elif group == 16:
        new = "ORDER 4817"
        for x in range(30, 250, 6 if alternate else 7):
            if x % 5:
                draw.line((x, height - 112, x + 3, height - 79), width=2, fill=fore)
        draw.text((36, height - 72), new, font=font(43), fill=fore)
    elif group == 17:
        new = "TOTAL 47.25"
        draw.text((37, height - 75), new, font=font(43), fill=fore)
        draw.line((37, height - 30, 287, height - 30), fill=fore, width=1 if alternate else 2)
    elif group == 18:
        new = "REVISION APPROVED"
        draw.text((40, height - 77), "DRAFT REVISION", font=font(43), fill=fore)
        draw.rectangle((28, height - 88, 485, height - 18), fill=(231, 231, 255) if alternate else (255, 238, 215))
        draw.text((42, height - 77), new, font=font(43), fill=fore)
    elif group == 19:
        new = "TICKET 4827"
        for y in range(height - 101, height - 11, 4):
            draw.line((19, y, 407, y + 6), fill=(228, 231, 240) if alternate else (232, 232, 232))
        draw.text((36, height - 82), new, font=font(44), fill=fore)
    elif group == 20:
        new = "CAPTION CONTINUES HERE"
        draw.rectangle((35, height - 121, 111, height - 91), outline=(140, 140, 140), width=2)
        draw.text((124 if alternate else 112, height - 83), new, font=font(33), fill=fore)
    elif group == 21:
        draw.line((width - 85, 30, width - 85, height - 30), fill=fore, width=1 if alternate else 2)
    elif group == 22:
        new = "APPENDIX A"
        draw.rectangle((360, height - 93, width - 22, height - 16), outline=(130, 130, 130), width=2)
        draw.text((385, height - 78), new, font=font(44), fill=fore)
    else:
        new = "ÉTAT OUEST"
        draw.text((39, height - 76), new, font=font(45 if alternate else 42), fill=fore)
    if new:
        lines.append(new)
    return dump(im, quality=95 if alternate else 88)


SUBJECTS = {
    1: "Baseline JPEG without the optional JFIF APP0",
    2: "Adobe RGB JPEG with no YCbCr transform",
    3: "Four-component JPEG holds native YCCK samples and the Adobe transform",
    4: "JFXX preview has its own distinct revision",
    5: "EXIF orientation coexists with a second APP1 packet",
    6: "JPEG comment contains a record absent from decoded pixels",
    7: "Subsampled red text sits ahead of adjacent black lines",
    8: "One-component monochrome image ends on a partial MCU",
    9: "Progressive JPEG includes individual component scans",
    10: "Small item-code font follows larger report text",
    11: "Black serial number on a separate yellow sticker",
    12: "Independently encoded panels share a JPEG contact sheet",
    13: "High-contrast print border causes compression ringing beside content",
    14: "Small amount remains intact over a checker pattern",
    15: "Glossy edge highlight remains outside document text",
    16: "Printed identifier survives adjacent bars",
    17: "Amount underlined close to decimal punctuation",
    18: "Final overprint replaces the earlier revision label",
    19: "Printed ticket survives fine interference lines",
    20: "Caption continuation follows a figure corner",
    21: "Thin vertical separator supplies no independent characters",
    22: "A second small slip keeps its own printed identifying label",
    23: "Separate French and English labels retain their spelling",
}


def build(key):
    from next_wave import specimen
    from next_wave_visual import labels, render

    group, probe = divmod(int(key[-3:]) - 205, 8)

    def make(alternate=False):
        lines = labels(probe)
        image = render(lines, dimensions=(743 if group == 8 else 740, 430))
        data = metadata(group, image, alternate) if group < 10 else printed(group, image, lines, alternate)
        with Image.open(BytesIO(data)) as checked:
            checked.load()
        return specimen(key, data, SUBJECTS[group], "Pillow JPEG with verified metadata or labelled print art",
                        page_text=[[1, " ".join(lines)]], shared=lines,
                        absent={4: ["DRAFT PROOF"], 5: ["PREVIOUS PHOTOGRAPH"],
                                6: ["RETIRED CAPTION"], 18: ["DRAFT REVISION"]}.get(group, []))

    first = make()
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": make(True)})
    return first


RECIPES = {f"JPEG-{205 + group*8 + probe}": build for group in SUBJECTS for probe in range(8)}
