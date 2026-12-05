"""HEIF relationships, colour properties and source-labelled camera documents."""

from io import BytesIO
from pathlib import Path
from struct import pack, unpack_from
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont, ImageOps
import piexif
import pillow_heif

from fixtures import PairedCase
from visual_track_heic import atom, atoms, edit_container


def encode(im, **options):
    output=BytesIO()
    pillow_heif.from_pillow(im).save(output,quality=94,**options)
    return output.getvalue()


def assets(primary, other, *, selected=0, auxiliary=None):
    file=BytesIO()
    initial=pillow_heif.from_pillow(primary)
    initial.add_from_pillow(other)
    initial.save(file,quality=94,primary_index=selected)
    data=file.getvalue()
    if auxiliary:
        data=edit_container(data,prop=(2,atom(b"auxC",b"\0"*4+auxiliary+b"\0")),
                            relation=(b"auxl",2,1))
    return data


def stored_extents(image, *, idat, alternate):
    original = encode(image)
    boxes = dict(atoms(original))
    metadata = boxes[b"meta"]
    old_location = dict(atoms(metadata[4:]))[b"iloc"]
    assert len(old_location) == 26 and old_location[:10] == b"\0\0\0\0\x44\x40\0\x01\0\x01"
    base, count, relative, length = unpack_from(">IHII", old_location, 12)
    assert count == 1
    source = original[base + relative:base + relative + length]
    prefix = atom(b"ftyp", boxes[b"ftyp"]) + atom(b"free", bytes(len(metadata)))
    split = len(source) * (2 if alternate else 1) // 3
    slices = [source[:split], source[split:]]
    if idat:
        gap = bytes(15 if alternate else 7)
        item_data = gap + source
        extents = [(len(gap), len(source))]
    else:
        extents = []
        for index, payload in enumerate(slices):
            if index:
                prefix += atom(b"free", bytes(251 if alternate else 137))
            extents.append((len(prefix) + 8, len(payload)))
            prefix += atom(b"mdat", payload)
    method = 1 if idat else 0
    location = pack(">IBBHHHHIH", 1 << 24, 0x44, 0x40, 1, 1, method, 0, 0, len(extents))
    location += b"".join(pack(">II", *extent) for extent in extents)
    children = [atom(name, location if name == b"iloc" else data) for name, data in atoms(metadata[4:])]
    if idat:
        children.append(atom(b"idat", item_data))
    return prefix + atom(b"meta", metadata[:4] + b"".join(children))


def add_motion_track(still, image, alternate):
    temporary = BytesIO()
    image.save(temporary, "PNG")
    with TemporaryDirectory() as temp:
        motion = Path(temp) / "motion.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "12", "-f", "image2pipe", "-vcodec", "png", "-i", "pipe:0",
                        "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "pools=1:log-level=error",
                        "-tag:v", "hvc1", "-pix_fmt", "yuv420p", str(motion)],
                       input=temporary.getvalue() * (6 if alternate else 3), capture_output=True, check=True, timeout=20)
        structure = list(atoms(motion.read_bytes()))
    assert structure[0][0] == b"ftyp"
    shift = len(still) - (len(structure[0][1]) + 8)

    def shifted(kind, body):
        if kind in {b"moov", b"trak", b"mdia", b"minf", b"stbl"}:
            body = b"".join(shifted(name, child) for name, child in atoms(body))
        elif kind in {b"stco", b"co64"}:
            fmt = ">I" if kind == b"stco" else ">Q"
            size = 4 if kind == b"stco" else 8
            count, = unpack_from(">I", body, 4)
            assert count and count * size == len(body) - 8
            body = body[:8] + b"".join(pack(fmt, unpack_from(fmt, body, at)[0] + shift)
                                      for at in range(8, len(body), size))
        return atom(kind, body)

    return still + b"".join(shifted(kind, value) for kind, value in structure[1:])


def rotate_mirror(image, alternate):
    import numpy as np

    transformations=[Image.Transpose.ROTATE_90,Image.Transpose.ROTATE_270,Image.Transpose.FLIP_LEFT_RIGHT,
                     Image.Transpose.FLIP_TOP_BOTTOM,Image.Transpose.TRANSPOSE,Image.Transpose.TRANSVERSE]
    properties=[atom(b"irot",b"\x01"),atom(b"imir",b"\x00")]
    if alternate:
        properties.reverse()
    target = np.asarray(image.convert("L")) < 128
    for operation in transformations:
        result=encode(image.transpose(operation))
        for prop in properties:
            result=edit_container(result,prop=(1,prop))
        opened=pillow_heif.open_heif(result)[0]
        if opened.size==image.size:
            current = np.asarray(opened.to_pillow().convert("L")) < 128
            union = np.count_nonzero(target | current)
            if union and np.count_nonzero(target & current) >= .90 * union:
                return result
    raise ValueError("The authored rotations and mirror flags did not render the expected labelled sides")


