"""Pixel-authored visual fixtures with expected transcripts and source positions."""

import re
import unicodedata
from functools import partial
from io import BytesIO

from fixtures import Case, PairedCase
from interactions import build as interactions
from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from visual_track_codecs import (
    bmp_scan,
    gif_scan,
    jpeg_scan,
    png_scan,
    tiff_scan,
    webp_scan,
)
from visual_track_heic import heic_scan

FORMATS = ("BMP", "GIF", "HEIC", "JPEG", "PDF", "PNG", "TIFF", "WEBP")
LITERALS = {
    161: ["Account 000047", "Comparison 47"],
    162: ["Debit −12.50", "Credit +12.50"],
    163: ["DD/MM/YY 03/04/05"],
    164: ["Hyphen A-B", "Range A–B"],
    165: ["Night shift 23:59–00:01"],
    166: ["மதுரை", "Madurai"],
    167: ["क्षेत्र", "Code A047"],
    168: ["English report", "تقرير 047"],
    169: ["Cafe\u0301", "Cafe"],
    170: ["Typed 1/2", "Printed ½"],
    171: ["Languages C++ / C#"],
    172: ["Price ₹1,234.50"],
    173: ["Code AB-", "01"],
    174: ["Equation 2 < 3 & 5 > 4"],
    175: ["Low dose 0.5 mg", "High dose 5 mg"],
    176: ["Fees 7", "Fees 11", "Fees 19"],
}


def ids():
    from visual_track_holdout import case_ids
    result = {f"{fmt}-{n}" for fmt in FORMATS for n in LITERALS if (fmt,n) != ("PDF",161)}
    for fmt in ("PNG","BMP","JPEG","TIFF","GIF","WEBP","HEIC"):
        result.update(f"{fmt}-{i:03}" for i in range(1,81))
    result.update(f"PDF-{n:03}" for n in range(1,81) if n not in {1,9,17,25,33})
    result.add("PDF-178")
    for fmt in FORMATS:
        result.update(f"{fmt}-{i:03}" for i in range(81,161) if (fmt,i) not in {("PDF",81),("PDF",89)})
        for n in (*range(177,185),191,192):
            if (fmt,n) not in {("PDF",177),("PDF",178)}:
                result.add(f"{fmt}-{n}")
    return result | case_ids()


def text_font(s, size=48):
    south_asian = re.search(r"[\u0900-\u097f\u0b80-\u0bff]", s)
    return ImageFont.truetype("Nirmala.ttc" if south_asian else "arial.ttf", size)


def place(image, labels, xy, text, *, font=None, ink="black", page=1):
    draw = ImageDraw.Draw(image)
    font = font or text_font(text)
    opts = {"direction": "rtl"} if re.search(r"[\u0600-\u06ff]", text) else {}
    draw.text(xy, text, fill=ink, font=font, **opts)
    labels.append({"text": text, "page": page, "bbox": list(draw.textbbox(xy, text, font=font, **opts))})


def encode(fmt, image):
    out = BytesIO()
    if fmt == "PDF":
        canvas = Canvas(out, pagesize=image.size, invariant=1)
        canvas.drawImage(ImageReader(image), 0, 0, *image.size)
        canvas.save()
    elif fmt == "HEIC":
        from pillow_heif import from_pillow
        from_pillow(image).save(out, quality=92)
    elif fmt == "WEBP":
        image.save(out, fmt, lossless=True)
    elif fmt == "JPEG":
        image.save(out, fmt, quality=95)
    else:
        image.save(out, fmt)
    return out.getvalue()


def build(key):
    fmt, ident = key.split("-")
    if int(ident)>=193:
        from visual_track_holdout import build as heldout
        return heldout(key)
    if key=="HEIC-178":
        from api_cases import native_payload
        return Case(key,native_payload("heic"),"error",[422,"dependency"],"failed")
    if fmt=="PDF" and (int(ident)<=80 or int(ident)==178):
        from visual_track_pdf import build as pdf
        return pdf(key)
    if int(ident) <= 80:
        return native(key)
    if int(ident) <= 160:
        from visual_track_layout import build as layout
        return layout(key)
    if int(ident)>=177:
        from visual_track_edges import build as edge
        return edge(key)
    lines = LITERALS[int(ident)]
    image = Image.new("RGB", (950, 82 * len(lines) + 100), "white")
    facts = []
    for i, text in enumerate(lines):
        place(image, facts, (45, 35 + i * 82), text)
    return Case(key, encode(fmt,image), "vision-lines", {"pages":[list(image.size)], "lines":facts})


