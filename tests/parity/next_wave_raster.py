"""Additional independently inspected PNG and TIFF representations."""

from io import BytesIO
from struct import pack, unpack_from

from PIL import Image, ImageDraw, ImageFont, ImageOps, PngImagePlugin

from fixtures import PairedCase


def native_png_chunks(data):
    offset = 8
    while offset < len(data):
        size = unpack_from(">I", data, offset)[0]
        yield data[offset + 4:offset + 8], data[offset + 8:offset + 8 + size]
        offset += size + 12


def png(key, group, probe, alternate):
    from next_wave import specimen
    from next_wave_visual import labels, render
    from visual_track_codecs import chunk

    lines = labels(probe)
    fmt = "PNG"
    im = render(lines, dimensions=(743 if group == 11 else 740, 370))
    out = BytesIO()
    labels_by_page = [[1, " ".join(lines)]]
    absent = []
    if group >= 12:
        return png_layout(key,group,probe,alternate)
    if group == 1:
        rgba = im.convert("RGBA")
        rgba.save(out, fmt)
        raw = out.getvalue()
        data = raw[:33] + chunk(b"sBIT", bytes([5, 5, 6, 8] if alternate else [6, 6, 6, 8])) + raw[33:]
        assert b"sBIT" in dict(native_png_chunks(data))
    elif group == 2:
        im = ImageOps.colorize(im.convert("L"), (6, 12, 16), (220, 235, 235))
        im.save(out, fmt)
        raw = out.getvalue()
        gamma = chunk(b"gAMA", pack(">I", 43000 if alternate else 45455))
        chrom = chunk(b"cHRM", pack(">8I", 31270, 32900, 64000, 33000, 30000, 60000, 15000, 6000))
        data = raw[:33] + gamma + chrom + raw[33:]
        assert {b"gAMA", b"cHRM"} <= dict(native_png_chunks(data)).keys()
    elif group == 3:
        cover = render(["PREVIEW COVER"], dimensions=im.size)
        after = render(["FILING IS CLOSED"], dimensions=im.size)
        cover.save(out, fmt, save_all=True, append_images=[im, after], default_image=True,
                   duration=[85, 150] if alternate else [90, 120], loop=0)
        data = out.getvalue()
        with Image.open(BytesIO(data)) as check:
            assert check.info["default_image"] and check.n_frames == 3
        labels_by_page.append([2, "FILING IS CLOSED"])
        absent = ["PREVIEW COVER"]
    elif group in {4, 5, 6}:
        width, height = im.size
        first = render(lines, dimensions=im.size).convert("RGBA")
        start = first.copy()
        visible = "PUBLISHED BALANCE"
        next_im = Image.new("RGBA", im.size)
        ink = (0, 0, 0, 230 if alternate else 255)
        draw = ImageDraw.Draw(next_im)
        draw.text((31, height - 80), visible, font=ImageFont.truetype("arial.ttf", 42), fill=ink)
        if group == 4:
            first.save(out, fmt, save_all=True, append_images=[next_im],
                       duration=110, loop=0, disposal=[0, 0], blend=[0, 0])
            labels_by_page.append([2, visible])
        elif group == 5:
            first.save(out, fmt, save_all=True, append_images=[next_im],
                       duration=110, loop=0, disposal=[0, 0], blend=[0, 1])
            labels_by_page.append([2, " ".join([*lines, visible])])
        else:
            changed = render(["DRAFT INSPECTION"], dimensions=im.size).convert("RGBA")
            first.save(out, fmt, save_all=True, append_images=[changed, next_im],
                       duration=110, loop=0, disposal=[0, 2, 0], blend=[0, 0, 1])
            labels_by_page += [[2, "DRAFT INSPECTION"], [3, " ".join([*lines, visible])]]
        data = out.getvalue()
        with Image.open(BytesIO(data)) as checked:
            assert checked.n_frames == len(labels_by_page)
            checked.seek(0)
            assert checked.convert("RGBA").tobytes() == start.tobytes()
    elif group == 7:
        backdrop = (242, 233, 224) if alternate else (245, 234, 220)
        im = ImageOps.colorize(im.convert("L"), "black", backdrop)
        im.save(out, fmt, transparency=backdrop)
        data = out.getvalue()
    elif group == 8:
        meta = PngImagePlugin.PngInfo()
        witness = "FORMER AUTHORIZATION"
        meta.add_itxt("Description", witness, lang="en", zip=not alternate)
        im.save(out, fmt, pnginfo=meta)
        data = out.getvalue()
        absent = [witness]
    elif group == 9:
        im = ImageOps.invert(im.convert("L")).convert("1", dither=Image.Dither.NONE)
        im.save(out, fmt, optimize=alternate)
        data = out.getvalue()
    elif group == 10:
        rgba = im.convert("RGBA")
        draft = "OBSOLETE PRINT"
        draw = ImageDraw.Draw(rgba)
        draw.text((33, im.height - 75), draft, font=ImageFont.truetype("arial.ttf", 42), fill="black")
        layer = Image.new("L", im.size, 255)
        ImageDraw.Draw(layer).rectangle((0, im.height - 80, im.width, im.height), fill=0)
        if alternate:
            ImageDraw.Draw(layer).rectangle((0, im.height - 83, im.width, im.height), fill=0)
        rgba.putalpha(layer)
        rgba.save(out, fmt)
        data = out.getvalue()
        absent = [draft]
    else:
        im = im.convert("1", dither=Image.Dither.NONE)
        im.save(out, fmt, optimize=alternate)
        data = out.getvalue()
        assert im.width % 8 == 7 and dict(native_png_chunks(data))[b"IHDR"][8] == 1
    with Image.open(BytesIO(data)) as checked:
        assert checked.size == im.size
        checked.load()
    titles = {
        1: "RGBA PNG with verified significant-bit metadata",
        2: "PNG with nonlinear gamma and declared chromaticity",
        3: "APNG with a default image outside the animation sequence",
        4: "APNG source blend clears the previous image",
        5: "APNG over blend preserves previous visible content",
        6: "APNG restores the earlier canvas before the third frame",
        7: "Truecolor PNG with one transparent sample value",
        8: "PNG contains a text descriptor absent from the rendered image",
        9: "Bilevel PNG printed white against a black surround",
        10: "RGBA alpha masks a distinct obsolete line",
        11: "Odd-width packed grayscale PNG with a partial terminal byte",
    }
    return specimen(key, data, titles[group], "Pillow and verified PNG chunks", absent=absent,
                    page_text=labels_by_page, shared=lines if group not in {3, 4, 5, 6} else ())


