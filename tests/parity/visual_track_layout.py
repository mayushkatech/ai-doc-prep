"""Visual labels and coordinates for layouts shared by the eight image/PDF tracks."""
from pathlib import Path
from io import BytesIO
from math import radians,cos,sin
import subprocess

from PIL import Image, ImageDraw, ImageOps, ImageEnhance
from fixtures import Case
from interactions import build as interact
from visual_track import place, text_font, encode


def build(key):
    fmt,n=key.split("-")
    group=(int(n)-81)//8
    def render(units,alternate=False):
        w=780 if alternate else 740
        sizes={0:210,1:175,2:75,3:140,4:94,5:75,6:140,7:170,8:130,9:195}
        h=30+sum(sizes[group] if feat else 42 for feat,_ in units)
        im=Image.new("RGB",(w,h),"white")
        facts=[]
        matrices=[]
        y=15
        left=35 if alternate else 22
        draw=ImageDraw.Draw(im)
        def label(x,yy,s,ink="black",fs=30):
            place(im,facts,(x,yy),s,ink=ink,font=text_font(s,fs))
        for feat,value in units:
            if not feat:
                label(left,y,value)
                y+=42
                continue
            if group==0:
                label(w//3,y,"Ledger "+value,fs=41)
                label(left,y+75,"West ledger")
                label(left,y+125,"West close")
                label(w//2+20,y+75,"East ledger")
                label(w//2+20,y+125,"East close")
            elif group in {1,9}:
                xs=[left,left+170,left+445,w-20]
                ys=[y+8,y+66,y+150 if group==9 else y+126]
                for x in xs: draw.line((x,ys[0],x,ys[-1]),fill="black",width=2)
                for v in ys: draw.line((xs[0],v,xs[-1],v),fill="black",width=2)
                rows=[["Code","Note","Amount"],[value,"","75"]]
                if group==9: rows[1][1]="West parcel\nFinal item"
                for ri,row in enumerate(rows):
                    for ci,entry in enumerate(row):
                        for li,s in enumerate(entry.splitlines()):
                            label(xs[ci]+6,ys[ri]+4+32*li,s,fs=26)
                matrices.append(rows)
            elif group==2:
                label(left,y,value,fs=37)
                label(left+230,y-4,"மதுரை",fs=37)
            elif group==3:
                label(left,y,"हिन्दी लेख",fs=40)
                label(left,y+68,value)
            elif group==4:
                for x,s in [(left,"O0 "+value),(w//2,"I1 "+value)]:
                    draw.rectangle((x,y+5,x+275,y+68),outline="gray",width=2)
                    label(x+10,y+10,s)
            elif group==5:
                label(left,y,"Balance "+value,ink=(174,174,174),fs=38)
            elif group==6:
                label(left,y,"Upper "+value)
                draw.rectangle((0,y+60,w,y+135),fill=(20,20,20))
                label(left,y+72,"Lower "+value,ink="white")
            elif group==7:
                photo=Path(__file__).resolve().parents[2]/".runtime/parity/ref312/Lib/site-packages/matplotlib/mpl-data/sample_data/grace_hopper.jpg"
                with Image.open(photo) as original:
                    patch=ImageOps.fit(original,(155,115))
                    im.paste(ImageEnhance.Brightness(patch).enhance(.62),(left,y))
                label(left,y+115,"Portrait "+value)
            elif group==8:
                label(left,y,"Account "+value)
                label(left+240,y+56,"Amount 75")
            y+=sizes[group]
        if group==8:
            im=im.rotate(-3,Image.Resampling.BICUBIC,expand=True,fillcolor="white")
        if alternate and fmt in {"PNG","JPEG","TIFF","BMP","GIF","WEBP"}:
            # Feed the independently laid-out second specimen to FFmpeg's encoder.
            buf=BytesIO()
            im.save(buf,"PNG")
            codec={"PNG":"png","JPEG":"mjpeg","TIFF":"tiff","BMP":"bmp","GIF":"gif","WEBP":"libwebp"}[fmt]
            p=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-i","pipe:0","-frames:v","1",
                              "-threads","1","-vcodec",codec,"-f","image2pipe","pipe:1"],input=buf.getvalue(),
                             capture_output=True,check=True,timeout=30)
            data=p.stdout
        else:
            data=encode(fmt,im)
        gold={"pages":[list(im.size)],"lines":facts}
        if matrices: gold["tables"]=matrices
        return Case(key,data,"vision-lines",gold)
    return interact(key,render)
