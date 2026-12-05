"""Page-native PDF stimuli, including incremental revisions and ToUnicode subsets."""
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, DecodedStreamObject, ContentStream

from interactions import build as interact
from fixtures import Case


def build(key):
    n=int(key[-3:])
    group=(n-1)//8
    if n==178:
        return damaged_page(key)
    def make(units,alternate=False):
        out=BytesIO()
        canvas=Canvas(out,pagesize=(500,500),invariant=1,pageCompression=int(alternate))
        lines=[]
        sizes=[]
        matrices=[]
        blank=[]
        counter=0
        h=500
        y=420
        def finish():
            nonlocal counter,y
            canvas.showPage()
            sizes.append([500,h])
            counter+=1
            y=420
        def emit(s, x=45, yy=None, bbox=None):
            yy=y if yy is None else yy
            width=pdfmetrics.stringWidth(s,"Helvetica",20)
            lines.append({"text":s,"page":counter+1,"bbox":bbox or [x,h-yy-15,x+width,h-yy]})
        def text(s,x=45,yy=None):
            yy=y if yy is None else yy
            canvas.setFont("Helvetica",20)
            canvas.drawString(x,yy,s)
            emit(s,x,yy)
        def raster(s):
            im=Image.new("RGB",(580,88),"white")
            d=ImageDraw.Draw(im)
            font=ImageFont.truetype("arial.ttf",52)
            d.text((6,5),s,font=font,fill="black")
            bbox=d.textbbox((6,5),s,font=font)
            canvas.drawImage(ImageReader(im),45,y-14,232,35.2)
            return [45+bbox[0]*.4,h-y-21.2+bbox[1]*.4,45+bbox[2]*.4,h-y-21.2+bbox[3]*.4]
        for target,s in units:
            if y<100: finish()
            if not target:
                text(s)
                y-=38
                continue
            if group in {0,7}:
                rect=raster(s)
                t=canvas.beginText(47 if group==7 else 45,y-1 if group==7 else y)
                t.setFont("Helvetica",20)
                if group==7:t.setTextRenderMode(3)
                t.textOut(s)
                canvas.drawText(t)
                emit(s,bbox=rect)
            elif group==1:
                text("Ledger "+s)
                y-=65
                rect=raster("Total 47")
                emit("Total 47",bbox=rect)
            elif group==2:
                if y!=420:finish()
                canvas.setPageRotation(90)
                canvas.setCropBox((20,30,480,470))
                canvas.saveState()
                canvas.translate(120,115)
                canvas.rotate(90)
                canvas.setFont("Helvetica",20)
                canvas.drawString(0,0,s)
                canvas.restoreState()
                emit(s,bbox=[115,104,115+pdfmetrics.stringWidth(s,"Helvetica",20),120])
                finish()
                canvas.setPageRotation(0)
                canvas.setCropBox((0,0,500,500))
                continue
            elif group==3:
                if y!=420:finish()
                for row in ([s,"12"],["Later","17"]):
                    rows=[["Item","Qty"],row]
                    for x in (40,210,380):canvas.line(x,300,x,400)
                    for yy in (300,350,400):canvas.line(40,yy,380,yy)
                    for i,r in enumerate(rows):
                        for j,value in enumerate(r):
                            text(value,47+j*170,368-i*50)
                    matrices.append(rows)
                    finish()
                continue
            elif group==4:
                t=canvas.beginText(45,y)
                t.setFont("Helvetica",20)
                t.setCharSpace(-.17)
                for ch in s:t.textOut(ch)
                canvas.drawText(t)
                emit(s)
            elif group==5:
                if "LedgerSubset" not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont("LedgerSubset",str(Path("C:/Windows/Fonts/arial.ttf"))))
                line="Ofﬁce "+s
                canvas.setFont("LedgerSubset",20)
                canvas.drawString(45,y,line)
                emit(line)
            elif group==6:
                text("First "+s)
                finish()
                blank.append(counter+1)
                finish()
                text("Final "+s)
            elif group==8:
                if y!=420:finish()
                canvas.setCropBox((30,70,450,470))
                text(s)
                canvas.drawString(30,32,"Old hidden label")
                finish()
                canvas.setCropBox((0,0,500,500))
                continue
            else:
                text("Draft "+s)
                lines[-1]["text"]="Final "+s
            y-=52
        if y!=420:finish()
        canvas.save()
        data=out.getvalue()
        if group==9:
            writer=PdfWriter(BytesIO(data),incremental=True)
            for page in writer.pages:
                stream=page["/Contents"]
                if b"Draft " in stream.get_data():
                    revised=ContentStream(None,writer)
                    revised.set_data(stream.get_data().replace(b"Draft ",b"Final "))
                    page.replace_contents(revised)
            saved=BytesIO()
            writer.write(saved)
            data=saved.getvalue()
            if data.count(b"startxref")<2:raise ValueError("Missing incremental revision")
        elif alternate:
            writer=PdfWriter()
            writer.append(BytesIO(data))
            saved=BytesIO()
            writer.write(saved)
            data=saved.getvalue()
        gold={"pages":sizes,"lines":lines}
        if blank:gold["blank"]=blank
        if matrices:gold["tables"]=matrices
        if group in {2,7}:gold["geometry"]=True
        return Case(key,data,"vision-lines",gold)
    return interact(key,make)


def damaged_page(key):
    out=BytesIO()
    c=Canvas(out,invariant=1,pageCompression=0,pagesize=(500,500))
    for s in ("Opening 47","Middle 51","Closing 58"):
        c.drawString(50,400,s)
        c.showPage()
    c.save()
    writer=PdfWriter()
    writer.append(BytesIO(out.getvalue()))
    entry=writer.pages[1]["/Contents"]
    entry.set_data(b"not a flate stream")
    entry[NameObject("/Filter")]=NameObject("/FlateDecode")
    saved=BytesIO()
    writer.write(saved)
    return Case(key,saved.getvalue(),"vision-lines",{"pages":[[500,500]]*3,"lines":[
        {"page":1,"text":"Opening 47"},{"page":3,"text":"Closing 58"}]},"partial","page 2")
