"""Additional frozen print anchors in independently laid-out image sources."""

from dataclasses import replace
from io import BytesIO

from fieldwork_track import fact
from next_wave_scan_holdouts import printed
from PIL import Image, ImageDraw, ImageFont, ImageOps


def gif_holdout(key):
    from next_wave import specimen
    from next_wave_gif import block, control, encode

    number = int(key[-3:])
    size = (721,401)
    labels = ['RECEIPT PENDING','SOUTH LOADING BAY']
    im = printed(labels,size=size)
    paper = [255,255,255]
    ink = [0,0,0]
    palette = [*paper,*ink,210,224,218,*paper]
    active = palette
    pages = [[1,' '.join(labels)]]
    background = 0
    if number==397:
        frames = [block(im,palette)]
    elif number==398:
        frames = [control(23,index=1),block(im,palette)]
    elif number in {399,400}:
        following = 'FOLLOWING BAY 094'
        other = printed([following],size=size)
        tinted = [254,250,239,22,15,38] if number==399 else palette
        frames = [control(17),block(im,tinted,local=number==399),control(36),block(other,palette)]
        pages.append([2,following])
    elif number==401:
        active = []
        frames = [control(17),block(im,palette,local=True)]
    elif number==402:
        original = block(im,palette)
        frames = [control(13),original,control(71),original]
        pages.append([2,' '.join(labels)])
    elif number==403:
        following = 'DOOR SEALED 067'
        other = printed([following],size=(620,112))
        frames = [control(15),block(im,palette),control(25,transparency=True),block(other,palette,location=(29,266))]
        pages.append([2,' '.join([*labels,following])])
    else:
        background = 3
        labels.append('FIRST SEAL 07')
        im = printed(labels,size=size)
        center, last = 'TEMPORARY CHECK','CLEARED FOR DEPARTURE'
        frames = [control(13),block(im,palette),control(21,dispose=2),
                  block(printed([center],size=(690,115)),palette,location=(0,133)),
                  control(18),block(printed([last],size=(690,130)),palette,location=(0,235))]
        pages = [[1,' '.join(labels)],[2,' '.join([labels[0],center,labels[2]])],[3,' '.join([labels[0],last])]]
    data = encode(*size,frames,active,bg=background)
    if number==397:
        data = b'GIF87a'+data[6:]
    with Image.open(BytesIO(data)) as inspected:
        assert inspected.n_frames==len(pages)
        for index in range(inspected.n_frames):
            inspected.seek(index)
            assert inspected.size==size
            inspected.load()
    return specimen(key,data,'Held-out inspection GIF','Independent source art and native frame palette controls',page_text=pages)


def webp_holdout(key):
    from next_wave import specimen
    from next_wave_webp import (
        animation_frame,
        background,
        chunk,
        chunks,
        encode,
        extended,
        graphic,
    )

    number = int(key[-3:])
    size = (721,401)
    labels = ['SHIPMENT TICKET','APPROVED AT 073']
    im = printed(labels,size=size)
    absent = []
    pages = [[1,' '.join(labels)]]
    if number==397:
        drawing = ImageOps.colorize(im.convert('L'),(14,13,15),(245,244,246))
        data = encode(drawing,method=6)
        if dict(chunks(data))[b'VP8L'][5]&7!=5:
            raise ValueError('Tinted source did not encode with the subtract-green transform')
    elif number==398:
        colors = im.convert('1',dither=Image.Dither.NONE).convert('RGB')
        data = encode(colors,method=6)
        assert dict(chunks(data))[b'VP8L'][5]&7==7
    elif number==399:
        data = extended(size,0x04,chunk(b'XMP ',b'<archived>RETRACTED PLATE</archived>'),chunk(b'lgdg',b'ledger tag?'),graphic(encode(im)))
        absent = ['RETRACTED PLATE']
    elif number==400:
        following = 'LOSSY FRAME 074'
        data = background(size,animation_frame(im,lossless=True,delay=110),
                          animation_frame(printed([following],size=size),lossless=False,delay=210))
        pages.append([2,following])
    elif number==401:
        data = extended(size,0x10,chunk(b'ALPH',b'\0'+b'\xff'*(size[0]*size[1])),graphic(encode(im,lossless=False)))
    elif number==402:
        metadata = Image.Exif()
        metadata[274] = 6
        rotated = im.transpose(Image.Transpose.ROTATE_90)
        data = extended(rotated.size,0xc,chunk(b'XMP ',b'<other>RETIRED SIDE</other>'),graphic(encode(rotated)),
                        chunk(b'EXIF',metadata.tobytes()))
        absent = ['RETIRED SIDE']
    elif number==403:
        mark = 'ODD EDGE 067'
        data = background(size,animation_frame(im,lossless=True,delay=95),
                          animation_frame(printed([mark],size=(601,97)),lossless=True,delay=215,x=120,y=304))
        pages.append([2,' '.join([*labels,mark])])
    else:
        labels.append('RED CHECK 061.25')
        ImageDraw.Draw(im).text((48,291),labels[-1],fill=(165,0,17),font=ImageFont.truetype('verdana.ttf',32))
        data = extended(size,0,chunk(b'pad ',b'R'),graphic(encode(im)))
        pages = [[1,' '.join(labels)]]
    with Image.open(BytesIO(data)) as inspected:
        assert ImageOps.exif_transpose(inspected).size==size and inspected.n_frames==len(pages)
    return specimen(key,data,'Held-out warehouse prints','Independent print composition and checked RIFF records',page_text=pages,absent=absent)


