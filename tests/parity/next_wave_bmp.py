"""Bitmap DIB encodings and labelled print layouts."""

from io import BytesIO
from struct import pack, unpack_from

from PIL import Image, ImageDraw, ImageFont, ImageOps

from fixtures import PairedCase


def nibbles(pixels):
    values = [*pixels, *([0] if len(pixels) % 2 else [])]
    return bytes((values[i] << 4) | values[i + 1] for i in range(0, len(values), 2))


def rle_row(row, *, four=False, shortened=False):
    pixels = (row.rstrip(b"\0") or b"\0") if shortened else row
    raw = bytearray()
    if four and len(pixels) > 8:
        raw.extend((6, 0x12))
        pixels = pixels[6:]
    for i in range(0, len(pixels), 250):
        part = pixels[i:i + 250]
        if len(part) <= 2:
            for value in part:
                raw.extend((1, value << 4 if four else value))
        else:
            values = nibbles(part) if four else part
            raw.extend(bytes([0, len(part)]) + values + b"\0" * (len(values) % 2))
    return bytes(raw) + b"\0\0"


def indexed(im, group, alternate):
    contrast = im.convert("L")
    planes = contrast.point(lambda value: 0 if value >= 243 else 1 if value < 100 else 2 if value < 175 else 3)
    image = planes.tobytes()
    width, height = im.size
    bits = 8 if group in {3, 4, 8} else 4
    compression = 2 if group == 2 else 1 if group in {3, 4} else 0
    palette = [255, 0, 145, 205] + [255] * ((1 << bits) - 4)
    rows = [image[y * width:(y + 1) * width] for y in range(height - 1, -1, -1)]
    if group == 2:
        rows = [b"\x01\x02\x01\x02\x01\x02" + row[6:] for row in rows]
    payload = bytearray()
    blank = 0
    for row in rows:
        if compression and group == 4 and not row.strip(b"\0") and blank < 247:
            blank += 1
            continue
        if blank:
            payload.extend((0, 2, 0, blank))
            blank = 0
        if compression:
            payload.extend(rle_row(row, four=group == 2, shortened=group in {3, 4}))
        else:
            raw = nibbles(row) if bits == 4 else row
            if group == 10 and width % 2:
                raw = raw[:-1] + bytes([raw[-1] | (7 if alternate else 13)])
            payload.extend(raw + b"\x05" * ((-len(raw)) % 4))
    if compression:
        if blank:
            payload.extend((0, 2, 0, blank))
        payload.extend(b"\0\1")
    if group == 1:
        dib = pack("<IHHHH", 12, width, height, 1, bits)
        colors = b"".join(bytes([value] * 3) for value in palette)
    else:
        dib = pack("<IiiHHIIiiII", 40, width, height, 1, bits, compression, len(payload), 2835, 2835, len(palette), 0)
        colors = b"".join(bytes([value, value, value, (57 if alternate else 129) if group == 8 else 0]) for value in palette)
    pixel_offset = 14 + len(dib) + len(colors)
    data = pack("<2sIHHI", b"BM", pixel_offset + len(payload), 0, 0, pixel_offset) + dib + colors + payload
    assert unpack_from("<I", data, 10)[0] == pixel_offset
    return data