def additional(key,group,probe,alternate):
    from next_wave import specimen
    from next_wave_visual import labels,render

    lines=labels(probe)
    size=(741,404)
    image=render(lines,dimensions=size)
    absent=[]
    if group==1:
        data=rotate_mirror(image,alternate)
    elif group==2:
        raw=image.transpose(Image.Transpose.ROTATE_90 if not alternate else Image.Transpose.ROTATE_270)
        exif=piexif.dump({"0th":{piexif.ImageIFD.Orientation:6 if not alternate else 8}})
        data=edit_container(encode(raw,exif=exif),prop=(1,atom(b"irot",b"\x03" if not alternate else b"\x01")))
    elif group==3:
        absent=["AUXILIARY EXPOSURE"]
        aux=render(absent,dimensions=(370,202))
        data=assets(image,aux,auxiliary=b"urn:com:apple:photo:2020:aux:hdrgainmap")
    elif group in {4, 5}:
        data = stored_extents(image, idat=group == 4, alternate=alternate)
    elif group==6:
        data=encode(image,save_nclx_profile=True,full_range_flag=0 if alternate else 1,matrix_coefficients=1)
        assert b"nclx" in data
    elif group==7:
        image=ImageOps.colorize(image.convert("L"),(57,14,23),(255,236,237))
        data=encode(image,save_nclx_profile=True,color_primaries=12,transfer_characteristic=13,matrix_coefficients=1,
                    full_range_flag=0 if alternate else 1)
        assert b"nclx" in data
    elif group==8:
        image=image.convert("RGBA")
        mask=Image.new("L",size,255)
        layer=ImageDraw.Draw(mask)
        layer.rectangle((0,0,size[0],103),fill=188 if alternate else 221)
        layer.rectangle((0,320,size[0],size[1]),fill=0)
        absent=["AUX ARTWORK"]
        ImageDraw.Draw(image).text((47,332),absent[0],font_size=40,fill="black")
        image.putalpha(mask)
        data=encode(image)
    elif group == 9:
        absent = ["MOVING IMAGE ONLY"]
        data = add_motion_track(encode(image), render(absent, dimensions=(720, 400)), alternate)
    elif group==10:
        absent=["DEPTH PREVIEW"]
        data=assets(image,render(absent,dimensions=size),auxiliary=b"urn:mpeg:hevc:2015:auxid:2")
    elif group==11:
        absent=["UNSELECTED VIEW"]
        alternate_still=render(absent,dimensions=size)
        data=assets(alternate_still,image,selected=1) if alternate else assets(image,alternate_still,selected=0)
    else:
        tails={
            12:"SIGNATURE FILED",13:"PACKING SLIP 47",14:"PRINTED CODE 47",15:"SERIAL 47",
            16:"LOWER LOT 47",17:"LEFT MARGIN 47",18:"LOCAL LABEL 47",19:"THIRD PANEL",
            20:"ETCHED SERIAL",21:"STAMP AB47",22:"PRICE USD 47.25",23:"BOTTOM LINE 47",
        }
        value=tails[group]
        if group==13:
            image=ImageOps.colorize(image.convert("L"),(41,37,53),(215,226,246))
        draw=ImageDraw.Draw(image)
        y=326
        font=ImageFont.truetype("arial.ttf",41 if alternate else 45)
        if group==12:
            draw.ellipse((535,-30,900,178),fill=(255,251,239))
        elif group==14:
            draw.line((681,24,680,365),fill=(20,20,20),width=11)
        elif group==15:
            draw.rectangle((31,314,370,389),outline=(139,139,139),width=2)
        elif group==16:
            draw.line((20,294,713,317),fill=(255,248,231),width=7)
        elif group==17:
            draw.arc((-22,28,48,364),-80,80,fill=(173,173,173),width=2)
        elif group==18:
            left, top, right, bottom = font.getbbox(value)
            tag=Image.new("RGBA",(right-left+30,bottom-top+28),(253,248,220,255))
            ImageDraw.Draw(tag).text((14,4),value,font=font,fill="black")
            rotated=tag.rotate(4 if not alternate else 359,expand=True)
            image.paste(rotated,(30,315),rotated)
        elif group==19:
            draw.rectangle((29,317,394,390),outline=(95,95,95),width=2)
        elif group==20:
            draw.rectangle((29,312,568,389),fill=(217,217,220))
        elif group==21:
            draw.ellipse((26,302,419,392),outline=(151,151,151),width=1)
        elif group==22:
            draw.rectangle((19,314,554,390),fill=(245,233,153))
            draw.polygon([(572,340),(620,340),(620,327),(655,350),(620,373),(620,359),(572,359)],fill=(111,51,19))
        elif group==23:
            for row in range(35,379,61):
                draw.ellipse((8,row,18,row+12),outline=(173,173,173),width=2)
        if group!=18:
            draw.text((39 if not alternate else 45,y),value,font=font,fill="black")
        data=encode(image)
        lines.append(value)
    opened=pillow_heif.open_heif(data)
    inspected=opened.to_pillow()
    assert ImageOps.exif_transpose(inspected).size==size
    return specimen(key,data,f"HEIC source feature group {group+1}",
                    "Verified libheif item structure or separately labelled camera-style image",
                    page_text=[[1," ".join(lines)]],shared=lines,absent=absent)


GROUPS=range(1,24)


def build(key):
    group,probe=divmod(int(key[-3:])-205,8)
    first=additional(key,group,probe,False)
    if probe==3:
        return PairedCase(key,{"original":first,"alternate":additional(key,group,probe,True)})
    return first


RECIPES={f"HEIC-{205+8*g+n}":build for g in GROUPS for n in range(8)}
