"""Independent print specimens built in BMP and JPEG native representations."""

from dataclasses import replace
from io import BytesIO
from struct import pack, unpack_from

from PIL import Image, ImageDraw, ImageFont, ImageOps

from fieldwork_track import fact
from next_wave_scan_holdouts import printed


def bitmap(data, header, width, height, bits, palette=b'', compression=0, masks=b''):
    if header==12:
        dib = pack('<IHHHH',12,width,height,1,bits)
    else:
        dib = pack('<IiiHHIIiiII',40,width,height,1,bits,compression,len(data),2800,2800,len(palette)//4,0)
    start = 14+len(dib)+len(palette)+len(masks)
    return pack('<2sIHHI',b'BM',start+len(data),0,0,start)+dib+masks+palette+data


def bmp_holdout(key):
    import numpy as np
    from next_wave import specimen

    number = int(key[-3:])
    lines = ['RELEASE CARD 071','REGISTERED LATE']
    width, height = 721, 401
    image = printed(lines,size=(width,height))
    if number in {400,402}:
        extra = 'PUBLISHED RED SEAL' if number==400 else 'BOTTOM STAMP 072'
        lines.append(extra)
        draw = ImageDraw.Draw(image)
        draw.text((52,267),extra,font=ImageFont.truetype('verdana.ttf',37),fill=(120,12,12) if number==400 else 'black')
        rgb = np.asarray(image).astype(np.uint16)
        r,g,b = (rgb[:,:,index] for index in range(3))
        if number==400:
            samples = ((r>>3)<<10)|((g>>3)<<5)|(b>>3)
            raw = b''.join(row.astype('<u2').tobytes()+bytes(2) for row in samples[::-1])
            data = bitmap(raw,40,width,height,16)
        else:
            samples = ((r>>3)<<11)|((g>>2)<<5)|(b>>3)
            raw = b''.join(row.astype('<u2').tobytes()+bytes(2) for row in samples)
            data = bitmap(raw,40,width,-height,16,compression=3,masks=pack('<III',0xf800,0x07e0,0x001f))
    else:
        if number==398:
            draw = ImageDraw.Draw(image)
            for index,color in enumerate([250,214,178,144]):
                draw.rectangle((460,260+index*24,702,277+index*24),fill=(color,)*3)
        elif number==404:
            lines.append('CORNER LOT 027')
            image = printed(lines,size=(width,height))
            ImageDraw.Draw(image).polygon([(width-48,height),(width,height-48),(width,height)],fill=(219,219,219))
        shades = bytes(0 if value>=248 else 1 if value<90 else 2 if value<175 else 3 for value in image.convert('L').tobytes())
        bits = 8 if number==404 else 4
        depth = 3 if number==397 else 4
        colors = bytes([255,0,146,210])+b'\xff'*((1<<bits)-4)
        palette = b''.join(bytes([value])*3 + (bytes([(i*37)%256 if number==401 else 0]) if depth==4 else b'')
                           for i,value in enumerate(colors))
        rows = [shades[y*width:(y+1)*width] for y in range(height-1,-1,-1)]
        if number==399:
            raw = bytearray()
            for row in rows:
                raw.extend((4,0x02))
                row = row[4:]
                for left in range(0,len(row),240):
                    section = row[left:left+240]
                    padded = section + b'\0'*(len(section)%2)
                    values = bytes((a<<4)|b for a,b in zip(padded[::2],padded[1::2]))
                    if len(section)<3:
                        for value in section:
                            raw.extend((1,value<<4))
                    else:
                        raw.extend(bytes([0,len(section)])+values+b'\0'*(len(values)%2))
                raw.extend(b'\0\0')
            data = bitmap(bytes(raw)+b'\0\1',40,width,height,4,palette,compression=2)
        elif number==404:
            raw = bytearray()
            for row in rows:
                row = row.rstrip(b'\0')
                for left in range(0,len(row),240):
                    section = row[left:left+240]
                    if len(section)<3:
                        for value in section:
                            raw.extend((1,value))
                    else:
                        raw.extend(bytes([0,len(section)])+section+b'\0'*(len(section)%2))
                raw.extend(b'\0\0')
            data = bitmap(bytes(raw)+b'\0\1',40,width,height,8,palette,compression=1)
        else:
            raw = bytearray()
            for row in rows:
                packed = row+bytes([12 if number==403 else 0])
                combined = bytes((a<<4)|b for a,b in zip(packed[::2],packed[1::2]))
                raw.extend(combined+b'\0'*((-len(combined))%4))
            data = bitmap(bytes(raw),12 if number==397 else 40,width,height,4,palette)
    with Image.open(BytesIO(data)) as display:
        if number!=404:
            display.load()
        assert display.size==(width,height)
    result = specimen(key,data,'Held-out printed BMP labels','Independent bitmap rows, palette and word labels',
                      page_text=[[1,' '.join(lines)]])
    if number==402:
        from next_wave_workflows import bundle

        facts = [fact('RELEASE CARD 071',contains=True,page=1,method='ocr'),
                 fact('BOTTOM STAMP 072',contains=True,page=1,method='ocr',same_element=True)]
        return bundle(key,[('approved.bmp',replace(result,gold={**result.gold,'facts':facts}))],recover=True)
    return result


def jpeg_holdout(key):
    from next_wave import specimen

    number = int(key[-3:])
    lines = ['FINAL WORK ORDER','ISSUED CASE 028']
    width, height = (721,401)
    absent = []
    image = printed(lines,size=(width,height))
    save_options = {'quality':95}
    if number==397:
        save_options['dpi'] = (254,254)
    elif number==399:
        image = printed(lines,foreground=(78,31,74),background=(244,235,225))
        save_options['keep_rgb'] = True
    elif number==400:
        image = image.transpose(Image.Transpose.ROTATE_90)
        exif = Image.Exif()
        exif[274] = 6
        save_options['exif'] = exif.tobytes()
        save_options['xmp'] = b'<proof>WITHDRAWN SERIAL 091</proof>'
        absent = ['WITHDRAWN SERIAL 091']
    elif number==401:
        lines.append('TAIL ID 029')
        image = printed(lines,size=(width,height),mode='L')
    elif number==402:
        save_options['progressive'] = True
    elif number==403:
        value = 'ID: A-048/9'
        lines.append(value)
        ImageDraw.Draw(image).text((59,290),value,fill='black',font=ImageFont.truetype('verdana.ttf',25))
    elif number==404:
        extra = 'STOCK NUMBER 4189'
        draw = ImageDraw.Draw(image)
        draw.rectangle((35,264,624,344),fill=(246,232,104))
        draw.text((50,284),extra,fill='black',font=ImageFont.truetype('verdana.ttf',36))
        lines.append(extra)
        y,cb,cr = ImageOps.invert(image).convert('YCbCr').split()
        image = Image.merge('CMYK',(ImageOps.invert(y),ImageOps.invert(cb),ImageOps.invert(cr),Image.new('L',image.size)))
    out = BytesIO()
    image.save(out,'JPEG',**save_options)
    data = out.getvalue()
    if number==397:
        assert data[6:11]==b'JFIF\0'
        data = data[:13]+pack('>BHH',2,100,100)+data[18:]
    elif number==398:
        assert data[2:4]==b'\xff\xe0'
        data = data[:2]+data[4+unpack_from('>H',data,4)[0]:]
    elif number==404:
        transform = data.index(b'Adobe')+11
        data = data[:transform]+b'\x02'+data[transform+1:]
    with Image.open(BytesIO(data)) as image:
        assert ImageOps.exif_transpose(image).size==(width,height)
        if number==397:
            assert image.info.get('jfif_unit')==2
        elif number in {399,404}:
            assert image.info.get('adobe_transform')==(0 if number==399 else 2)
    return specimen(key,data,'Held-out warehouse photo print','Independent print and JPEG marker verification',
                    page_text=[[1,' '.join(lines)]],absent=absent)


RECIPES = {f'{fmt}-{number}':build for fmt,build in [('BMP',bmp_holdout),('JPEG',jpeg_holdout)] for number in range(397,405)}