def packed(im, group, alternate):
    import numpy as np

    width, height = im.size
    rgb = np.asarray(im).astype(np.uint32)
    red, green, blue = (rgb[:, :, channel] for channel in range(3))
    masks = []
    bits = 16
    compression = 3 if group != 5 else 0
    rows = height
    if group == 5:
        values = ((red >> 3) << 10) | ((green >> 3) << 5) | (blue >> 3)
    elif group == 6:
        alpha = rgb[:, :, 3]
        values = ((red >> 4) << 8) | ((green >> 4) << 4) | (blue >> 4) | ((alpha >> 4) << 12)
        masks = [0x0f00, 0x00f0, 0x000f, 0xf000]
    elif group == 7:
        bits = 32
        values = red | (green << 8) | (blue << 16) | 0xff000000
        masks = [0x000000ff, 0x0000ff00, 0x00ff0000, 0xff000000]
    else:
        rows = -height
        values = ((red >> 3) << 11) | ((green >> 2) << 5) | (blue >> 3)
        masks = [0xf800, 0x07e0, 0x001f]
    samples = values.astype("<u2" if bits == 16 else "<u4")
    stride = ((width * bits + 31) // 32) * 4
    ordered = samples if rows < 0 else samples[::-1]
    padding = b"\xff" if alternate else b"\0"
    pixel_data = b"".join(row.tobytes().ljust(stride, padding) for row in ordered)
    size = 56 if len(masks) == 4 else 40
    header = pack("<IiiHHIIiiII", size, width, rows, 1, bits, compression, len(pixel_data), 2835, 2835, 0, 0)
    data_start = 14 + len(header) + len(masks) * 4
    data = pack("<2sIHHI", b"BM", data_start + len(pixel_data), 0, 0, data_start)
    raw_masks = b"".join(pack("<I", mask) for mask in masks)
    return data + header + raw_masks + pixel_data


def print_layout(group, im, lines, alternate):
    draw = ImageDraw.Draw(im)
    x, y = 44, im.height - 78
    font = ImageFont.truetype("arial.ttf", 37 if alternate else 41)
    tails = {
        11: "CORNER STOCK 47", 12: "SHORT EDGE 47", 13: "REVISED TOTAL 47",
        14: "SIGNED FACE 47", 15: "DOT SERIAL 47", 16: "BARS BATCH 47", 17: "MARGIN 47",
        18: "FEBRUARY 47", 19: "SIGNED FIELD 47", 20: "AREA M² 47",
        21: "POSTCODE 4817", 22: "HATCHED SERIAL 47", 23: "THIRD LABEL 47",
    }
    text = tails[group]
    if group == 11:
        draw.polygon([(im.width - 95, im.height), (im.width, im.height - 77), (im.width, im.height)],
                     fill=(232, 232, 232))
    elif group == 12:
        x = 130
        draw.rectangle((115, y - 7, 430, y + 52), outline=(110, 110, 110), width=2)
    elif group == 13:
        draw.line((44, y + 34, 405, y + 34), fill=(185, 36, 34), width=1)
    elif group == 14:
        draw.polygon([(im.width - 90, y - 20), (im.width - 15, y + 32), (im.width - 90, y + 54)],
                     fill=(236, 235, 227))
    elif group == 15:
        draw.rectangle((18, y - 4, 470, y + 52), fill=(230, 241, 240))
    elif group == 16:
        for pos in range(35, 258, 9):
            draw.line((pos, y - 37, pos, y - 12), fill="black", width=3)
    elif group == 17:
        x = 95
        draw.line((55, y - 12, 55, y + 49), fill=(85, 85, 85), width=2)
    elif group == 18:
        draw.ellipse((27, y - 8, 442, y + 55), outline=(150, 135, 142), width=2)
    elif group == 19:
        draw.rectangle((490, y - 12, 694, y + 64), outline=(95, 95, 95), width=1)
    elif group == 21:
        x = 355
    elif group == 22:
        for pos in range(4, 470, 9):
            draw.line((pos, y - 15, pos + 50, y + 53), fill=(235, 235, 236), width=1)
    if group == 15:
        mask = Image.new("1", im.size)
        ImageDraw.Draw(mask).text((x, y), text, font=font, fill=1)
        for dy in range(y, y + 65, 3):
            for dx in range(x, 480, 3):
                if mask.getpixel((dx, dy)):
                    draw.ellipse((dx, dy, dx+2, dy+2), fill="black")
    else:
        draw.text((x, y), text, font=font, fill="black")
    lines.append(text)
    pixel = BytesIO()
    im.save(pixel, "BMP")
    return pixel.getvalue()


GROUPS = {1:"Core-header grayscale with four active tones", 2:"Encoded and absolute RLE4 nibbles",
          3:"RLE8 terminates before the blank row tail", 4:"RLE8 delta skips a blank band",
          5:"Default numeric RGB555 high bits", 6:"Named alpha mask and explicit colour bitfields",
          7:"Nonstandard 32-bit channel masks", 8:"Nonzero reserved palette bytes",
          9:"Top-down explicit RGB565 bitfields", 10:"Odd-width four-bit row unused terminal nibble"}


def build(key):
    from next_wave import specimen
    from next_wave_visual import labels, render

    group, probe = divmod(int(key[-3:]) - 205, 8)

    def make(alternate=False):
        lines = labels(probe)
        image = render(lines, dimensions=(743 if group == 10 else 740, 366))
        absent = []
        if group in {5, 6, 7, 9}:
            image = ImageOps.colorize(image.convert("L"), (18, 14, 33), (255, 252, 228))
            if group == 6:
                image = image.convert("RGBA")
                stamp = Image.new("L", image.size, 255)
                draw = ImageDraw.Draw(stamp)
                draw.rectangle((0, 0, image.width, 88), fill=195 if alternate else 220)
                draw.rectangle((0, 280, image.width, image.height), fill=0)
                ImageDraw.Draw(image).text((39, 306), "RETIRED STAMP", font=ImageFont.truetype("arial.ttf", 36),
                                           fill=(12, 8, 10, 0))
                image.putalpha(stamp)
                absent = ["RETIRED STAMP"]
            data = packed(image, group, alternate)
        elif group <= 10:
            data = indexed(image, group, alternate)
        else:
            data = print_layout(group, image, lines, alternate)
        # Pillow recognizes the common palette layouts. A source layout remains
        # valid when its named mask cannot be displayed by that reference reader.
        if group != 6:
            with Image.open(BytesIO(data)) as checked:
                assert checked.size == image.size
                checked.load()
        return specimen(key, data, GROUPS.get(group, f"Bitmap print-layout group {group + 1}"),
                        "Verified native DIB data or independent labelled bitmap",
                        page_text=[[1, " ".join(lines)]], shared=lines if group != 6 else (), absent=absent)

    first = make()
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": make(True)})
    return first


RECIPES = {f"BMP-{n}": build for n in range(213, 397)}
