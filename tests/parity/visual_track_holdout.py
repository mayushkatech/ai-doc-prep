"""Freeze CORD test receipts and source annotations before evaluating held-out OCR."""
import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
from itertools import combinations, pairwise
from pathlib import Path
from urllib.request import urlopen

from fixtures import Case
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
CACHE=ROOT/".runtime/parity/holdout-cord"
MANIFEST=Path(__file__).with_name("visual_holdout_manifest.json")
REV="7f0115a4b758a71d6473b8d085751692da2fef98"
SOURCE=f"https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/{REV}/data/test-00000-of-00001-9c204eb3f4e11791.parquet"
DIGEST="51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7"
FORMATS=("BMP","GIF","HEIC","JPEG","PDF","PNG","TIFF","WEBP")


def annotated_words(truth):
    words=[]
    for line in truth["valid_line"]:
        for word in line["words"]:
            q=word["quad"]
            xs=[q[f"x{i}"] for i in range(1,5)]
            ys=[q[f"y{i}"] for i in range(1,5)]
            words.append({"text":word["text"],"bbox":[min(xs),min(ys),max(xs),max(ys)],
                          "owner":line["category"],"row":word["row_id"]})
    return sorted(words,key=lambda w:(w["row"],w["bbox"][0]))


def select_gold(n,words,size,image):
    if len(words)<6:return
    counts=Counter(w["text"] for w in words)
    unique=[w for w in words if len(w["text"])>=3 and counts[w["text"]]==1]
    if n==193:
        return unique[:1] if words.index(unique[0]) <= 3 else None
    if n==194:
        return words[-2:] if all(counts[w["text"]]==1 for w in words[-2:]) else None
    if n==195:
        for i,w in enumerate(words):
            if len(w["text"])<2 or counts[w["text"]]!=2:continue
            for later in words[i+1:]:
                if later["text"]==w["text"] and later["row"]!=w["row"]:
                    return [w,later]
    if n==196:
        return next(([w] for w in unique if re.search(r"^0\d|\d[-/]\d|[A-Z0-9]-[A-Z0-9]",w["text"])),None)
    if n==197:
        # The receipt publisher supplies line indices and polygons for each word.
        # Select one distinctive word from each of five human-indexed rows.
        rows=defaultdict(list)
        for w in unique:rows[w["row"]].append(w)
        if len(rows)>=5 and sum(1 for row in rows.values() if len(row)>=2)>=2:
            return [row[0] for row in list(rows.values())[:5]]
    if n==198:
        height, width=size[1],size[0]
        heights=sorted(w["bbox"][3]-w["bbox"][1] for w in words)
        median=heights[len(heights)//2]
        for w in reversed(unique):
            l,t,r,b=w["bbox"]
            if (t>.72*height or l<.08*width or r>.92*width) and b-t<median:
                return [w]
    if n==199:
        numerical=[w for w in unique if re.fullmatch(r"[0-9]+(?:[.,][0-9]+)*",w["text"])]
        for a,b in combinations(numerical,2):
            if a["row"]!=b["row"] and len(a["text"])>=3 and len(a["text"])==len(b["text"]) and sum(x!=y for x,y in zip(a["text"],b["text"]))==1:
                return [a,b]
    if n==200:
        # Two real source conditions shared by the visual tracks. Pale printed
        # text (121) occurs beside a visually separate area of reversed text (129).
        # Validate the pixel evidence inside each original annotated word polygon.
        gray=image.convert("L")
        pale=[]
        reverse=[]
        for w in unique:
            crop=gray.crop(w["bbox"])
            if not all(crop.size):continue
            hist=crop.histogram()
            area=crop.width*crop.height
            if sum(hist[:95])<.01*area and sum(hist[95:206])>.11*area and sum(hist[225:])>.45*area:
                pale.append(w)
            if sum(hist[:85])>.48*area and sum(hist[205:])>.10*area:
                reverse.append(w)
        if pale and reverse:
            return sorted([pale[0],reverse[0]],key=words.index)


def freeze():
    import pyarrow.parquet as pq
    source=CACHE.parent/"holdout-cord-test.parquet"
    if not source.exists():
        with urlopen(SOURCE,timeout=120) as r,source.open("wb") as f:
            import shutil
            shutil.copyfileobj(r,f)
    if sha256(source.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("Unexpected CORD test archive digest")
    samples=[]
    for batch in pq.ParquetFile(source).iter_batches(batch_size=2):
        for item in batch.to_pylist():
            truth=json.loads(item["ground_truth"])
            data=item["image"]["bytes"]
            with Image.open(BytesIO(data)) as image:
                words=annotated_words(truth)
                if not words:continue
                choices={n:select_gold(n,words,image.size,image) for n in range(193,201)}
                samples.append((truth["meta"]["image_id"],data,choices))
    result={}
    used=set()
    CACHE.mkdir(exist_ok=True)
    # Assign scarce predicates first. A held-out receipt appears in only one case.
    for n in sorted(range(193,201),key=lambda i:sum(bool(s[2][i]) for s in samples)):
        candidates=[s for s in samples if s[2][n] and s[0] not in used]
        candidates.sort(key=lambda s:sum(bool(p) for p in s[2].values()))
        for fmt,(ident,data,options) in zip(FORMATS,candidates):
            used.add(ident)
            key=f"{fmt}-{n}"
            path=CACHE/f"receipt-{ident}.img"
            path.write_bytes(data)
            result[key]={"receipt":ident,"image_sha256":sha256(data).hexdigest(),"anchors":options[n]}
            if n==200:result[key]["conditions"]=[121,129]
    # Export a different held-out receipt per format with a native encoding condition
    # and three degrees of clockwise skew. Store this adaptation alongside provenance.
    for fmt,(ident,data,options) in zip(FORMATS,(s for s in samples if s[0] not in used and s[2][197])):
        key=f"{fmt}-200"
        anchors=options[197]
        (CACHE/f"receipt-{ident}.img").write_bytes(data)
        result[key]={"receipt":ident,"image_sha256":sha256(data).hexdigest(),"anchors":anchors,
                     "conditions":[145,{"PDF":49,"PNG":1,"JPEG":1,"BMP":1,"GIF":57,"TIFF":33,"HEIC":25,"WEBP":1}[fmt]],
                     "adaptation":"Clockwise 3-degree rotation and declared native representation"}
    manifest={"source":SOURCE,"archive_sha256":DIGEST,"license":"CC BY 4.0",
              "attribution":"CORD v2, NAVER CLOVA and the CORD authors",
              "adaptation":"Independent receipts re-encoded into the requested formats. Ground truth derives from publisher annotations.",
              "cases":dict(sorted(result.items()))}
    if MANIFEST.exists():
        previous = json.loads(MANIFEST.read_text(encoding="utf8"))
        if any(result.get(k)!=v for k,v in previous["cases"].items()):
            raise ValueError("Refusing to replace frozen held-out labels")
        if "label_corrections" in previous:
            manifest["label_corrections"] = previous["label_corrections"]
    MANIFEST.write_text(json.dumps(manifest,ensure_ascii=True,indent=2)+"\n",encoding="utf8")
    print(len(result),Counter(int(k[-3:]) for k in result))


def case_ids():
    return set(json.loads(MANIFEST.read_text())["cases"]) if MANIFEST.exists() else set()


def reviewed_anchors(key, anchors, review):
    anchors = list(anchors)
    for edit in review.get("replacements", []):
        matches = [i for i, anchor in enumerate(anchors)
                   if (anchor["row"], anchor["text"]) == (edit["row"], edit["publisher_text"])]
        if len(matches) != 1:
            raise ValueError(f"Label correction for {key} does not identify one publisher anchor")
        index = matches[0]
        anchors[index] = dict(anchors[index], text=edit["text"])
    if "row_order" in review:
        order = review["row_order"]
        by_row = {anchor["row"]: anchor for anchor in anchors}
        if len(by_row) != len(anchors) or Counter(order) != Counter(by_row.keys()):
            raise ValueError(f"Reviewed order for {key} must identify every publisher anchor once")
        anchors = [by_row[row] for row in order]
    return anchors


def label_identity(spec):
    return spec["image_sha256"], [(anchor["row"], anchor["text"]) for anchor in spec["anchors"]]


def build(key):
    from visual_track import encode
    manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
    spec = manifest["cases"][key]
    if review := manifest.get("label_corrections", {}).get(key):
        spec = dict(spec, anchors=reviewed_anchors(key, spec["anchors"], review))
    p=CACHE/f"receipt-{spec['receipt']}.img"
    data=p.read_bytes()
    if sha256(data).hexdigest()!=spec["image_sha256"]:raise ValueError(f"Changed receipt {p.name}")
    with Image.open(BytesIO(data)) as im:
        fmt=key.split("-")[0]
        im=im.convert("RGB")
        gold={**spec,"pages":[list(im.size)]}
        if key.endswith("-200"):
            data,gold=compound(fmt,im,gold)
        else:
            data=encode(fmt,im)
        return Case(key,data,"vision-holdout",gold)


def compound(fmt,im,gold):
    from math import cos, radians, sin

    from visual_track_codecs import (
        bmp_scan,
        gif_scan,
        jpeg_scan,
        png_scan,
        tiff_scan,
        webp_scan,
    )
    from visual_track_heic import heic_scan
    W,H=im.size
    rotated=im.rotate(-3,Image.Resampling.BICUBIC,expand=True,fillcolor="white")
    w,h=rotated.size
    angle=radians(3)
    anchors=[]
    for a in gold["anchors"]:
        x0,y0,x1,y1=a["bbox"]
        corners=[(w/2+(x-W/2)*cos(angle)-(y-H/2)*sin(angle),
                  h/2+(x-W/2)*sin(angle)+(y-H/2)*cos(angle)) for x in (x0,x1) for y in (y0,y1)]
        xs,ys=zip(*corners)
        anchors.append({**a,"bbox":[min(xs),min(ys),max(xs),max(ys)]})
    gold={**gold,"anchors":anchors,"pages":[[w,h]]}
    if fmt=="PDF":
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen.canvas import Canvas
        out=BytesIO()
        pdf=Canvas(out,pagesize=(w,h),invariant=1)
        pdf.drawImage(ImageReader(rotated),0,0,w,h)
        pdf.showPage();pdf.showPage()
        pdf.setFont("Helvetica",35)
        pdf.drawString(40,h-80,"Receipt archive")
        pdf.save()
        gold.update(pages=[[w,h]]*3,blank=2,tail="Receipt archive")
        data=out.getvalue()
    else:
        encoder,index={"PNG":(png_scan,0),"JPEG":(jpeg_scan,0),"BMP":(bmp_scan,0),
                       "GIF":(gif_scan,7),"TIFF":(tiff_scan,4),"HEIC":(heic_scan,3),"WEBP":(webp_scan,0)}[fmt]
        data=encoder(index,rotated,None)
    return data,gold


def check(case,elements,reference):
    from visual_track import box
    # Each match must cover the labelled position on the correct page. Use the
    # same granularity for counting repeated visible words in a grouped record.
    gold=case.gold
    actual=[]
    for record in elements:
        if not record.get("text"):continue
        page=record.get("metadata",{}).get("page_number") if reference else record.get("page")
        if page!=1:continue
        bounds=box(record,reference,gold["pages"][0])
        actual.extend((word,bounds) for word in record["text"].split())
    result={}
    positions=[]
    for idx,anchor in enumerate(gold["anchors"]):
        x0,y0,x1,y1=anchor["bbox"]
        cx,cy=(x0+x1)/2,(y0+y1)/2
        hits=[i for i,(s,rect) in enumerate(actual) if s==anchor["text"] and rect and
              rect[0]-2<=cx<=rect[2]+2 and rect[1]-2<=cy<=rect[3]+2]
        # For equal repeated words in one large block use transcript order and
        # require independently discriminating locations. Ambiguous owners fail.
        result[f"anchor {idx+1} text and location"]=len(hits)==1
        if len(hits)==1:positions.append(hits[0])
    result["annotated order"]=len(positions)==len(gold["anchors"]) and all(a<b for a,b in pairwise(positions))
    counts=Counter(a["text"] for a in gold["anchors"])
    result["anchor multiplicity"]=all(sum(s==token for s,rect in actual)==count for token,count in counts.items())
    if gold.get("blank"):
        def pagenum(record):
            return record.get("metadata",{}).get("page_number") if reference else record.get("page")
        result["blank page and following page"]=(
            any(pagenum(e)==gold["blank"] and (e["type"]=="PageBreak" if reference else e.get("page_status")=="blank")
                for e in elements)
            and [e["text"] for e in elements if pagenum(e)==3 and e.get("text")] == [gold["tail"]])
    return result


if __name__=="__main__":
    freeze()