def heic_holdout(key):
    import pillow_heif
    from next_wave import specimen
    from next_wave_heic import (
        add_motion_track,
        assets,
        encode,
        rotate_mirror,
        stored_extents,
    )

    number = int(key[-3:])
    source = ['FORKLIFT LOG','SERVICE NO 027']
    size = (721,401)
    im = printed(source,size=size)
    absent = []
    if number==397:
        from next_wave_visual import heic_grid

        data = heic_grid(im,True)
    elif number==398:
        data = rotate_mirror(im,False)
    elif number==399:
        import piexif
        from visual_track_heic import atom, edit_container

        im = printed(['DEPARTURE LOG','DEPARTURE LOG','SECOND SIGNATURE'],size=size)
        source = ['DEPARTURE LOG','DEPARTURE LOG','SECOND SIGNATURE']
        exif = piexif.dump({'0th':{piexif.ImageIFD.Orientation:6}})
        intrinsic = im.transpose(Image.Transpose.ROTATE_90)
        data = edit_container(encode(intrinsic,exif=exif),prop=(1,atom(b'irot',b'\x03')))
    elif number==400:
        data = stored_extents(im,idat=False,alternate=True)
    elif number==401:
        im = im.convert('RGBA')
        alpha = Image.new('L',size,255)
        mask = ImageDraw.Draw(alpha)
        mask.rectangle((0,0,720,125),fill=209)
        mask.rectangle((0,275,720,401),fill=0)
        absent = ['HIDDEN INK 061']
        ImageDraw.Draw(im).text((42,317),absent[0],fill='black',font=ImageFont.truetype('verdana.ttf',33))
        im.putalpha(alpha)
        data = encode(im)
    elif number==402:
        absent = ['MOTION FIELD 039']
        data = add_motion_track(encode(im),printed(absent,size=(720,400)),True)
    elif number==403:
        absent = ['DEPTH ONLY 218']
        depth = printed(absent,size=size)
        draw = ImageDraw.Draw(depth)
        for x in range(45,675,14):
            draw.line((x,211,x,270), fill='gray',width=3)
        data = assets(im,depth,auxiliary=b'urn:mpeg:hevc:2015:auxid:2')
    else:
        absent = ['SECONDARY ALTERNATE']
        data = assets(im,printed(absent,size=size),auxiliary=b'urn:com:apple:photo:2020:aux:hdrgainmap')
    checked = pillow_heif.open_heif(data).to_pillow()
    assert ImageOps.exif_transpose(checked).size==size
    case = specimen(key,data,'Held-out inspection photograph','Independent printed source and verified HEIF container',
                    page_text=[[1,' '.join(source)]],absent=absent)
    if number==402:
        from next_wave_workflows import bundle

        independent = [fact(text,contains=True,page=1,method='ocr',same_element=True) for text in source]
        return bundle(key,[('receipt.heic',replace(case,gold={**case.gold,'facts':independent}))],recover=True)
    return case


RECIPES = {f'{fmt}-{number}':build for fmt,build in [('GIF',gif_holdout),('WEBP',webp_holdout),('HEIC',heic_holdout)]
           for number in range(397,405)}