def tiff(key, group, probe, alternate):
    from next_wave import specimen
    from next_wave_visual import labels, render
    import numpy as np
    import tifffile

    lines = labels(probe)
    first = render(lines)
    buffer = BytesIO()
    labels_by_page = [[1, " ".join(lines)]]
    if group >= 10:
        return tiff_layout(key,group,probe,alternate)
    if group == 1:
        image = first.convert("1")
        image.save(buffer, "TIFF", compression="group4",
                   tiffinfo={266: 1 if alternate else 2})
        data = buffer.getvalue()
        with tifffile.TiffFile(BytesIO(data)) as check:
            assert check.pages[0].tags["FillOrder"].value == (1 if alternate else 2)
    elif group == 2:
        first.convert("1").save(buffer, "TIFF", compression="group3",
                                dpi=(200, 200) if alternate else (300, 300))
        data = buffer.getvalue()
        with tifffile.TiffFile(BytesIO(data)) as check:
            assert check.pages[0].compression == 3
    elif group == 3:
        colored = ImageOps.colorize(first.convert("L"), (8, 14, 80), (255, 255, 212))
        array = np.asarray(colored)
        if not alternate:
            array = np.moveaxis(array, -1, 0)
        tifffile.imwrite(buffer, array, photometric="rgb", planarconfig="contig" if alternate else "separate")
        data = buffer.getvalue()
    elif group == 4:
        array = (np.asarray(first.convert("L")).astype(np.uint16) // 4).astype(np.uint8)
        shades = np.linspace(0, 65535, 64, dtype=np.uint16)
        colormap = np.tile(np.pad(shades, (0, 192), constant_values=65535), (3, 1))
        if alternate:
            colormap[1, 62:] = 60000
        tifffile.imwrite(buffer, array, photometric="palette", colormap=colormap, metadata=None)
        data = buffer.getvalue()
    elif group in {5, 6}:
        foreground = first.convert("RGBA")
        recolored = Image.new("RGBA", first.size, (0, 0, 0, 0))
        mask = ImageOps.invert(first.convert("L"))
        recolored.paste((5, 14, 70, 210 if alternate else 180), mask=mask)
        pixels = np.asarray(recolored)
        if group == 6:
            pixels = np.array(recolored, copy=True)
            pixels[:, :, :3] = (pixels[:, :, :3].astype(np.uint16) * pixels[:, :, 3:] // 255).astype(np.uint8)
        assert foreground.size == recolored.size
        tifffile.imwrite(buffer, pixels, photometric="rgb", extrasamples=["ASSOCALPHA" if group == 6 else "UNASSALPHA"])
        data = buffer.getvalue()
    elif group == 7:
        transformed = first.transpose(Image.Transpose.TRANSPOSE)
        tifffile.imwrite(buffer, np.asarray(transformed), photometric="rgb",
                         extratags=[(274, "H", 1, 5 if not alternate else 5, False)],
                         rowsperstrip=60 if alternate else 77)
        data = buffer.getvalue()
    elif group == 8:
        indexed = np.asarray(first.convert("L"))
        cmap = np.tile(np.arange(256, dtype=np.uint16) * 257, (3, 1))
        with tifffile.TiffWriter(buffer) as writer:
            writer.write(indexed, photometric="palette", colormap=cmap, metadata=None)
            writer.write(np.asarray(render(["NEXT PRINTED PAGE"]).convert("L")), photometric="minisblack",
                         metadata=None, compression="deflate" if alternate else None)
        data = buffer.getvalue()
        labels_by_page.append([2, "NEXT PRINTED PAGE"])
    else:
        first.save(buffer, "TIFF", compression="jpeg", quality=95 if alternate else 87)
        data = buffer.getvalue()
        with tifffile.TiffFile(BytesIO(data)) as check:
            assert check.pages[0].compression == 7
    with Image.open(BytesIO(data)) as inspected:
        inspected.load()
    titles = {1: "Reversed bit-fill order on a bilevel TIFF scan", 2: "Bilevel Group 3 fax image",
              3: "Separate RGB planes in TIFF", 4: "TIFF palette with 16-bit entries",
              5: "Unassociated alpha preserves display contrast", 6: "Associated alpha preserves strokes and display",
              7: "TIFF display transposes a nonsquare image", 8: "TIFF pages change from palette to grayscale",
              9: "JPEG-coded TIFF preserves its printed labels"}
    return specimen(key, data, titles[group], "Independently inspected TIFF writer", page_text=labels_by_page)


def png_layout(key, group, probe, alternate):
    from next_wave import specimen
    from next_wave_visual import labels, render

    lines = labels(probe)
    size = (740, 390)
    image = render(lines, dimensions=size)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 43 if not alternate else 41)
    tail = {
        12:"FOOTER NAME",13:"ACTIVE STATUS",14:"SIGNED IN INK",15:"CURRENT PANEL",
        16:"SHIPPING CODE 47",17:"GREEN TOTAL 47",18:"EDGE SERIAL 47",19:"NARROW ITEM 47",
        20:"SUBTOTAL 47",21:"PIN INDEX 47",22:"RIGHT PANEL 47",23:"ROTATED FORM 47",
    }[group]
    exclude = []
    if group == 12:
        for x in range(35,696,19):
            draw.line((x,302,x+8,302),fill=(150,150,150),width=2)
    elif group == 13:
        image = ImageOps.invert(image)
        draw = ImageDraw.Draw(image)
        draw.rectangle((23,306,681,380),fill=(45,49,53))
    elif group == 14:
        image = image.convert("RGBA")
        draw = ImageDraw.Draw(image)
        draw.rectangle((24,303,627,380),fill=(232,240,255,128))
    elif group == 15:
        draw.rounded_rectangle((26,302,703,379),radius=12,outline=(55,105,190),width=2)
        draw.rectangle((494,303,680,379),fill=(241,242,246))
    elif group == 16:
        watermark=render(["ARCHIVED"],dimensions=(270,87)).rotate(-15,expand=True,fillcolor="white")
        watermark=ImageOps.colorize(watermark.convert("L"),(251,251,251),(255,255,255))
        image.paste(watermark,(417,215))
        exclude = ["ARCHIVED"]
    elif group == 17:
        draw.ellipse((16,322,29,335),fill=(35,125,43))
        draw.ellipse((510,322,525,335),fill=(171,55,51))
    elif group == 18:
        draw.rectangle((20,312,665,372),outline=(80,80,80),width=1)
    elif group == 19:
        font = ImageFont.truetype("arial.ttf", 35 if alternate else 32)
    elif group == 20:
        for x in range(20,712,15):
            draw.line((x,301,x+8,301),fill="black",width=1)
    elif group == 21:
        for x in (40,50,60):
            draw.ellipse((x,309,x+1,310),fill=(185,185,185))
    elif group == 22:
        draw.rectangle((361,306,719,378),outline=(140,140,140),width=1)
    x = 369 if group==22 else 37
    draw.text((x,317),tail,fill="white" if group==13 else "black",font=font)
    lines.append(tail)
    options = {}
    if group==23:
        image=image.transpose(Image.Transpose.ROTATE_90)
        exif=Image.Exif()
        exif[274]=6
        options["exif"] = exif.tobytes()
    output=BytesIO()
    image.save(output,"PNG",optimize=alternate, **options)
    raw=output.getvalue()
    with Image.open(BytesIO(raw)) as inspected:
        assert ImageOps.exif_transpose(inspected).size==size
    return specimen(key,raw,f"Labelled PNG layout group {group+1}","Independent layout and Pillow",
                    page_text=[[1," ".join(lines)]],absent=exclude,shared=lines)


def tiff_layout(key,group,probe,alternate):
    from dataclasses import replace
    from next_wave import specimen
    from next_wave_visual import labels, render
    import numpy as np
    import tifffile

    lines=labels(probe)
    size=(740,400)
    first=render(lines,dimensions=size)
    expected=[[1," ".join(lines)]]
    no_text=False
    output=BytesIO()

    def gray(im):
        return np.asarray(im.convert("L"))

    with tifffile.TiffWriter(output,byteorder=">" if alternate else "<") as writer:
        if group==10:
            writer.write(gray(first),metadata=None,tile=(64,64))
            second="STRIP PRINTED PAGE"
            writer.write(gray(render([second],dimensions=size)),metadata=None,rowsperstrip=23)
            expected.append([2,second])
        elif group==11:
            writer.write(gray(render([*lines,"PRINTED PAGE NINE"],dimensions=size)),metadata=None)
            writer.write(gray(render(["PRINTED PAGE FOUR"],dimensions=size)),metadata=None)
            expected[0][1]+=" PRINTED PAGE NINE"
            expected.append([2,"PRINTED PAGE FOUR"])
        elif group==12:
            writer.write(gray(first),metadata=None,subifds=1)
            writer.write(gray(render(["OLD REDUCED COPY"],dimensions=(450,150))),metadata=None,subfiletype=1)
        elif group==13:
            writer.write(gray(first),metadata=None,description="PAST REVISION NUMBER 58")
        elif group in {14,15,16,17,18}:
            if group==14:
                ImageDraw.Draw(first).rectangle((0,0,19,size[1]),fill=(165,165,168))
            if group==15:
                draw=ImageDraw.Draw(first)
                draw.text((35,334),"SUBTOTAL 47",font_size=42,fill="black")
                expected[0][1]+=" SUBTOTAL 47"
            writer.write(gray(first),metadata=None)
            second="FINAL PAGE 58"
            later_size=(1100,400) if group==16 else (440,151) if group==17 else size
            if group==18:
                blank=Image.new("L",size,255)
                sweep=ImageDraw.Draw(blank)
                for x in range(30,690,31):
                    sweep.point((x,112+x%107),fill=244)
                writer.write(np.asarray(blank),metadata=None)
                no_text=True
            writer.write(gray(render([second],dimensions=later_size)),metadata=None)
            expected.append([3 if group==18 else 2,second])
        else:
            tail={19:"STAMP SIGNED",20:"TWO LABELS 47",21:"DIAGONAL FIELD",22:"BODY CODE 47",23:"AMOUNT 47.25"}[group]
            draw=ImageDraw.Draw(first)
            color="black"
            if group==19:
                draw.rectangle((20,307,435,388),fill=(25,25,25))
                color="white"
            elif group==20:
                draw.line((500,312,570,312),fill=(106,106,106),width=1)
            elif group==21:
                draw.line((450,303,570,389),fill=(120,120,120),width=1)
            elif group==22:
                draw.line((31,304,698,304),fill=(184,184,184),width=1)
            draw.text((41,324),tail,font_size=49 if alternate else 46,fill=color)
            pixels=gray(first)
            if group==23:
                pixels=pixels//64*85
            writer.write(pixels,metadata=None,rowsperstrip=31 if alternate else 44)
            expected[0][1]+=" "+tail
    raw=output.getvalue()
    with tifffile.TiffFile(BytesIO(raw)) as inspected:
        assert len(inspected.pages)==len(expected)+int(no_text)
    absent={12:["OLD REDUCED COPY"],13:["PAST REVISION NUMBER 58"]}.get(group,[])
    case=specimen(key,raw,f"Labelled TIFF native or print group {group+1}","Independent TIFF writer and page inspection",
                  page_text=expected,absent=absent)
    return replace(case,status="partial",warning="No OCR text on image frame 2") if no_text else case


def build(key):
    fmt, number = key.split("-")
    group, probe = divmod(int(number) - 205, 8)
    make = png if fmt == "PNG" else tiff
    first = make(key, group, probe, False)
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": make(key, group, probe, True)})
    return first


RECIPES = {f"{fmt}-{n}": build for fmt in ("PNG", "TIFF") for n in range(213, 397)}
