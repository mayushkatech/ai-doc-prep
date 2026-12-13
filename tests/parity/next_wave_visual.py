"""Native pilot specimens with independently checked raster and PDF features."""

from io import BytesIO
from struct import pack

from fieldwork_track import fact
from fixtures import PairedCase
from PIL import Image, ImageDraw, ImageFont


def render(lines, *, dimensions=(740, 326), origin=33):
    image = Image.new("RGB", dimensions, "white")
    font = ImageFont.truetype("arial.ttf", 46)
    draw = ImageDraw.Draw(image)
    for row, value in enumerate(lines):
        draw.text((origin, 28 + row * 69), value, font=font, fill="black")
    return image


def bmp_core(image, alternate):
    image = image.convert("1")
    stride = ((image.width + 31) // 32) * 4
    size = (image.width + 7) // 8
    pixels = image.tobytes()
    data = b"".join(pixels[i:i + size].ljust(stride, b"\0")
                    for i in range((image.height - 1) * size, -1, -size))
    if alternate:
        # Swap palette entries and every index, preserving visible pixels.
        palette = b"\xff" * 3 + b"\x00" * 3
        data = bytes(c ^ 255 for c in data)
    else:
        palette = b"\0" * 3 + b"\xff" * 3
    core = pack("<IHHHH", 12, image.width, image.height, 1, 1)
    offset = 14 + len(core) + len(palette)
    blob = pack("<2sIHHI", b"BM", offset + len(data), 0, 0, offset) + core + palette + data
    with Image.open(BytesIO(blob)) as decoded:
        assert decoded.convert("1").tobytes() == pixels
    return blob


def gif87(image, alternate):
    gray = image.convert("L")
    indexed = gray.quantize(colors=8 if alternate else 16)
    buf = BytesIO()
    indexed.save(buf, "GIF", optimize=False)
    data = buf.getvalue()
    assert data.startswith(b"GIF87a") and b"\x21\xf9" not in data
    return data


def heic_grid(image, alternate):
    import pillow_heif
    from visual_track_heic import atoms, heic_scan

    if alternate:
        # This is deliberately a different valid tile cut across the source
        # label, so the control can catch a decoder that assumes 256 samples.
        stream = BytesIO()
        pillow_heif.from_pillow(image).save(stream, quality=92, tile_size=128)
        data = stream.getvalue()
    else:
        data = heic_scan(1, image)
    metadata = dict(atoms(data))[b"meta"]
    contents = dict(atoms(metadata[4:]))
    assert b"grid" in contents[b"iinf"]
    idat = contents[b"idat"]
    assert len(idat) == 8 and idat[2] > 0 and idat[3] > 0
    decoded = pillow_heif.open_heif(data)[0]
    assert decoded.size == image.size
    return data


def jpeg_centimetres(image, alternate):
    output = BytesIO()
    image.save(output, "JPEG", quality=94, dpi=(254, 254))
    data = output.getvalue()
    start = data.index(b"JFIF\0")
    density = pack(">BHH", 2, 100, 110 if alternate else 100)
    data = data[:start + 7] + density + data[start + 12:]
    with Image.open(BytesIO(data)) as decoded:
        assert decoded.info["jfif_unit"] == 2
        assert decoded.info["jfif_density"] == (100, 110 if alternate else 100)
    return data


def png_transparency(image, alternate, discarded):
    key = 170 if alternate else 164
    canvas = Image.new("L", image.size, 232)
    ink = image.convert("L").point(lambda c: 255 - c)
    canvas.paste(0, mask=ink)
    phase = Image.new("1", image.size)
    ImageDraw.Draw(phase).text((60, image.height - 56), discarded, fill=1,
                               font=ImageFont.truetype("arial.ttf", 38))
    canvas.paste(key, mask=phase)
    output = BytesIO()
    canvas.save(output, "PNG", transparency=key)
    data = output.getvalue()
    with Image.open(BytesIO(data)) as decoded:
        assert decoded.mode == "L" and decoded.info["transparency"] == key
        values = set(decoded.getdata())
        assert key in values and 0 in values
    return data


def big_tiff(images, alternate):
    import numpy as np
    import tifffile

    output = BytesIO()
    with tifffile.TiffWriter(output, bigtiff=True, byteorder=">" if alternate else "<") as writer:
        for image in images:
            writer.write(np.asarray(image.convert("L")), photometric="minisblack",
                         metadata=None)
    data = output.getvalue()
    with tifffile.TiffFile(BytesIO(data)) as decoded:
        assert decoded.is_bigtiff and len(decoded.pages) == len(images)
        assert all(page.shape == (im.height, im.width) for page, im in zip(decoded.pages, images))
    return data


def webp_unknown_chunk(image, alternate):
    output = BytesIO()
    image.save(output, "WEBP", lossless=True)
    data = output.getvalue()
    assert data[12:16] == b"VP8L"
    width, height = image.size
    canvas = b"\0" * 4 + (width-1).to_bytes(3, "little") + (height-1).to_bytes(3, "little")
    vp8x = b"VP8X" + pack("<I", len(canvas)) + canvas
    raw = b"approval code" if alternate else b"review note"
    unknown = b"TEST" + pack("<I", len(raw)) + raw + b"\0" * (len(raw) % 2)
    tail = b"WEBP" + vp8x + unknown + data[12:]
    data = b"RIFF" + pack("<I", len(tail)) + tail
    with Image.open(BytesIO(data)) as inspected:
        assert inspected.size == image.size and inspected.convert("RGB").tobytes() == image.tobytes()
    return data


def labels(probe):
    first = "MANIFEST ALPHA"
    return {
        0: [first, "SIGNED TODAY"],
        1: [first, "MANIFEST DELTA", "SIGNED TODAY"],
        2: [first, "CONTROL COPY", first],
        3: [first, "READABLE COPY"],
        4: ["FORMER HEADER", first, "FOLLOWING RECORD"],
        5: [first, "FINAL REVISION"],
        6: ["LEADING ENTRY", first, "LAST LABEL"],
        7: ["LOCAL RECORD", first, "OTHER RECORD"],
    }[probe]


def page_facts(lines, page=1, *, ocr=True):
    counts = {line: lines.count(line) for line in lines}
    return [fact(line, page=page, method="ocr" if ocr else None, count=counts[line]) for line in lines]


def tagged_pdf(key, probe, alternate):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import (
        ArrayObject,
        BooleanObject,
        DictionaryObject,
        NameObject,
        NumberObject,
    )
    from reportlab.pdfgen.canvas import Canvas

    lines = labels(probe)
    output = BytesIO()
    canvas = Canvas(output, pagesize=(480, 620), invariant=1)
    canvas.setFont("Helvetica", 25)
    order = list(range(len(lines)))
    for i in order if alternate else reversed(order):
        canvas.addLiteral(f"/P <</MCID {i}>> BDC")
        canvas.drawString(45, 520 - 65 * i, lines[i])
        canvas.addLiteral("EMC")
    canvas.save()

    def dictionary(**items):
        return DictionaryObject({NameObject("/" + name): value for name, value in items.items()})

    writer = PdfWriter(clone_from=BytesIO(output.getvalue()))
    page = writer.pages[0]
    page[NameObject("/StructParents")] = NumberObject(0)
    tree = dictionary(Type=NameObject("/StructTreeRoot"))
    tree_ref = writer._add_object(tree)
    children = ArrayObject()
    for i in order:
        ref = writer._add_object(dictionary(Type=NameObject("/StructElem"), S=NameObject("/P"),
                                            K=NumberObject(i), P=tree_ref, Pg=page.indirect_reference))
        children.append(ref)
    tree[NameObject("/K")] = children
    tree[NameObject("/ParentTree")] = writer._add_object(dictionary(Nums=ArrayObject([NumberObject(0), children])))
    tree[NameObject("/ParentTreeNextKey")] = NumberObject(1)
    writer.root_object.update(dictionary(StructTreeRoot=tree_ref, MarkInfo=dictionary(Marked=BooleanObject(True))))
    result = BytesIO()
    writer.write(result)
    data = result.getvalue()
    inspected = PdfReader(BytesIO(data))
    assert [ref.get_object()["/K"] for ref in inspected.root_object["/StructTreeRoot"]["/K"]] == order
    assert all(f"/MCID {i}".encode() in inspected.pages[0].get_contents().get_data() for i in order)
    return data, page_facts(lines, ocr=False), lines, []


def make_image(key, fmt, probe, alternate):
    lines = labels(probe)
    size = (741 if probe == 6 else 740, 326)
    image = render(lines, dimensions=size, origin=211 if probe == 6 else 33)
    absent = []
    if fmt == "BMP":
        data = bmp_core(image, alternate)
    elif fmt == "GIF":
        data = gif87(image, alternate)
    elif fmt == "HEIC":
        data = heic_grid(image, alternate)
    elif fmt == "JPEG":
        data = jpeg_centimetres(image, alternate)
    elif fmt == "PNG":
        absent = ["DRAFT BACKGROUND"]
        data = png_transparency(image, alternate, absent[0])
    elif fmt == "TIFF":
        later = ["EXTRA PRINTED PAGE"]
        data = big_tiff([image, render(later)], alternate)
        return data, [*page_facts(lines), *page_facts(later, page=2)], [*lines, *later], absent
    else:
        data = webp_unknown_chunk(image, alternate)
    return data, page_facts(lines), lines, absent


SUBJECTS = {
    "BMP": ("OS/2 core DIB with three-byte palette", "Independent core DIB writer"),
    "GIF": ("GIF87a labelled scan with no graphics control extension", "Pillow indexed GIF"),
    "HEIC": ("HEIF grid with partially covered right and bottom tiles", "libheif tiled encoder"),
    "JPEG": ("JFIF density specified in centimetres", "Pillow JPEG with validated JFIF density"),
    "PDF": ("Tagged paragraphs whose rendering commands are out of order", "ReportLab plus pypdf tag writer"),
    "PNG": ("One grayscale transparency key beside opaque tones", "Pillow grayscale plus tRNS"),
    "TIFF": ("BigTIFF pages using extended directory offsets", "tifffile 64-bit IFD writer"),
    "WEBP": ("Extended WebP with a valid unrecognized chunk", "Pillow WebP with verified RIFF structure"),
}


def build(key):
    from next_wave import specimen

    fmt, number = key.split("-")
    probe = (int(number) - 205) % 8
    subject, producer = SUBJECTS[fmt]

    def make(alternate=False):
        if fmt == "PDF":
            data, facts, shared, absent = tagged_pdf(key, probe, alternate)
        else:
            data, facts, shared, absent = make_image(key, fmt, probe, alternate)
        options = {"facts": facts}
        if fmt == "PNG":
            options = {"page_text": [[1, " ".join(shared)]]}
        return specimen(key, data, subject, producer, absent=absent,
                        shared=() if fmt in {"GIF", "TIFF"} else shared, **options)

    primary = make()
    if probe == 3:
        return PairedCase(key, {"original": primary, "alternate": make(True)})
    return primary


RECIPES = {f"{fmt}-{number}": build for fmt in SUBJECTS
           for number in (range(221, 229) if fmt == "WEBP" else range(205, 213))}
