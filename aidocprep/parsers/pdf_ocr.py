"""Recover positioned text in image-only PDFs before serializing rows and columns."""
import io
import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import partial
from itertools import groupby, pairwise
from math import ceil, floor
from statistics import median

import zxingcpp
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat

from .common import table
from .ocr_language import REVIEW_THRESHOLD, layout_words, recheck_identifiers, words
from .pdf_geometry import bounds, union


@dataclass
class RasterGrid:
    bbox: tuple
    cells: list


def raster_grids(bitmap, page_box):
    """Find thin parallel rules with matching endpoints in a scanned form."""
    left, top, right, bottom = page_box
    sx, sy = bitmap.width/(right-left), bitmap.height/(bottom-top)
    height = bitmap.height
    columns = bitmap.convert("L").point(lambda v: int(v < 175)).transpose(Image.Transpose.TRANSPOSE).tobytes()
    pattern = re.compile(b"\x01{%d,}" % max(20, round(height * .12)))
    groups = []
    for x in range(bitmap.width):
        for match in pattern.finditer(columns, x*height, (x+1)*height):
            a, b = match.start()-x*height, match.end()-x*height
            group = next((g for g in groups if abs(a-g[0][1]) <= 12*sy and abs(b-g[0][2]) <= 3*sy), None)
            if group is None:
                group = []
                groups.append(group)
            group.append((x,a,b))
    for group in groups:
        strokes = []
        for stroke in group:
            if not strokes or stroke[0] > strokes[-1][-1][0]+1:
                strokes.append([])
            strokes[-1].append(stroke)
        strokes = [s for s in strokes if s[-1][0]-s[0][0] <= 2*sx]
        if len(strokes) < 3:
            continue
        edges = [left + (s[0][0]+s[-1][0])/(2*sx) for s in strokes]
        if any(b-a < 10 for a,b in pairwise(edges)):
            continue
        y0 = top + min(a for s in strokes for _,a,_ in s)/sy
        y1 = top + median(b for s in strokes for _,_,b in s)/sy
        yield RasterGrid((edges[0], y0, edges[-1], y1),
                         [(a,y0,b,y1) for a,b in pairwise(edges)])


def inside(inner, outer):
    x = (inner[0] + inner[2]) / 2
    y = (inner[1] + inner[3]) / 2
    return outer[0] <= x <= outer[2] and outer[1] <= y <= outer[3]


def review_fields(tokens):
    flagged = []

    def inspect(word):
        if word.get("reason") == "revised_reading":
            flagged.append({k: word[k] for k in ("text", "bbox", "reason")})
        elif word.get("reason") or word.get("field_issue") or word["confidence"] < REVIEW_THRESHOLD:
            keys = ("text", "bbox", "confidence", "reason", "field", "field_issue", "alternative")
            flagged.append({k: word[k] for k in keys if k in word})

    for token in tokens:
        original = token.get("word_readings")
        if original is None:
            inspect(token)
            continue
        final = token["text"].split()
        # Adjacent corrections and repeated IDs each own their original box.
        if len(original) == len(final):
            for word, text in zip(original, final):
                inspect(word if text == word["text"] else dict(word, text=text, reason="revised_reading"))
            continue
        observed = [w["text"] for w in original]
        for op, a, b, c, d in SequenceMatcher(None, observed, final, autojunk=False).get_opcodes():
            if op == "equal":
                for word in original[a:b]:
                    inspect(word)
            else:
                box = union(w["bbox"] for w in original[a:b]) if b > a else token["bbox"]
                flagged.extend({"text": word, "bbox": box, "reason": "revised_reading"} for word in final[c:d])
    return {"ocr_review": flagged} if flagged else {}


