"""HEIF item relationships and presentation properties on libheif-encoded images."""
from io import BytesIO
import struct

import numpy as np
import piexif
import pillow_heif
from PIL import Image, ImageDraw, ImageOps


def atom(kind, data):
    return struct.pack(">I4s",len(data)+8,kind)+data


def atoms(data):
    p=0
    while p < len(data):
        n,kind=struct.unpack_from(">I4s",data,p)
        if not 8<=n<=len(data)-p:
            raise ValueError("Unexpected HEIF encoder box length")
        yield kind,data[p+8:p+n]
        p+=n


def put_property(iprp, item_id, prop):
    children=list(atoms(iprp))
    out=[]
    properties=list(atoms(dict(children)[b"ipco"]))
    existing={i for i,(kind,_) in enumerate(properties,1) if kind == prop[4:8]}
    count=1+len(properties)
    for typ,body in children:
        if typ==b"ipco": body+=prop
        if typ==b"ipma":
            # This encoder emits a version-zero FullBox with one-byte property associations.
            if body[:4]!=b"\0"*4 or count>=128: raise ValueError("Unexpected ipma encoding")
            result=bytearray(body[:8])
            i=8
            while i<len(body):
                ident,n=struct.unpack_from(">HB",body,i)
                indexes=body[i+3:i+3+n]
                if ident==item_id:
                    # The encoder can already attach a clean aperture for codec padding.
                    # Keep one aperture for the primary item and leave other items' associations intact.
                    indexes=bytes(b for b in indexes if b&127 not in existing)+bytes([count|128])
                result.extend(struct.pack(">HB",ident,len(indexes))+indexes)
                i+=3+n
            body=bytes(result)
        out.append(atom(typ,body))
    return b"".join(out)


def edit_container(data, prop=None, relation=None):
    # Preserve the original mdat offsets. Append the rewritten meta after the media data.
    parts=[]
    metadata=None
    for kind,body in atoms(data):
        if kind!=b"meta":
            parts.append(atom(kind,body))
            continue
        parts.append(atom(b"free",bytes(len(body))))
        result=[]
        for k,v in atoms(body[4:]):
            if k==b"iprp" and prop is not None:
                v=put_property(v,*prop)
            result.append(atom(k,v))
        if relation:
            typ,source,dest=relation
            result.append(atom(b"iref",bytes(4)+atom(typ,struct.pack(">HHH",source,1,dest))))
        metadata=atom(b"meta",body[:4]+b"".join(result))
    return b"".join(parts)+metadata


def heic_scan(group,image,second=None):
    opts={"quality":92}
    encoded=None
    out=BytesIO()
    if group in {0,7,8}:
        other=Image.new("RGB",(180,110) if group==0 else image.size,"white")
        ImageDraw.Draw(other).text((5,20),"OLD 998",font_size=25,fill="black")
        encoded=pillow_heif.from_pillow(other)
        encoded.add_from_pillow(image)
        opts["primary_index"]=1
    elif group==1:
        opts["tile_size"]=256
    elif group in {2,3}:
        image=image.transpose(Image.Transpose.ROTATE_90 if group==2 else Image.Transpose.FLIP_LEFT_RIGHT)
        opts["exif"]=piexif.dump({"0th":{piexif.ImageIFD.Orientation:6 if group==2 else 2}})
    elif group==4:
        full=Image.new("RGB",(image.width+200,image.height),"white")
        full.paste(image)
        ImageDraw.Draw(full).text((image.width+7,12),"OLD 998",fill="black",font_size=24)
    elif group==5:
        pale=ImageOps.colorize(image.convert("L"),(145,145,145),"white").convert("L")
        values=np.array(pale).astype("<u2")*257
        encoded=pillow_heif.from_bytes("I;16",image.size,values.tobytes())
        opts["bit_depth"]=10
    elif group==6:
        image=image.convert("RGBA")
        ImageDraw.Draw(image).text((image.width-140,12),"OLD 998",font_size=24,fill=(0,0,0,0))
    elif group==9:
        # Store narrow pixels and restore their 2:1 display aspect.
        image=image.resize((image.width//2,image.height),Image.Resampling.LANCZOS)
        opts["pixel_aspect_ratio"]=(2,1)
    if encoded is None:
        encoded=pillow_heif.from_pillow(full if group==4 else image)
    encoded.save(out,**opts)
    data=out.getvalue()
    if group==0:
        return edit_container(data,relation=(b"thmb",1,2))
    if group==4:
        payload=struct.pack(">IIIIiIiI",image.width,1,image.height,1,-100,1,0,1)
        return edit_container(data,prop=(1,atom(b"clap",payload)))
    if group==7:
        return edit_container(data,prop=(1,atom(b"auxC",bytes(4)+b"urn:mpeg:hevc:2015:auxid:2\0")),
                              relation=(b"auxl",1,2))
    return data