def submit_without_heic(case):
    """Simulate a missing optional package in a one-shot HTTP server isolated from all other requests."""
    import subprocess
    import sys
    from pathlib import Path

    from run import submit
    root=Path(__file__).resolve().parents[2]
    script="""import sys
sys.modules['pillow_heif'] = None
from http.server import HTTPServer
from app import Handler
with HTTPServer(('127.0.0.1',0), Handler) as server:
    server.timeout = 30
    print(server.server_port, flush=True)
    server.handle_request()
"""
    with subprocess.Popen([sys.executable,"-c",script],cwd=root,stdout=subprocess.PIPE,text=True) as worker:
        try:
            port=int(worker.stdout.readline())
            return submit(f"http://127.0.0.1:{port}/api/document",case)
        finally:
            worker.terminate()


def native(key):
    fmt, n = key.split("-")
    group=(int(n)-1)//8
    def make(units, alternate=False, big_endian=False):
        size = 28
        w = 515 if fmt == "BMP" and group==2 else 521
        labels=[]
        pages=[]
        multi = (fmt=="PNG" and group==9 or fmt=="TIFF" and group in {0,7,9}
                 or fmt=="GIF" and group in {1,3,4,5,9} or fmt=="WEBP" and group in {3,4,5})
        for frame in range(2 if multi else 1):
            lines = []
            for target,value in units:
                if target and (fmt=="PNG" and group in {0,5} or fmt=="GIF" and group==0):
                    lines.extend(["Top "+value,"Bottom "+value])
                elif target and fmt=="JPEG" and group==8:
                    lines.append("17 "+value)
                else:
                    lines.append(value)
            if multi:
                lines=[("Sheet A " if frame==0 else "Sheet B ")+v for v in lines]
            h=44+len(lines)*50
            blend=fmt=="WEBP" and group==4
            xy = [(25,22+i*50+(h if blend and frame else 0)) for i in range(len(lines))]
            if fmt=="HEIC" and group==1:
                xy=[(230,y) for x,y in xy]
            if blend: h*=2
            if fmt=="JPEG" and group==9 or fmt=="WEBP" and group==8:
                xy=[(w-int(text_font(line,size).getlength(line))-8,y) for (x,y),line in zip(xy,lines)]
            if alternate:
                # Independently typeset the scan with ReportLab/PDFium instead of Pillow's rasterizer.
                import pypdfium2
                out=BytesIO()
                c=Canvas(out,pagesize=(w,h),invariant=1)
                c.setFont("Helvetica",size)
                for (x,y),line in zip(xy,lines):
                    c.drawString(x,h-y-size,line)
                c.save()
                with pypdfium2.PdfDocument(out.getvalue()) as doc:
                    page=doc[0]
                    try:
                        bitmap=page.render()
                        im=bitmap.to_pil().convert("RGB")
                        bitmap.close()
                    finally:
                        page.close()
                for (x,y),line in zip(xy,lines):
                    crop=ImageOps.invert(im.crop((0,y,w,min(h,y+50)))).getbbox()
                    labels.append({"text":line,"page":frame+1,"bbox":[crop[0],crop[1]+y,crop[2],crop[3]+y]})
            else:
                im=Image.new("RGB",(w,h),"white")
                for p,line in zip(xy,lines):
                    place(im,labels,p,line,font=text_font(line,size),page=frame+1)
            pages.append(im)
        second=pages[-1] if multi else None
        if fmt=="TIFF":
            data=tiff_scan(group,pages[0],second,alternate=big_endian)
        else:
            data={"BMP":bmp_scan,"JPEG":jpeg_scan,"PNG":png_scan,"GIF":gif_scan,"WEBP":webp_scan,"HEIC":heic_scan}[fmt](group,pages[0],second)
        if fmt=="GIF" and group==4:
            labels.extend([dict(f,page=3) for f in labels if f["page"]==1])
            pages.append(pages[0])
        if fmt=="WEBP" and group==4:
            first=[f for f in labels if f["page"]==1]
            labels=first+[dict(f,page=2) for f in first]+[f for f in labels if f["page"]==2]
        facts={"pages":[list(im.size) for im in pages],"lines":labels}
        if fmt=="PNG" and group==0 or fmt=="JPEG" and group in {3,4} or fmt=="HEIC" and group in {1,2,3,9}:
            facts["geometry"]=True
        return Case(key,data,"vision-lines",facts)
    if fmt=="TIFF" and group==3:
        ends={}
        for label,big in [("little-endian",False),("big-endian",True)]:
            item=interactions(key,partial(make, big_endian=big))
            if isinstance(item,PairedCase):
                ends.update({label+"-"+name:part for name,part in item.specimens.items()})
            else: ends[label]=item
        return PairedCase(key,ends)
    return interactions(key,make)


