"""GIF frame and palette fixtures with source-authored visible labels."""

from io import BytesIO
from struct import pack

from PIL import Image, ImageDraw, ImageFont

from fixtures import PairedCase


def indexed(image, palette):
    index = image.convert("L").point(lambda value: 1 if value < 112 else 0)
    index = index.convert("P")
    index.putpalette(palette + [255] * (768 - len(palette)))
    return index


def block(image, palette, *, interlaced=False, location=(0, 0), local=False):
    output = BytesIO()
    indexed(image, palette).save(output, "GIF", optimize=False, interlace=interlaced)
    data = output.getvalue()
    color_length = 3 * (2 << (data[10] & 7))
    start = 13 + color_length
    assert data[start] == 0x2c and data[-1] == 0x3b
    descriptor = bytearray(data[start:start + 10])
    descriptor[1:5] = pack("<HH", *location)
    if local:
        descriptor[-1] |= 0x80 | (data[10] & 7)
    return bytes(descriptor) + (data[13:start] if local else b"") + data[start + 10:-1]


def control(delay, dispose=0, transparency=False, index=0):
    return b"\x21\xf9\x04" + pack("<BHB", (dispose << 2) | int(transparency), delay, index) + b"\0"


def encode(width, height, graphics, global_palette, *, bg=0):
    flags = 0xf7 if global_palette else 0x70
    colors = bytes(global_palette + [255] * (768 - len(global_palette))) if global_palette else b""
    return b"GIF89a" + pack("<HHBBB", width, height, flags, bg, 0) + colors + b"".join(graphics) + b";"


def animated(key, group, probe, alternate):
    from next_wave import specimen
    from next_wave_visual import labels, render

    lines = labels(probe)
    im = render(lines, dimensions=(740, 380))
    w, h = im.size
    white = [255, 255, 255]
    black = [0, 0, 0]
    ink = [44, 27, 82]
    palette = [*white, *black, 230, 232, 220, *white]
    global_palette = palette
    page = [[1, " ".join(lines)]]
    delay = 19 if alternate else 11
    bg = 0
    absent = []

    if group == 1:
        # A valid GCE can name an index even when its transparency flag is clear.
        graphics = [control(delay, index=1), block(im, palette)]
    elif group == 2:
        following = "GLOBAL PALETTE TEXT"
        local_palette = [*white, *ink]
        graphics = [control(delay), block(im, local_palette, local=True),
                    control(19), block(render([following], dimensions=im.size), palette)]
        page.append([2, following])
    elif group == 3:
        bg = 3
        following = "CLEARED PANEL"
        after = render([following], dimensions=(600, 95))
        graphics = [control(delay, dispose=2), block(im, palette),
                    control(14), block(after, palette)]
        page.append([2, following])
    elif group == 4:
        following = "OFFSET ADDITION"
        second = render([following], dimensions=(680, 100))
        graphics = [control(delay), block(im, palette),
                    control(18, transparency=True), block(second, palette, location=(0, h - 103))]
        page.append([2, " ".join([*lines, following])])
    elif group in {5, 6}:
        following = "A DIFFERENT FRAME"
        graphics = [control(delay), block(im, palette),
                    control(31), block(render([following], dimensions=im.size), palette,
                                       interlaced=group == 6, local=group == 6)]
        page.append([2, following])
    elif group == 7:
        plain = b"RETIRED GUIDE"
        extension = (b"\x21\x01\x0c" + pack("<HHHHBBBB", 0, 0, w, h, 8, 12, 1, 0)
                     + bytes([len(plain)]) + plain + b"\0")
        graphics = [extension, control(delay), block(im, palette)]
        absent = [plain.decode()]
    elif group == 8:
        global_palette = []
        graphics = [control(delay), block(im, palette, local=True)]
    elif group == 9:
        frame = block(im, palette)
        graphics = [control(delay), frame, control(31), frame]
        page.append([2, " ".join(lines)])
    elif group == 10:
        following = "ADDED REF NUMBERS"
        overlay = render([following], dimensions=(580, 104))
        graphics = [control(delay), block(im, palette), control(27, transparency=True),
                    block(overlay, palette, location=(0, h - 108))]
        page.append([2, " ".join([*lines, following])])
    elif group == 11:
        following = "NEW FOOTER LABEL"
        overlay = render([following], dimensions=(580, 102))
        graphics = [control(delay), block(im, palette),
                    control(17), block(overlay, palette, location=(0, h - 103))]
        page.append([2, " ".join([*lines, following])])
    elif group in {12, 13, 21, 23}:
        end = {12: "QUEUE CLOSED", 13: "LATE SCHEDULE", 21: "AWAY SCORE", 23: "NEXT TAB"}[group]
        after = render([end, "PUBLISHED STATUS"], dimensions=im.size, origin=74 if alternate else 33)
        graphics = [control(delay), block(im, palette),
                    control(23), block(after, [*white, *ink], local=True)]
        page.append([2, end + " PUBLISHED STATUS"])
    else:
        tails = {
            14: "SOLID SIGNED STATUS", 15: "CLIPPED APPROVAL", 16: "DITHERED MANIFEST",
            17: "R LETTERHEAD", 18: "SINGLE LINE SUMMARY", 19: "FARE REF 47",
            20: "TICKER END", 22: "NEXT RECEIPT",
        }
        text = tails[group]
        y = h - 74
        draw = ImageDraw.Draw(im)
        if group == 14:
            draw.line((28, y, 28, y + 49), fill=(172, 169, 157), width=1)
        elif group == 15:
            draw.rectangle((-20, y - 8, 430, y + 60), outline=(120, 117, 109), width=2)
        elif group == 16:
            for k in range(15, 530, 7):
                draw.point((k, y-4), fill=(110, 103, 117))
        elif group == 18:
            draw.rectangle((601, 0, 722, h - 1), fill=(105, 104, 108))
        elif group == 19:
            draw.rectangle((22, y - 5, 347, y + 53), outline=(100, 100, 121), width=1)
        elif group == 20:
            draw.line((455, y - 5, 455, y + 49), fill=(75, 75, 75), width=3)
        xy = (42 if not alternate else 61, y)
        draw.text(xy, text, font=ImageFont.truetype("arial.ttf", 42), fill="black")
        graphics = [control(delay), block(im, palette)]
        page[0][1] += " " + text
    data = encode(w, h, graphics, global_palette, bg=bg)
    with Image.open(BytesIO(data)) as inspected:
        assert inspected.size == (w, h) and inspected.n_frames == len(page)
        for index in range(inspected.n_frames):
            inspected.seek(index)
            inspected.load()
    subject = f"Verified GIF representation and visible frame labels for group {group + 1}"
    return specimen(key, data, subject, "Pillow indexed frame data and inspected native GIF sub-blocks",
                    page_text=page, absent=absent)


def build(key):
    group, probe = divmod(int(key[-3:]) - 205, 8)
    first = animated(key, group, probe, False)
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": animated(key, group, probe, True)})
    return first


RECIPES = {f"GIF-{n}": build for n in range(213, 397)}
