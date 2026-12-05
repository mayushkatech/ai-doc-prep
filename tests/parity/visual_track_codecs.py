"""Native encoder controls for raster features. Input images are in display orientation."""
from io import BytesIO
import struct
import zlib

import numpy as np
import piexif
import png
import tifffile
from PIL import Image, ImageCms, ImageDraw, ImageOps, PngImagePlugin


def dump(image, fmt, **opts):
    out = BytesIO()
    image.save(out, fmt, **opts)
    return out.getvalue()


def chunk(tag, payload):
    return struct.pack(">I",len(payload)) + tag + payload + struct.pack(">I",zlib.crc32(tag + payload))


def png_scan(group, image, second):
    gray = image.convert("L")
    if group == 0:
        buf = BytesIO()
        png.Writer(*gray.size, greyscale=True, interlace=True).write(buf, np.asarray(gray))
        return buf.getvalue()
    if group in {1,7}:
        indexed = ImageOps.invert(gray).convert("P")
        indexed.putpalette([255-i for i in range(256) for _ in range(3)])
        return dump(indexed,"PNG",**({"transparency":0} if group == 1 else {}))
    if group == 2:
        return dump(gray.convert("1"), "PNG")
    if group == 3:
        pixels = np.asarray(gray).astype(np.uint32)
        gradient = np.linspace(58900,65535,gray.width,dtype=np.uint32)
        return dump(Image.fromarray((pixels * gradient // 255).astype(np.uint16)), "PNG")
    if group == 4:
        rgba = image.convert("RGBA")
        # Antialiasing a transparent brush against opaque white leaves visible gray edges.
        mask = Image.new("1", image.size)
        ImageDraw.Draw(mask).text((image.width-100,5), "DECOY", fill=1)
        rgba.paste((0,0,0,0), (0,0,*image.size), mask)
        return dump(rgba, "PNG")
    if group == 5:
        data = dump(image,"PNG")
        output = bytearray(data[:8])
        i = 8
        while i < len(data):
            n = int.from_bytes(data[i:i+4],"big")
            tag, payload = data[i+4:i+8], data[i+8:i+8+n]
            if tag == b"IDAT":
                middle = max(1,n//2)
                output.extend(chunk(tag,payload[:middle]) + chunk(tag,payload[middle:]))
            else:
                output.extend(data[i:i+n+12])
            i += n+12
        return bytes(output)
    if group == 6:
        meta=PngImagePlugin.PngInfo()
        meta.add_text("Description","Discarded balance 994")
        return dump(image, "PNG", pnginfo=meta)
    if group == 8:
        data = np.asarray(gray)
        rows = bytearray()
        for i, row in enumerate(data):
            kind = i % 3
            pred = np.roll(row,1) if kind == 1 else (data[i-1] if kind == 2 else np.zeros_like(row))
            if kind == 1:
                pred[0] = 0
            rows.extend(bytes([kind]) + (row-pred).tobytes())
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",struct.pack(">IIBBBBB",*gray.size,8,0,0,0,0)) +
                chunk(b"IDAT",zlib.compress(rows)) + chunk(b"IEND",b""))
    return dump(image,"PNG",save_all=True,append_images=[second],duration=100)


def jpeg_scan(group, image, second=None):
    opts = {"quality":91}
    if group == 0: opts["progressive"] = True
    elif group == 1: image=image.convert("L")
    elif group == 2: image=image.convert("CMYK")
    elif group in {3,4}:
        orientation = 6 if group == 3 else 2
        image=image.transpose(Image.Transpose.ROTATE_90 if orientation==6 else Image.Transpose.FLIP_LEFT_RIGHT)
        opts["exif"]=piexif.dump({"0th":{piexif.ImageIFD.Orientation:orientation}})
    elif group == 5:
        thumb=Image.new("RGB",(160,52),"white")
        ImageDraw.Draw(thumb).text((4,4),"Obsolete 994",fill="black",font_size=19)
        opts["exif"]=piexif.dump({"thumbnail":dump(thumb,"JPEG"),"1st":{}})
    elif group == 6:
        image=ImageOps.colorize(image.convert("L"),(22,24,116),(255,249,232))
        opts.update(quality=64,subsampling=2)
    elif group == 7: opts["restart_marker_blocks"]=8
    elif group == 10:
        opts["exif"]=piexif.dump({"0th":{piexif.ImageIFD.ImageWidth:2999,piexif.ImageIFD.ImageLength:1999},
                                  "Exif":{piexif.ExifIFD.PixelXDimension:199,piexif.ExifIFD.PixelYDimension:99}})
    return dump(image, "JPEG", **opts)


def bmp_scan(group,image,second=None):
    # Explicitly serialize the bitmap rows to exercise DIB fields absent from Pillow's writer.
    gray=np.asarray(image.convert("L"))
    w,h=image.size
    bits={3:1,4:4,5:8,6:16,7:32,10:1}.get(group,24)
    compression={5:1,6:3}.get(group,0)
    palette=b""
    masks=b""
    if bits <= 8:
        count=1<<bits
        colours=np.linspace(255 if group==3 else 0,0 if group==3 else 255,count).astype(np.uint8)
        palette=b"".join(bytes([c,c,c,0]) for c in colours)
    if group == 6:
        masks=struct.pack("<III",0xf800,0x07e0,0x001f)
    rows=[]
    for row in (gray if group==1 else gray[::-1]):
        if bits==24:
            raw=np.repeat(row,3).tobytes()
        elif bits==32:
            pixel=np.zeros((w,4),dtype=np.uint8)
            pixel[:,:3]=row[:,None]
            raw=pixel.tobytes()
        elif bits==16:
            ch=row.astype(np.uint16)
            raw=(((ch>>3)<<11) | ((ch>>2)<<5) | (ch>>3)).astype("<u2").tobytes()
        elif bits==1: raw=np.packbits(row<128 if group==3 else row>=128).tobytes()
        elif bits==4:
            nibbles=np.pad(row>>4,(0,w%2))
            raw=((nibbles[::2]<<4) | nibbles[1::2]).tobytes()
        else:
            # Absolute-mode RLE packets, with single-pixel runs for a short remainder.
            spans=[]
            for pos in range(0,w,250):
                data=row[pos:pos+250].tobytes()
                if len(data)<3:
                    spans.extend(bytes([1,c]) for c in data)
                else:
                    spans.append(bytes([0,len(data)])+data+b"\0"*(len(data)%2))
            rows.append(b"".join(spans)+b"\0\0")
            continue
        rows.append(raw+(b"\xff" if group==10 else b"\0")*((-len(raw))%4))
    pixels=b"".join(rows)+(b"\0\1" if group==5 else b"")
    profile=srgb_profile() if group==8 else b""
    header_size=124 if profile else 40
    dib=bytearray(struct.pack("<IiiHHIIiiII",header_size,w,-h if group==1 else h,1,bits,
                              compression,len(pixels),3780,3780,len(palette)//4,0))
    if profile:
        dib.extend(bytes(84))
        struct.pack_into("<I",dib,56,0x4D424544)
        struct.pack_into("<III",dib,108,4,124+len(pixels),len(profile))
    gap=b"\x17"*31 if group==9 else b""
    offset=14+len(dib)+len(masks)+len(palette)+len(gap)
    return struct.pack("<2sIHHI",b"BM",offset+len(pixels)+len(profile),0,0,offset)+dib+masks+palette+gap+pixels+profile


def tiff_scan(group,image,second=None,alternate=False):
    if group==4: return dump(image.convert("1"),"TIFF",compression="group4")
    if group==6: return dump(image.convert("L"),"TIFF",compression="tiff_lzw",tiffinfo={317:2})
    out=BytesIO()
    gray=np.array(image.convert("L"))
    with tifffile.TiffWriter(out,byteorder=">" if alternate or group==3 and second is not None else "<") as tif:
        opts={"metadata":None}
        if group==1: opts["tile"]=(32,32)
        if group==2: opts["rowsperstrip"]=16
        if group==3: gray=gray.astype(np.uint16)*257
        if group==5:
            gray=255-gray
            opts["photometric"]="miniswhite"
        if group==8: opts["subifds"]=1
        tif.write(gray,**opts)
        if group==8:
            tif.write(gray[::4,::4],subfiletype=1,metadata=None)
        if group in {0,7,9}:
            frame=np.array(second.convert("L"))
            extra={}
            if group==7:
                frame=np.rot90(frame)
                extra["extratags"]=[(274,"H",1,6,False)]
            if group==9:
                frame=np.pad(frame,((0,87),(0,33)),constant_values=255)
                extra["resolution"]=(175,175)
            tif.write(frame,metadata=None,**extra)
    return out.getvalue()


def gif_scan(group,image,second=None):
    if group in {0,6,7,8}:
        opts=({"interlace":True} if group==0 else {"loop":2} if group==6 else
              {"comment":b"Former balance 998"} if group==7 else {})
        data=dump(image,"GIF",**opts)
        if group==8:
            # Preserve the LZW byte stream and repartition it into short GIF sub-blocks.
            flags=data[10]
            pos=13 + (3*(2**((flags&7)+1)) if flags&128 else 0)
            if data[pos]!=44:
                raise ValueError("Expected GIF image descriptor")
            flag=data[pos+9]
            start=pos+11 + (3*(2**((flag&7)+1)) if flag&128 else 0)
            pos=start
            stream=bytearray()
            while data[pos]:
                size=data[pos]
                stream.extend(data[pos+1:pos+1+size])
                pos+=1+size
            blocks=b"".join(bytes([len(stream[i:i+5])])+stream[i:i+5] for i in range(0,len(stream),5))
            data=data[:start]+blocks+data[pos:]
        return data
    if group==2:
        palette=ImageOps.invert(image.convert("L")).convert("P")
        palette.putpalette([255-v for v in range(256) for _ in range(3)])
        return dump(palette,"GIF",transparency=0,optimize=False)
    frames=[second]
    if group==1:
        frames=[ImageOps.colorize(second.convert("L"),"navy","white")]
    if group==4:
        frames.append(image)
    return dump(image,"GIF",save_all=True,append_images=frames,loop=0,duration=180,
                disposal=3 if group==4 else 2 if group==3 else 1,include_color_table=True)


def riff(tag,payload):
    return tag+struct.pack("<I",len(payload))+payload+b"\0"*(len(payload)%2)


def u24(n):
    return n.to_bytes(3,"little")


def animated_webp(first, second, group):
    w,h=first.size
    ext=riff(b"VP8X",bytes([0x12,0,0,0])+u24(w-1)+u24(h-1))
    parts=[ext,riff(b"ANIM",b"\xff\xff\xff\xff\x00\x00")]
    for i,im in enumerate((first,second)):
        x = y = 2 if i and group==3 else 0
        if i and group==4:
            im=im.convert("RGBA")
            # The second frame contributes only new black lettering. The first remains visible.
            im.putalpha(ImageOps.invert(im.convert("L")))
        pix=im.crop((x,y,w,h))
        vp8=dump(pix,"WEBP",lossless=True)[12:]
        # VP8L encodes its own alpha channel, without an extended header on a standalone still.
        flags=0 if i and group==4 else 1 if group==5 else 2
        payload=u24(x//2)+u24(y//2)+u24(pix.width-1)+u24(pix.height-1)+u24(160)+bytes([flags])+vp8
        parts.append(riff(b"ANMF",payload))
    body=b"WEBP"+b"".join(parts)
    return b"RIFF"+struct.pack("<I",len(body))+body


def webp_scan(group,image,second=None):
    if group in {3,4,5}:
        return animated_webp(image,second,group)
    opts={"lossless": group!=1}
    if group==1: opts["quality"]=58
    if group==2:
        image=image.convert("RGBA")
        ImageDraw.Draw(image).rectangle((0,0,4,4),fill=(0,0,0,0))
        opts.update(lossless=False,quality=90)
    if group==6:
        image=image.transpose(Image.Transpose.ROTATE_90)
        opts["exif"]=piexif.dump({"0th":{piexif.ImageIFD.Orientation:6}})
    if group==7:
        opts["xmp"]=b'<x:xmpmeta xmlns:x="adobe:ns:meta/">Obsolete balance 998</x:xmpmeta>'
    if group==9:
        image=ImageOps.colorize(image.convert("L"),(108,115,141),(242,244,247))
        opts["icc_profile"]=srgb_profile()
    return dump(image,"WEBP",**opts)


def srgb_profile():
    data=bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    data[24:36]=struct.pack(">6H",2020,1,1,0,0,0)
    return bytes(data)
