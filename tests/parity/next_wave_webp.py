"""Verified RIFF/VP8L native profiles and WebP-based document imagery."""

from io import BytesIO
from struct import pack, unpack_from

from PIL import Image, ImageDraw, ImageFont, ImageOps

from fixtures import PairedCase


def chunks(data):
    cursor = 12
    while cursor < len(data):
        kind, count = unpack_from("<4sI",data,cursor)
        yield kind,data[cursor+8:cursor+8+count]
        cursor += 8+count+(count%2)
    assert cursor == len(data)


def chunk(kind, payload):
    return pack("<4sI",kind,len(payload)) + payload + b"\0"*(len(payload)%2)


def three(value):
    return value.to_bytes(3,"little")


def encode(image, *, lossless=True, quality=92, method=4):
    output=BytesIO()
    image.save(output,"WEBP",lossless=lossless,quality=quality,method=method)
    return output.getvalue()


def extended(size, feature, *sections):
    w,h=size
    vp8x=chunk(b"VP8X",bytes([feature])+b"\0"*3+three(w-1)+three(h-1))
    inner=b"WEBP"+vp8x+b"".join(sections)
    return b"RIFF"+pack("<I",len(inner))+inner


def graphic(encoded):
    return b"".join(chunk(kind,body) for kind,body in chunks(encoded) if kind in {b"VP8L",b"VP8 ",b"ALPH"})


