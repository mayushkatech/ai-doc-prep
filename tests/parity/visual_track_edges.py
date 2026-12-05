"""Image recovery, document boundaries and public-export fixtures."""
from dataclasses import replace
from io import BytesIO
from pathlib import Path
import struct

import numpy as np
import tifffile
from PIL import Image, ImageDraw
from fixtures import Case, PairedCase
from visual_track import place, encode, text_font
from visual_track_codecs import bmp_scan, jpeg_scan, dump


def build(key):
    fmt,n=key.split("-")
    n=int(n)
    if n in {191,192}:
        def file(labels):
            # A single colum of 125 lines fits the documented 40 MP per-image limit.
            image=Image.new("RGB",(530,32+len(labels)*45),"white")
            facts=[]
            for i,s in enumerate(labels):
                place(image,facts,(20,14+i*45),s,font=text_font(s,28))
            return Case(key,encode(fmt,image),"vision-lines",{"lines":facts,"pages":[list(image.size)]},filename="ledger."+fmt.lower())
        if n==191:
            return PairedCase(key,{"first":file(["North office 47"]),"second":file(["South office 58"])})
        doc=file([f"Entry {i:03} total {i}" for i in range(1,126)])
        return PairedCase(key,{"canonical":doc,"preview":replace(doc,endpoint="convert")})
    if n in (177,178):
        if (fmt,n) in {("PNG",178),("TIFF",178),("GIF",177),("WEBP",177)}:
            frames=[]
            facts=[]
            for frame in range(1,102):
                im=Image.new("RGB",(420,85),"white")
                place(im,facts,(24,16),f"Record {frame:03}",font=text_font("x",35),page=frame)
                frames.append(im)
            out=BytesIO()
            if fmt=="TIFF":
                with tifffile.TiffWriter(out) as writer:
                    for im in frames: writer.write(np.asarray(im.convert("L")),metadata=None,compression="deflate")
            else:
                frames[0].save(out,fmt,save_all=True,append_images=frames[1:],duration=100,loop=0)
            return Case(key,out.getvalue(),"vision-lines",{"lines":facts[:100],"pages":[list(im.size)]*100},
                        "partial","first 100 image frames")
        if (fmt,n) in {("JPEG",178),("BMP",178)}:
            im=Image.new("RGB",(365,90),"white")
            facts=[]
            place(im,facts,(20,12),"Ledger 47",font=text_font("x",40))
            data=(jpeg_scan if fmt=="JPEG" else bmp_scan)(10,im)
            return Case(key,data,"vision-lines",{"lines":facts,"pages":[list(im.size)],"bounds":True})
        if fmt=="TIFF":
            out=BytesIO()
            facts=[]
            with tifffile.TiffWriter(out) as tif:
                for frame in (1,2):
                    im=Image.new("L",(500,80),"white")
                    place(im,facts,(20,10),f"Invoice {frame}",font=text_font("x",39),page=frame)
                    tif.write(np.asarray(im),metadata=None,compression="deflate")
            data=bytearray(out.getvalue())
            with tifffile.TiffFile(out.getvalue() and BytesIO(data)) as tif:
                start=tif.pages[1].dataoffsets[0]
                size=tif.pages[1].databytecounts[0]
            data[start:start+size]=b"\0"*size
            return Case(key,bytes(data),"vision-lines",{"lines":facts[:1],"pages":[[500,80]]},"partial","frame 2")
        signatures={"PNG":b"\x89PNG\r\n\x1a\n","JPEG":b"\xff\xd8\xff\xc0\0","BMP":b"BM"+b"\0"*52,
                    "GIF":b"GIF89a\1","WEBP":b"RIFF\x10\0\0\0WEBP","HEIC":b"\0\0\0\x18ftypheic\0\0\0\0mif1heic"}
        return Case(key,signatures[fmt],"error",[422,"damaged"],"failed")
    facts=[]
    im=Image.new("RGB",(900,360),"white")
    draw=ImageDraw.Draw(im)
    def line(x,y,s,size=40):
        place(im,facts,(x,y),s,font=text_font(s,size))
    if n==179:
        line(30,80,"௧௨௩");line(445,80,"ID A047")
    if n==180:
        gradient=np.linspace(242,139,im.width,dtype=np.uint8)[None,:].repeat(im.height,axis=0)
        im=Image.fromarray(gradient).convert("RGB")
        for x,y,s in [(20,20,"North 17"),(600,20,"East 24"),(20,265,"West 37"),(600,265,"South 48")]:
            line(x,y,s)
    if n==181:
        line(210,130,"Date 2026-03-17",52)
        draw.ellipse((480,95,635,233),outline=(198,129,129),width=3)
    if n==182:
        for i,(name,num) in enumerate(zip(("West","East","North","South"),("17","24","37","48"))):
            line(20+i*218,50,name)
            line(20+i*218,172,"End "+num)
    if n==183:
        for i,s in enumerate(("Approved","Reviewed","Filed")):
            y=35+i*92
            draw.rectangle((20,y+6,51,y+37),outline="black",width=2)
            line(78,y,s)
    if n==184:
        line(26,105,"Balance")
        for x in range(206,650,10):
            draw.ellipse((x,143,x+2,145),fill=(180,180,180))
        line(680,105,"147.50")
    return Case(key,encode(fmt,im),"vision-lines",{"lines":facts,"pages":[list(im.size)]})