def strip_bitmap(source, crop):
    # Lossless one-bit text masks often contain sharper digits than the
    # resampled page. Check their orientation and polarity against the page.
    if source is None:
        return crop
    stream = source["stream"]
    attrs = stream.attrs
    w, h = source["srcsize"]
    if w > 4200 or h > 150 or not (crop.height/2 <= h <= crop.height*2):
        return crop
    if source.get("imagemask") and source.get("bits") == 1:
        raw = stream.get_data()
        if len(raw) != ((w+7)//8)*h:
            return crop
        native = Image.frombytes("1", (w,h), raw).convert("L")
        if attrs.get("Decode", attrs.get("D", [0,1])) == [1,0]:
            native = ImageOps.invert(native)
    elif source.get("bits") == 8 and not attrs.get("Decode") and not attrs.get("D"):
        raw = stream.get_data()
        cs = getattr(attrs.get("ColorSpace"), "name", None)
        if cs == "DeviceGray" and len(raw) == w*h:
            native = Image.frombytes("L", (w,h), raw)
        elif cs == "DeviceRGB" and len(raw) == 3*w*h:
            native = Image.frombytes("RGB", (w,h), raw).convert("L")
        else:
            return crop
    else:
        return crop
    aligned = native.resize(crop.size)
    delta = ImageChops.difference(aligned, crop)
    if ImageStat.Stat(delta).mean[0] < 60:
        return native
    if source.get("imagemask"):
        # Transparent glyphs can sit across two paper colors. Check that their
        # ink is actually visible in each section before using the clean mask.
        ink = aligned.point(lambda v: 255 if v < 56 else 0)
        hist = crop.histogram(ink)
        color = max(range(256), key=hist.__getitem__)
        painted = crop.point(lambda v: 255 if abs(v-color) <= 8 else 0)
        paper = aligned.point(lambda v: 255 if v > 220 else 0)
        step = max(12, crop.height)
        for x in range(0, crop.width, step):
            area = (x, 0, min(crop.width, x+step), crop.height)
            on, off = ink.crop(area), paper.crop(area)
            if not on.getbbox():
                continue
            part = painted.crop(area)
            if not off.getbbox() or ImageStat.Stat(part,on).mean[0] - ImageStat.Stat(part,off).mean[0] < 45:
                return crop
        if ink.getbbox():
            return native
    return crop


def reread_mask(text, crop, ocr):
    # Constrain only standalone, visibly masked groups. The visible digits
    # and their positions on either side of the mask must agree.
    if re.match(r"A[lI1]c\s+\d{1,6}X{2}", text):
        ink = crop.point(lambda v: 255 if v < 128 else 0)
        columns = ink.getprojection()[0]
        for occupied, xs in groupby(range(crop.width), key=columns.__getitem__):
            xs = list(xs)
            if not occupied and xs[0] and len(xs) >= .32*crop.height:
                prefix = crop.crop((0,0,xs[0]+len(xs)//2,crop.height))
                sample = ImageOps.expand(prefix.resize((round(prefix.width*1.5),round(prefix.height*1.5)),
                                                       Image.Resampling.LANCZOS), border=14, fill=255)
                if ocr(sample, ("--psm","7")) == "A/c":
                    return "A/c" + text[3:]
                break
    original = re.fullmatch(r"(\d{0,6})[A-Z* ]{4,24}(\d{2,6})", text)
    if not original or text.count("X") < 3:
        return text
    sample = ImageOps.expand(crop, border=14, fill=255)
    reading = ocr(sample, ("--psm","7","-c","tessedit_char_whitelist=0123456789X* "))
    candidate = re.fullmatch(r"(\d{0,6})[X* ]{4,24}(\d{2,6})", reading)
    if candidate and candidate.groups() == original.groups() and ("*" in reading) == ("*" in text):
        return reading
    return text


def strip_barcode(crop, box):
    """Decode a strip of parallel bars directly from the visible page pixels."""
    if crop.width < 2*crop.height or crop.height < 12:
        return None
    ink = crop.point(lambda v: 255 if v < 128 else 0)
    middle = ink.crop((0,ink.height//2,ink.width,ink.height//2+1)).tobytes()
    if sum(a!=b for a,b in pairwise(middle)) < 20:
        return None
    for y in (ink.height//8, 7*ink.height//8):
        row = ink.crop((0,y,ink.width,y+1)).tobytes()
        if sum(a!=b for a,b in zip(middle,row)) > .05*ink.width:
            return None
    value = zxingcpp.read_barcode(ImageOps.expand(crop,border=20,fill=255))
    if value and value.valid and value.text:
        return {"type":"barcode", "text":value.text, "barcode_format":value.format.name,
                "method":"barcode", "bbox":box}
    return None


def glyph_groups(crop, text, symbols):
    """Associate OCR symbols with connected columns of ink, including touching letters."""
    ink = crop.point(lambda value: 255 if value < 128 else 0)
    columns = ink.getprojection()[0]
    compact = text.replace(" ", "")
    spans = []
    for occupied, indices in groupby(range(len(columns)), key=columns.__getitem__):
        if occupied:
            span = list(indices)
            spans.append((span[0],span[-1]+1))
    if len(spans) == len(compact):
        labels = list(compact)
    elif "".join(c for c,_ in symbols) == compact:
        labels = ["".join(c for c, center in symbols if left <= center < right)
                  for left, right in spans]
        if "".join(labels) != compact:
            return []
    else:
        return []
    groups = []
    for (left,right), label in zip(spans, labels):
        glyph = ink.crop((left, 0, right, ink.height))
        glyph = glyph.crop(glyph.getbbox()).convert("1")
        groups.append(((glyph.size, glyph.tobytes()), label))
    return groups


def resolve_glyphs(readings):
    # Observe the same printed shape in independent strings from this page.
    # Numeric and alphabetic words provide stronger anchors than mixed codes.
    evidence = defaultdict(lambda: defaultdict(set))
    anchors = defaultdict(lambda: defaultdict(set))
    for token, groups in readings:
        text = token["text"]
        offset = 0
        compact_to_word = [word for word in text.split() for _ in word]
        for key, label in groups:
            if not label:
                continue
            word = compact_to_word[offset]
            offset += len(label)
            evidence[key][label].add(text)
            if token["confidence"] >= 75 and (word.isalpha() or re.fullmatch(r"[0-9.,-]+", word)):
                anchors[key][label].add(text)
    labels = {}
    for key, votes in evidence.items():
        clean = anchors[key]
        if len(clean) == 1 and max(map(len,clean.values())) >= 2:
            labels[key] = next(iter(clean))
        elif len(clean) <= 1:
            winner = max(votes, key=lambda char: len(votes[char]))
            support = len(votes[winner])
            if support >= 3 and 3*support >= 2*sum(map(len,votes.values())) and (not clean or winner in clean):
                labels[key] = winner
    for token, groups in readings:
        text = token["text"]
        if groups and any(c.isdigit() for c in text) and any(c.isalpha() for c in text):
            pos = 0
            corrected = []
            for key, chars in groups:
                while text[pos:pos+1] == " ":
                    corrected.append(" ")
                    pos += 1
                # Keep OCR spaces even if an ink group spans a word boundary.
                if not text.startswith(chars, pos):
                    break
                replacement = labels.get(key, chars)
                confusable = any(set(chars + replacement) <= set(group) for group in
                                 ("O0", "Il1", "Z2", "S53", "B8"))
                corrected.append(replacement if confusable else chars)
                pos += len(chars)
            if pos == len(text):
                token["text"] = "".join(corrected)
        yield token


def valid_gstin(value):
    if not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]", value):
        return False
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    total = 0
    for i, char in enumerate(value[:-1]):
        quotient, remainder = divmod(alphabet.index(char)*(1+i%2), 36)
        total += quotient + remainder
    return alphabet[-total % 36] == value[-1]


def reread_identifier(text, crop, ocr):
    # Select among actual readings of the image. Never manufacture a check
    # digit or replace an arbitrary reference solely to satisfy a format.
    ifsc = re.fullmatch(r"(IFSC(?:\s+CODE)?\s*:\s*)([A-Z0-9]{10,13})", text, re.IGNORECASE)
    gst_like = re.fullmatch(r"[0-9OISBZ]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]{2,5}", text)
    if ifsc:
        if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc[2]):
            return text
    elif not gst_like or valid_gstin(text):
        return text
    digits = ""
    if gst_like:
        projection = crop.point(lambda v: 255 if v < 128 else 0).getprojection()[0]
        spans = [list(g) for occupied,g in groupby(range(crop.width),key=projection.__getitem__) if occupied]
        if len(spans) >= 2:
            prefix = crop.crop((spans[0][0],0,spans[1][-1]+1,crop.height))
            digits = ocr(ImageOps.expand(prefix, border=12, fill=255),
                         ("--psm","7","-c","tessedit_char_whitelist=0123456789"))
    candidates = set()
    for scale in (.8, 1, 1.5):
        size = (max(1, round(crop.width*scale)), max(1, round(crop.height*scale)))
        sample = ImageOps.expand(crop.resize(size, Image.Resampling.LANCZOS), border=15, fill=255)
        reading = ocr(sample, ("--psm","7"))
        if ifsc:
            match = re.fullmatch(r"IFSC(?:\s+CODE)?\s*:\s*([A-Z]{4}0[A-Z0-9]{6})", reading, re.IGNORECASE)
            if match:
                candidates.add(ifsc[1]+match[1])
        else:
            observed = [reading, text]
            if re.fullmatch(r"[0-9]{2}", digits):
                observed.extend(digits+value[2:] for value in (reading,text))
            candidates.update(value for value in observed if valid_gstin(value))
    return next(iter(candidates)) if len(candidates)==1 else text


def read_strips(strips, sources, bitmap, pixel_box, ocr, report, number, footer_top):
    # A separate, evenly spaced OCR baseline for each original image prevents
    # grid lines and words in adjacent cells from entering the same text run.
    readings = []
    for start in range(0, len(strips), 32):
        group = strips[start:start+32]
        crops = [strip_bitmap(sources[box], bitmap.crop(pixel_box(box))) for box in group]
        height = max(c.height for c in crops) + 24
        atlas = Image.new("L", (max(c.width for c in crops)+32, height*len(crops)), 255)
        for i, crop in enumerate(crops):
            atlas.paste(crop, (16, i*height + (height-crop.height)//2))
        symbol_lines = [[] for _ in crops]
        raw_boxes = ocr(atlas, ("--psm", "6", "makebox"))
        for record in raw_boxes.splitlines():
            parts = record.split()
            if len(parts) == 6 and len(parts[0]) == 1:
                a,b,c,d = map(int, parts[1:5])
                index = int(atlas.height-(b+d)/2)//height
                if 0 <= index < len(crops):
                    symbol_lines[index].append((parts[0], (a+c)/2-16))
        lines = [[] for _ in crops]
        for text, box, conf, _ in words(atlas, ocr, 6):
            index = int((box[1]+box[3])/2)//height
            if 0 <= index < len(lines):
                lines[index].append((text, conf, box))
        for index, (box, crop, tokens, symbols) in enumerate(zip(group, crops, lines, symbol_lines)):
            ox, oy = 16, index*height + (height-crop.height)//2
            kx = ky = 1
            if box[1] >= footer_top and crop.width > 4*crop.height:
                # Fine print near the page edge often overlaps a colored band.
                # Read the isolated line independently of other atlas entries.
                sample = ImageOps.expand(crop.resize((round(crop.width*1.5),round(crop.height*1.5)),
                                                     Image.Resampling.LANCZOS), border=14, fill=255)
                retry = [(v,c,r) for v,r,c,_ in words(sample, ocr, 7)]
                if retry and (not tokens or min(t[1] for t in retry) >= min(t[1] for t in tokens)):
                    tokens = retry
                    symbols = []
                    ox = oy = 14
                    kx, ky = (sample.width-28)/crop.width, (sample.height-28)/crop.height
            if not tokens:
                canvas = Image.new("L", (crop.width+24, crop.height+24), 255)
                canvas.paste(crop, (12, 12))
                tokens = [(v, c, r) for v, r, c, _ in words(canvas, ocr, 7)]
                ox = oy = 12
            if tokens:
                sx, sy = (box[2]-box[0])/(crop.width*kx), (box[3]-box[1])/(crop.height*ky)
                readings_on_strip = [{"text":v, "confidence":conf,
                    "bbox":(box[0]+(a-ox)*sx, box[1]+(b-oy)*sy, box[0]+(c-ox)*sx, box[1]+(d-oy)*sy)}
                    for v,conf,(a,b,c,d) in tokens]
                token = {"text": " ".join(t[0] for t in tokens), "bbox": box,
                         "confidence": round(min(t[1] for t in tokens)), "word_readings":readings_on_strip}
                token["text"] = reread_mask(token["text"], crop, ocr)
                readings.append((token, glyph_groups(crop, token["text"], symbols)))
            elif crop.getextrema()[0] < 128:
                report.skip(f"No text recognized in an image on page {number} at {tuple(round(n) for n in box)}.")
    has_tax_label = any(re.search(r"\bGST(?:IN|N)?\b", token["text"], re.IGNORECASE) for token, _ in readings)
    resolved = list(resolve_glyphs(readings))
    for line in line_groups(resolved):
        for left, right in pairwise(line):
            prefix = re.search(r"\bGST(?:IN|N)?\s*:\s*(\d{1,2})$", left["text"], re.IGNORECASE)
            if not prefix or not re.fullmatch(r"[A-Z0-9]{13,14}", right["text"]):
                continue
            box = right["bbox"]
            if abs(box[0]-left["bbox"][2]) > box[3]-box[1]:
                continue
            crop = strip_bitmap(sources[box], bitmap.crop(pixel_box(box)))
            candidates = {prefix[1] + right["text"]}
            for scale in (1, 1.5):
                sample = crop.resize((round(crop.width*scale),round(crop.height*scale)),Image.Resampling.LANCZOS)
                candidates.add(prefix[1] + ocr(ImageOps.expand(sample,border=14,fill=255), ("--psm","7")))
            if len(prefix[1]) == 1 and not any(valid_gstin(v) for v in candidates):
                projection = crop.point(lambda v: 255 if v<128 else 0).getprojection()[0]
                span = next((list(xs) for ink,xs in groupby(range(crop.width),key=projection.__getitem__) if ink), [])
                if span and len(span) <= crop.height:
                    glyph = crop.crop((span[0],0,span[-1]+1,crop.height))
                    digit = ocr(ImageOps.expand(glyph,border=14,fill=255),
                                ("--psm","10","-c","tessedit_char_whitelist=0123456789"))
                    if re.fullmatch(r"\d",digit):
                        candidates.update(v[:1]+digit+v[2:] for v in list(candidates))
            valid = {v for v in candidates if valid_gstin(v)}
            if len(valid) == 1:
                left["text"] = left["text"][:prefix.start(1)].rstrip()
                right["text"] = valid.pop()
    for token in resolved:
        is_tax_id = has_tax_label and re.match(r"[0-9OISBZ]{2}[A-Z]{5}\d{4}", token["text"])
        if is_tax_id or re.match(r"IFSC\b", token["text"], re.IGNORECASE):
            box = token["bbox"]
            crop = strip_bitmap(sources[box], bitmap.crop(pixel_box(box)))
            token["text"] = reread_identifier(token["text"], crop, ocr)
        yield token


def line_groups(tokens):
    lines = []
    for token in sorted(tokens, key=lambda t: sum(t["bbox"][1::2])/2):
        box = token["bbox"]
        cy = (box[1]+box[3])/2
        if lines:
            anchor = lines[-1][0]["bbox"]
            if abs(cy-(anchor[1]+anchor[3])/2) <= .55 * max(box[3]-box[1], anchor[3]-anchor[1]):
                lines[-1].append(token)
                continue
        lines.append([token])
    return [sorted(line, key=lambda t: t["bbox"][0]) for line in lines]


def line_elements(tokens, split_gaps=False):
    for line in line_groups(tokens):
        fragments = [[]]
        for token in line:
            a,b,_c,d = token["bbox"]
            if split_gaps and fragments[-1] and a-fragments[-1][-1]["bbox"][2] > max(18, 3*(d-b)):
                fragments.append([])
            fragments[-1].append(token)
        for fragment in fragments:
            yield {"type": "paragraph", "text": " ".join(t["text"] for t in fragment),
                   "bbox": union(t["bbox"] for t in fragment), "ocr_confidence": min(t["confidence"] for t in fragment),
                   **review_fields(fragment)}


def missing_scan_headers(tokens, grid, bitmap, pixel_box, ocr):
    first = line_groups(tokens)[0]
    _,top,_,bottom = union(t["bbox"] for t in first)
    if top - grid.bbox[1] > 12 or any(any(c.isdigit() for c in t["text"]) for t in first):
        return
    for left, _, right, _ in grid.cells:
        if any(left <= (t["bbox"][0]+t["bbox"][2])/2 < right for t in first):
            continue
        box = (left+2, top-1, right-2, bottom+1)
        crop = bitmap.crop(pixel_box(box)).convert("L")
        if ImageStat.Stat(crop).median[0] >= 100:
            continue
        sample = ImageOps.expand(ImageOps.invert(crop), border=12, fill=255)
        readings = [(text, round(conf)) for text,_,conf,_ in words(sample, ocr, 7)]
        if readings and all(conf >= 70 for _,conf in readings):
            yield {"text":" ".join(t for t,_ in readings), "confidence":min(c for _,c in readings), "bbox":box}


def grid_element(tokens, grid, box, ref):
    edges = sorted({c[0] for c in grid.cells})
    rows, confidences, review = [], [], []
    lines = line_groups(tokens)
    for line in lines:
        cells = [[] for _ in edges]
        for token in line:
            x = (token["bbox"][0]+token["bbox"][2])/2
            col = max(0, bisect_right(edges, x)-1)
            cells[col].append(token)
        rows.append([" ".join(t["text"] for t in cell) for cell in cells])
        scores = []
        for col, cell in enumerate(cells):
            marks = review_fields(cell).get("ocr_review", [])
            revised = any(word.get("reason") == "revised_reading" for word in marks)
            scores.append(None if revised else min((t["confidence"] for t in cell), default=None))
            review.extend(dict(w, row=len(rows)-1, column=col) for w in marks)
        confidences.append(scores)
    headers = []
    if sum(bool(value) for value in rows[0]) >= max(2, len(edges)-1) and all(
            not any(ch.isdigit() for ch in value) for value in rows[0]):
        count = 1
        if len(rows) > 1 and all(value.startswith(("/", "(")) for value in rows[1] if value):
            count += 1
        headers = [{"row": i, "column": j, "header": True} for i in range(count) for j in range(len(edges))]
    return table(rows, cell_structure=headers, bbox=box, table_ref=ref, column_edges=edges+[grid.bbox[2]],
                 row_bboxes=[union(t["bbox"] for t in line) for line in lines],
                 cell_ocr_confidence=confidences, **({"ocr_review":review} if review else {}))


def source_raster(source, region, rendered, max_pixels=5_000_000):
    """Prefer the embedded JPEG when its visible pixels match the page."""
    if not source or source["srcsize"][0]*source["srcsize"][1] > max_pixels:
        return rendered
    stream = source["stream"]
    if not any(getattr(f, "name", "") in {"DCTDecode", "DCT"} for f, _ in stream.get_filters()):
        return rendered
    try:
        with Image.open(io.BytesIO(stream.get_data())) as image:
            if image.size != source["srcsize"]:
                return rendered
            a,b,c,d = bounds(source)
            rect = tuple(round((v-base)*scale) for v, base, scale in
                         zip(region, (a,b,a,b), (image.width/(c-a), image.height/(d-b))*2))
            native = image.crop(rect).convert("RGB")
    except (OSError, ValueError):
        return rendered
    if min(native.size) < 1:
        return rendered
    compare_size = (min(native.width, 400), min(native.height, 180))
    diff = ImageChops.difference(native.resize(compare_size), rendered.convert("RGB").resize(compare_size))
    return native if max(ImageStat.Stat(diff).mean) < 10 else rendered


def read_band(image, scale, box, ocr):
    image = ImageOps.invert(image.convert("L"))
    size = (round(image.width*scale), round(image.height*scale))
    sample = ImageOps.expand(image.resize(size, Image.Resampling.LANCZOS), border=16, fill=255)
    dx,dy = (box[2]-box[0])/size[0], (box[3]-box[1])/size[1]
    return [(s,c,(box[0]+(x-16)*dx,box[1]+(y-16)*dy,box[0]+(z-16)*dx,box[1]+(w-16)*dy))
            for s,(x,y,z,w),c,_ in words(sample,ocr,7)]


def footer_bands(raster, region, source, ocr):
    """Read light lettering on single-line dark strips at the foot of a form."""
    gray = raster.convert("L")
    w,h = gray.size
    bottom = round(.9*h)
    dark = gray.crop((0,bottom,w,h)).point(lambda v: 255 if v < 128 else 0)
    projection = dark.resize((1,h-bottom), Image.Resampling.BOX).tobytes()
    bands = []
    for occupied, ys in groupby(range(len(projection)), lambda y: projection[y] > 128):
        if occupied:
            ys = list(ys)
            a,b = bottom+ys[0], bottom+ys[-1]+1
            if bands and a-bands[-1][1] <= .006*h:
                bands[-1][1] = b
            else:
                bands.append([a,b])
    rx, ry = (region[2]-region[0])/w, (region[3]-region[1])/h
    for a,b in bands:
        if not 8 <= b-a <= .032*h:
            continue
        strip = gray.crop((0,a,w,b))
        extent = strip.resize((w,1),Image.Resampling.BOX).point(lambda v: 255 if v < 130 else 0).getbbox()
        if extent is None or extent[2]-extent[0] < .55*w:
            continue
        start,end = extent[0]+2, extent[2]-2
        box = (region[0]+start*rx, region[1]+a*ry, region[0]+end*rx, region[1]+b*ry)
        crop = strip.crop((start,0,end,b-a))
        # Avoid combining two printed lines into a single OCR result.
        ink = crop.point(lambda v: 255 if v > 160 else 0).resize((1,crop.height),Image.Resampling.BOX).tobytes()
        lines = [len(list(rows)) for light,rows in groupby(ink,lambda v:v>5) if light]
        if sum(length >= .12*crop.height for length in lines) != 1:
            continue

        visible = [read_band(crop, 1, box, ocr), read_band(crop, 1.25, box, ocr)]
        score = lambda line: sum(t[1] for t in line)/max(1,len(line))
        best = max(visible,key=score)
        if len(best) < 3 or score(best) < 75:
            continue
        native = source_raster(source, box, crop, max_pixels=12_000_000)
        if native is not crop:
            candidate = read_band(native, 1, box, ocr)
            # Prefer native punctuation/case only when every word is also
            # independently legible in the composite at the same position.
            def letters(word):
                return "".join(c for c in word.casefold() if c.isalnum())
            if len(best) == len(candidate) and all(
                    any(len(line)==len(candidate) and letters(line[i][0])==letters(word) for line in visible)
                    for i,(word,_,_) in enumerate(candidate)):
                best = candidate
        yield {"type":"paragraph", "text":" ".join(t[0] for t in best), "bbox":box,
               "ocr_confidence":round(min(t[1] for t in best)),
               **review_fields([{"text":s,"bbox":r,"confidence":c} for s,c,r in best])}


def geometric_mark(image, text, rect):
    # OCR sometimes assigns brackets and a letter to a filled emblem. Check
    # the ink itself so colored lettering remains part of the transcription.
    if len(text) > 3:
        return False
    crop = image.crop(rect).convert("RGB")
    if min(crop.size) < 12:
        return False
    red, green, blue = crop.split()
    chroma = ImageChops.subtract(ImageChops.lighter(red, ImageChops.lighter(green, blue)),
                                 ImageChops.darker(red, ImageChops.darker(green, blue)))
    mask = chroma.point(lambda v: 255 if v > 75 else 0)
    if not mask.getbbox():
        return False
    mask = mask.crop(mask.getbbox()).resize((64, 64)).point(lambda v: 255 if v >= 128 else 0)
    diamond = Image.new("L", mask.size)
    ImageDraw.Draw(diamond).polygon([(31,0),(63,31),(32,63),(0,32)], fill=255)
    if ImageStat.Stat(ImageChops.difference(mask, diamond)).mean[0]/255 < .085:
        return True
    if text.isalnum() or not any(c.isalpha() or c in "<>◇◆" for c in text):
        return False
    density = ImageStat.Stat(mask).mean[0]/255
    symmetry = max(ImageStat.Stat(ImageChops.difference(mask, flip(mask))).mean[0]/255
                   for flip in (ImageOps.flip, ImageOps.mirror))
    core = ImageStat.Stat(mask.filter(ImageFilter.MinFilter(7))).mean[0]/255
    return density >= .35 and core > .16 and symmetry < .14


def refine_column(column, raster, region, ocr):
    """Reread fine print in its own column at a useful character height."""
    if len(line_groups(column)) < 2:
        return column
    x0,y0,x1,y1 = region
    sx, sy = raster.width/(x1-x0), raster.height/(y1-y0)
    height = median((t["bbox"][3]-t["bbox"][1])*sy for t in column)
    if not 3 <= height <= 27:
        return column
    a,b,c,d = union(t["bbox"] for t in column)
    pad = ceil(height*.55)
    left, top = max(0, floor((a-x0)*sx)-pad), max(0, floor((b-y0)*sy)-pad)
    right, bottom = min(raster.width, ceil((c-x0)*sx)+pad), min(raster.height, ceil((d-y0)*sy)+pad)
    scale = min(4, 48/height, 3600/(right-left), 1200/(bottom-top))
    if scale <= 1:
        return column
    size = (round((right-left)*scale), round((bottom-top)*scale))
    crop = raster.crop((left,top,right,bottom)).convert("L").resize(size, Image.Resampling.LANCZOS)
    padded = ImageOps.expand(crop, border=16, fill="white")
    reread = []
    for text, (a,b,c,d), conf, _ in words(padded, ocr, 6):
        box = (x0+(left+(a-16)/scale)/sx, y0+(top+(b-16)/scale)/sy,
               x0+(left+(c-16)/scale)/sx, y0+(top+(d-16)/scale)/sy)
        token = {"text":text, "bbox":box, "confidence":conf}
        if any(old.get("reason") and inside(box, old["bbox"]) for old in column):
            token["reason"] = "conflicting_readings"
        reread.append(token)
    initial = " ".join(t["text"] for line in line_groups(column) for t in line)
    revised = " ".join(t["text"] for t in reread)
    # A nearby rule can spoil a second pass. Keep the initial reading when
    # the crop loses a line or yields a substantially different text block.
    if len(line_groups(reread)) != len(line_groups(column)) or SequenceMatcher(None, initial, revised, autojunk=False).ratio() < .85:
        return column
    return reread


def distance_to_box(element, gx, gy):
    a, b, c, d = element["bbox"]
    return max(a-gx, 0, gx-c)**2 + max(b-gy, 0, gy-d)**2


def scanned_page(page, bitmap, grids, ocr, report):
    x0, y0, x1, y1 = page.bbox
    sx, sy = bitmap.width/(x1-x0), bitmap.height/(y1-y0)

    def pixel_box(box):
        return (max(0, floor((box[0]-x0)*sx)), max(0, floor((box[1]-y0)*sy)),
                min(bitmap.width, ceil((box[2]-x0)*sx)), min(bitmap.height, ceil((box[3]-y0)*sy)))

    sources = {}
    for image in page.root_page.images:
        a,b,c,d = bounds(image)
        if min(x1,c)-max(x0,a) > 2 and min(y1,d)-max(y0,b) > 1:
            region = max(x0,a), max(y0,b), min(x1,c), min(y1,d)
            # A partially visible image must be read from its rendered crop.
            sources[region] = image if region == (a,b,c,d) else None
    images = sorted(sources)
    strips = [box for box in images if box[3]-box[1] <= 0.035 * page.height
              and box[2]-box[0] >= 1.5*(box[3]-box[1])]
    tiled = len(strips) >= 6 and len(strips) >= .65*len(images)
    if tiled:
        # Narrow fragments include single letters and one-digit counts.
        strips = [box for box in images if box[3]-box[1] <= .035*page.height]
        if len(strips) > 512:
            tiled = False
    tokens = []
    loose_blocks = []
    if tiled:
        gray = bitmap.convert("L")
        text_strips = []
        for box in strips:
            barcode = strip_barcode(gray.crop(pixel_box(box)), box)
            if barcode:
                loose_blocks.append(barcode)
            else:
                text_strips.append(box)
        tokens.extend(read_strips(text_strips, sources, gray, pixel_box, ocr, report, page.page_number,
                                  y0 + .95*page.height))
    backdrop = tiled and any((r-l)*(b-t) > .85*page.width*page.height for l,t,r,b in images)
    if backdrop and not grids:
        grids = list(raster_grids(bitmap, page.bbox))
    strip_set = set(strips)
    regions = [b for b in images if b not in strip_set] if tiled else [page.bbox]
    for region in regions:
        left, top, right, bottom = pixel_box(region)
        raster = source_raster(sources.get(region), region, bitmap.crop((left, top, right, bottom)))
        rx = (region[2]-region[0])/raster.width
        ry = (region[3]-region[1])/raster.height
        blocks = {}
        graphics = []
        footers = list(footer_bands(raster, region, sources.get(region), ocr)) if (
            backdrop and region[3]-region[1] > .85*page.height) else []
        loose_blocks.extend(footers)
        positioned, conflicts = layout_words(raster, ocr)
        details = {}
        positioned, revised = recheck_identifiers(raster, ocr, positioned, conflicts,
                                                 fields=report.recognition.fields, details=details)
        for text, (a,b,c,d), conf, group in positioned:
            box = (region[0]+a*rx, region[1]+b*ry, region[0]+c*rx, region[1]+d*ry)
            if tiled and any(inside(box, strip) for strip in strips):
                continue
            if any(inside(box, footer["bbox"]) for footer in footers):
                continue
            if geometric_mark(raster, text, (a,b,c,d)):
                graphics.append(box)
                continue
            token = {"text": text, "bbox": box, "confidence": conf}
            token.update(details.get((a,b,c,d), {}))
            if (a,b,c,d) in revised:
                token["reason"] = "revised_reading"
            elif (a,b,c,d) in conflicts:
                token["reason"] = "conflicting_readings"
            if any(inside(box, grid.bbox) for grid in grids):
                tokens.append(token)
            else:
                blocks.setdefault(group, []).append(token)
        # A banner can contain several separate columns. Determine the
        # gutter across the entire banner before reading lines in each column.
        banner = tiled and (not backdrop or region[3]-region[1] < .65*page.height)
        blocks_to_read = [[t for block in blocks.values() for t in block]] if banner and blocks else blocks.values()
        region_elements = []
        for block in blocks_to_read:
            by_x = sorted(block, key=lambda t:t["bbox"][0])
            groups = [[]]
            edge = by_x[0]["bbox"][0]
            for token in by_x:
                if token["bbox"][0] - edge > .065*page.width:
                    groups.append([])
                groups[-1].append(token)
                edge = max(edge, token["bbox"][2])
            block_box = union(t["bbox"] for t in block)
            marginal = block_box[3] < y0+.20*page.height or block_box[1] > y1-.20*page.height
            if banner or marginal:
                groups = [refine_column(group, raster, region, ocr) for group in groups]
            block = [t for group in groups for t in group]
            lines_by_column = [list(line_elements(group)) for group in groups]
            ordered_text = "\n".join(line["text"] for column in lines_by_column for line in column)
            region_elements.append({"type":"paragraph", "text":ordered_text,
                                 "bbox":union(t["bbox"] for t in block),
                                 "ocr_confidence":min(t["confidence"] for t in block),
                                 **review_fields(block)})
        for graphic in graphics:
            if region_elements:
                gx, gy = (graphic[0]+graphic[2])/2, (graphic[1]+graphic[3])/2
                nearest = min(region_elements, key=partial(distance_to_box, gx=gx, gy=gy))
                nearest.setdefault("graphic_bboxes", []).append(graphic)
        loose_blocks.extend(region_elements)
    # Closed panel outlines frequently extend above the first grid intersection
    # to enclose the column headers, or below it to enclose a totals row.
    panels = [bounds(c) for c in page.curves + page.rects
              if c["width"] > 30 and c["height"] > 15 and
              (c["object_type"] == "rect" or c["pts"][0] == c["pts"][-1])]
    result = []
    for i, grid in enumerate(grids, 1):
        a,b,c,d = grid.bbox
        outlines = [p for p in panels if abs(p[0]-a)<3 and abs(p[2]-c)<3 and
                    0 <= b-p[1] <= 35 and 0 <= p[3]-d <= 30]
        box = min(outlines, key=lambda p:p[3]-p[1], default=grid.bbox)
        selected = [t for t in tokens if inside(t["bbox"], box)]
        if selected:
            if isinstance(grid, RasterGrid):
                selected.extend(list(missing_scan_headers(selected, grid, bitmap, pixel_box, ocr)))
            result.append(grid_element(selected, grid, box, f"p{page.page_number}-t{i}"))
            tokens = [t for t in tokens if not inside(t["bbox"], box)]
    for box in sorted(panels, key=lambda p:(p[3]-p[1])*(p[2]-p[0])):
        selected = [t for t in tokens if inside(t["bbox"], box)]
        if selected:
            lines = list(line_elements(selected))
            result.append({"type": "paragraph", "text": "\n".join(l["text"] for l in lines),
                           "bbox": box, "ocr_confidence": min(l["ocr_confidence"] for l in lines),
                           **review_fields(selected)})
            tokens = [t for t in tokens if not inside(t["bbox"], box)]
    # Consecutive left-aligned lines in the same column form one paragraph.
    # Group them before interleaving with independent panels beside them.
    paragraphs = []
    for line in line_elements(tokens, split_gaps=backdrop):
        box = line["bbox"]
        prior = next((p for p in reversed(paragraphs)
                      if abs(p["bbox"][0]-box[0]) <= 2 and
                      0 <= box[1]-p["bbox"][3] <= .9*(box[3]-box[1]) and
                      not any(p["bbox"][3] <= item["bbox"][1] <= box[1]
                              and item["bbox"][0] <= box[0] <= item["bbox"][2] for item in result)), None)
        if prior is None:
            paragraphs.append(line)
        else:
            prior["text"] += "\n" + line["text"]
            prior["bbox"] = union([prior["bbox"], box])
            prior["ocr_confidence"] = min(prior["ocr_confidence"], line["ocr_confidence"])
            if line.get("ocr_review"):
                prior.setdefault("ocr_review", []).extend(line["ocr_review"])
    result.extend(paragraphs)
    result.extend(loose_blocks)
    return sorted(result, key=lambda item:(item["bbox"][1], item["bbox"][0]))