def norm(s, wrap=False):
    s = " ".join(unicodedata.normalize("NFC", s).split())
    return re.sub(r"(?<=AB-) (?=01)", "", s) if wrap else s


def box(record, reference, size):
    if not reference:
        return record.get("bbox")
    coords = record.get("metadata", {}).get("coordinates") or {}
    pts = coords.get("points") or []
    w,h = coords.get("layout_width"), coords.get("layout_height")
    if not pts or not w or not h:
        return None
    x,y = zip(*pts)
    return [min(x)*size[0]/w, min(y)*size[1]/h, max(x)*size[0]/w, max(y)*size[1]/h]


def check(case, elements, reference):
    if case.kind=="vision-holdout":
        from visual_track_holdout import check as heldout_check
        return heldout_check(case,elements,reference)
    facts = case.gold
    lines = facts["lines"]
    pages = facts["pages"]
    batches = {}
    for e in elements:
        if facts.get("tables") and e.get("type","").lower()=="table":
            from run import table_rows
            e=dict(e,text=" ".join(value for matrix in table_rows([e],reference) for row in matrix for value in row))
        if e["text"].strip():
            p = e.get("metadata", {}).get("page_number") if reference else e.get("page")
            batches.setdefault(p, []).append(e)
    wanted = sorted({f["page"] for f in lines})
    result = {"source page sequence": list(batches) == wanted}
    if facts.get("blank"):
        result["accounted blank pages"] = [
            e.get("metadata",{}).get("page_number") if reference else e.get("page") for e in elements
            if (e.get("type")=="PageBreak" if reference else e.get("page_status")=="blank")] == facts["blank"]
    for p in wanted:
        records = batches.get(p, [])
        page_gold = [f for f in lines if f["page"] == p]
        expected = norm(" ".join(f["text"] for f in page_gold), case.id.endswith("-173"))
        actual = norm(" ".join(e["text"] for e in records), case.id.endswith("-173"))
        result[f"page {p} ordered exact transcript"] = actual == expected
        if facts.get("geometry"):
            from run import overlap
            rects = [box(e, reference, pages[p-1]) for e in records]
            result[f"page {p} printed bounds"] = len(rects) == len(page_gold) and all(
                rect and overlap(rect, f["bbox"]) >= .70 for rect,f in zip(rects,page_gold))
        if facts.get("bounds"):
            rects=[box(e,reference,pages[p-1]) for e in records]
            width,height=pages[p-1]
            result[f"page {p} bounds within actual image"] = bool(rects) and all(
                rect and 0<=rect[0]<rect[2]<=width and 0<=rect[1]<rect[3]<=height for rect in rects)
    if facts.get("tables"):
        from run import table_rows
        matrices=table_rows(elements,reference)
        def normalized(rows):
            return [[norm(cell) for cell in row] for row in rows]
        result["row and column membership"] = [normalized(m) for m in matrices] == [normalized(m) for m in facts["tables"]]
    return result