def animation_frame(im, *, lossless, delay, x=0,y=0, dispose=False, direct=True):
    w,h=im.size
    head=three(x//2)+three(y//2)+three(w-1)+three(h-1)+three(delay)+bytes([int(dispose)|(2 if direct else 0)])
    return chunk(b"ANMF",head+graphic(encode(im,lossless=lossless)))


def background(size,*frames,color=(255,255,255,0)):
    return extended(size,0x12,chunk(b"ANIM",bytes(color)+b"\0\0"),*frames)


def native(key,group,probe,alternate):
    from next_wave import specimen
    from next_wave_visual import labels,render
    import numpy as np

    lines=labels(probe)
    size=(741 if group==10 else 740,390)
    im=render(lines,dimensions=size)
    expected=[[1," ".join(lines)]]
    absent=[]
    delay=115 if alternate else 85
    if group==0:
        rgba=im.convert("RGBA")
        for method in (6,4,3,2):
            output=encode(rgba,method=method)
            content=dict(chunks(output))[b"VP8L"]
            if content[5]&7==5:
                break
        else:
            raise ValueError("Source encoder did not use the planned subtract-green transform")
    elif group==1:
        output=encode(im.convert("1",dither=Image.Dither.NONE).convert("RGB"),method=6 if alternate else 4)
        content=dict(chunks(output))[b"VP8L"]
        assert content[5]&7==7
    elif group==3:
        valid=chunk(b"NOTE",b"draft memo?" if not alternate else b"posted stamp?")
        output=extended(size,0,valid,graphic(encode(im)))
        assert len(dict(chunks(output))[b"NOTE"])%2
    elif group==4:
        rgba=im.convert("RGBA")
        mask=Image.new("L",size,255)
        # A gradient only in the outer blank margin retains exact printed text.
        stripes=np.broadcast_to(np.linspace(0,255,74,dtype=np.uint8)[None,:],(size[1],74))
        mask.paste(Image.fromarray(stripes),(size[0]-74,0))
        rgba.putalpha(mask)
        output=encode(rgba,lossless=False,quality=97 if alternate else 90)
        assert dict(chunks(output))[b"ALPH"][0]&3==1
    elif group in {5,6,7,10}:
        next_value={5:"LATER LOSSY FRAME",6:"COVERED SOURCE LABEL",7:"VISIBLE AFTER CLEAR",10:"ODD EDGE LABEL"}[group]
        frame1=animation_frame(im,lossless=True,delay=delay,dispose=group==7)
        if group==5:
            frame2=animation_frame(render([next_value],dimensions=size),lossless=False,delay=120)
        elif group==6:
            foil=render([next_value],dimensions=size).convert("RGBA")
            alpha=Image.new("L",size,0)
            ImageDraw.Draw(alpha).rectangle((15,10,725,115),fill=255)
            foil.putalpha(alpha)
            frame2=animation_frame(foil,lossless=True,delay=129,direct=True)
        elif group==7:
            frame2=animation_frame(render([next_value],dimensions=(700,120)),lossless=False,delay=101,x=20,y=100)
        else:
            frame2=animation_frame(render([next_value],dimensions=(601,120)),lossless=True,delay=110,x=140,y=270)
            expected[1:]=[[2," ".join([*lines,next_value])]]
        output=background(size,frame1,frame2,color=(235,240,247,105) if group==7 else (255,255,255,0))
        if group!=10:
            expected.append([2,next_value])
    elif group==8:
        output=extended(size,0x10,chunk(b"ALPH",b"\0"+b"\xff"*(size[0]*size[1])),
                        graphic(encode(im,lossless=False,quality=93 if alternate else 90)))
    elif group==9:
        exif=Image.Exif()
        exif[274]=6 if not alternate else 8
        transformed=im.transpose(Image.Transpose.ROTATE_90 if not alternate else Image.Transpose.ROTATE_270)
        notes=chunk(b"XMP ",b"<archive>FORMER OVERLAY</archive>")
        tagged=chunk(b"EXIF",exif.tobytes())
        output=extended(transformed.size,0xc,graphic(encode(transformed)),*(notes,tagged) if alternate else (tagged,notes))
        absent=["FORMER OVERLAY"]
    else:
        contents={
            11:"ITEM ID 47.25",12:"END OF LONG EXPORT",13:"STATUS 14:05",14:"DARK LEGEND 47",
            15:"PACKING TOTAL",16:"ALPHA CAPTION 47",17:"CURRENCY USD 47",18:"TWO-PANEL CAPTION",
            19:"SIGNED FOOTER",20:"FRESH RIGHT COLUMN",21:"LOWER CAPTION",22:"7 SMALL CAPTION",23:"RIGHT BOX 47",
        }
        tail=contents[group]
        if group in {13,20,21}:
            future=render([tail],dimensions=(size[0],110))
            top=animation_frame(im,lossless=True,delay=delay)
            bottom=animation_frame(future,lossless=False,delay=190,y=274)
            output=background(size,top,bottom)
            expected.append([2," ".join([*lines,tail])])
        else:
            dark=group==14
            if dark:
                im=ImageOps.invert(im)
            draw=ImageDraw.Draw(im)
            if group==12:
                draw.line((15,300,720,300),fill=(145,145,145),width=1)
            elif group==15:
                draw.rectangle((13,306,594,378),fill=(243,241,231))
            elif group==18:
                draw.rectangle((505,308,693,377),outline=(130,130,130),width=1)
            elif group==23:
                draw.rounded_rectangle((27,298,470,380),radius=8,outline=(140,140,140),width=1)
            draw.text((53 if alternate else 36,315),tail,
                      fill="white" if dark else "black",font=ImageFont.truetype("arial.ttf",41))
            output=encode(im,lossless=group in {12,14,18,22,23},quality=95 if alternate else 89)
            lines.append(tail)
            expected[0][1]=" ".join(lines)
    with Image.open(BytesIO(output)) as check:
        assert ImageOps.exif_transpose(check).size==size
        assert check.n_frames==len(expected)
        for index in range(check.n_frames):
            check.seek(index)
            check.load()
    return specimen(key,output,f"Verified WebP native structure or independently labelled print group {group+1}",
                    "Pillow/libwebp with native RIFF field inspection",page_text=expected,absent=absent,
                    shared=lines if len(expected)==1 else ())


def build(key):
    group,probe=divmod(int(key[-3:])-205,8)
    first=native(key,group,probe,False)
    if probe==3:
        return PairedCase(key,{"original":first,"alternate":native(key,group,probe,True)})
    return first


RECIPES={f"WEBP-{205+group*8+n}":build for group in range(24) if group!=2 for n in range(8)}
