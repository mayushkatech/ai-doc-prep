"""Read separated columns and captions on a paper-backed scan."""
from itertools import groupby, pairwise
from math import cos, radians, sin
from statistics import median

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from .ocr_language import MODEL_DIR, REVIEW_THRESHOLD, SCRIPTS, LanguageReader, _field_candidates, words
from .pdf_ocr import line_groups, review_fields, union
from .printed_text import verified_line


def spans(profile, gap=0):
    runs = []
    for ink, positions in groupby(range(len(profile)), profile.__getitem__):
        if ink:
            positions = list(positions)
            if runs and positions[0] - runs[-1][1] <= gap:
                runs[-1] = (runs[-1][0], positions[-1]+1)
            else:
                runs.append((positions[0], positions[-1]+1))
    return runs


def paper_surface(image):
    gray = image.convert("L")
    # A shaded page can have a different paper white across its width.
    top = gray.crop((0, 0, gray.width, 1))
    bottom = gray.crop((0, gray.height-1, gray.width, gray.height))
    lo, hi = top.getextrema()
    shaded = (lo >= 105 and hi-lo > 40 and
              ImageChops.difference(top, bottom).getextrema()[1] < 10)
    if shaded:
        gray = ImageOps.invert(ImageChops.subtract(top.resize(gray.size), gray))
    elif lo == hi and 245 <= hi < 255 and bottom.getextrema() == (hi, hi):
        # Quantization can map paper white to the lightest entry in a palette.
        gray = gray.point(lambda value: min(255, value + 255 - hi))
    return gray, shaded


def ink_under_colored_outline(image, gray):
    """Read dark print crossing a light, closed stamp outline on white paper."""
    if image.mode != "RGB" or sum(gray.histogram()[247:]) < .85 * gray.width * gray.height:
        return gray
    sample = image.resize((64,64),Image.Resampling.BOX)
    if not any(max(p)-min(p)>12 for p in sample.getdata()):
        return gray
    red,green,blue = image.split()
    chroma = ImageChops.subtract(ImageChops.lighter(red,ImageChops.lighter(green,blue)),
                                 ImageChops.darker(red,ImageChops.darker(green,blue)))
    region = chroma.point(lambda v:255 if v>40 else 0)
    box = region.getbbox()
    if not box:
        return gray
    cropped = region.crop(box)
    w,h = cropped.size
    if h <= 3 and w >= .25 * gray.width and cropped.histogram()[255] >= .5 * w * h:
        result = gray.copy()
        result.paste(255, mask=region)
        return result
    if min(w,h)<40 or not .65<w/h<1.65 or sum(cropped.histogram()[1:])>.13*w*h:
        return gray
    ring = Image.new("L",(w,h),0)
    draw = ImageDraw.Draw(ring)
    draw.ellipse((-1,-1,w,h), fill=255)
    pad = max(3,round(min(w,h)*.075))
    draw.ellipse((pad,pad,w-pad-1,h-pad-1),fill=0)
    if ImageChops.subtract(cropped,ring).histogram()[255] > .06*cropped.histogram()[255]:
        return gray
    silhouette = gray.point(lambda v:0 if v<120 else 255)
    if silhouette.crop(box).getextrema()[0] == 0:
        result = gray.copy()
        # Lossy chroma subsampling can leave a gray edge just outside the
        # detected color. Include that fringe while preserving ink off the rim.
        radius = max(1,min(4,round(min(w,h)*.02)))
        result.paste(silhouette,mask=region.filter(ImageFilter.MaxFilter(2*radius+1)))
        return result
    return gray


def scan_rows(gray, mask):
    rows = []
    graphics = False
    bands = spans(mask.getprojection()[1], gap=1)
    joined = []
    for top, bottom in bands:
        if joined:
            a, b = joined[-1]
            height = bottom-top
            if 3 <= b-a <= .35 * height and top-b <= .22 * height:
                mark = mask.crop((0,a,gray.width,b)).getbbox()
                print_ink = mask.crop((0,top,gray.width,bottom)).getprojection()[0]
                left, _, right, _ = mark
                if right-left <= .65 * height and all(print_ink[max(0,left-2):min(gray.width,right+2)]):
                    joined[-1] = (a, bottom)
                    continue
        joined.append((top,bottom))
    for top, bottom in joined:
        band = mask.crop((0, top, gray.width, bottom))
        height = bottom-top
        boxes = []
        for left, right in spans(band.getprojection()[0], gap=max(16, round(height*1.6))):
            box = (left, top, right, bottom)
            patch = gray.crop(box)
            if min(patch.size) > 45:
                histogram = patch.histogram()
                # A continuous-tone illustration sits apart from the text.
                if histogram[255] < .02 * patch.width * patch.height and sum(bool(n) for n in histogram[:220]) > 64:
                    graphics = True
                    continue
            boxes.append(box)
        if boxes:
            rows.append(boxes)
    return rows, graphics


def without_registration_bars(gray, mask):
    """Remove isolated rows of mechanically repeated printing marks from OCR."""
    output = None
    for top, bottom in spans(mask.getprojection()[1]):
        height = bottom - top
        if height < 12:
            continue
        band = mask.crop((0, top, mask.width, bottom))
        bars = spans(band.getprojection()[0])
        if len(bars) < 12 or any(right-left > .35 * height for left, right in bars):
            continue
        intervals = [b[0]-a[0] for a, b in pairwise(bars)]
        widths = [right-left for left, right in bars]
        if max(widths)-min(widths) > 1:
            continue
        period = min(intervals)
        samples = [band.crop((left,0,right,height)) for left,right in bars]
        solid = max(intervals)-period <= 1 and all(
            item.histogram()[255] >= .85 * item.width * height for item in samples)
        repeating = (sum(abs(step-period) <= 1 for step in intervals) >= .7 * len(intervals)
                     and all(min(abs(step-period), abs(step-2*period)) <= 1 for step in intervals))
        if not solid and not (repeating and max(widths) <= .2 * height
                              and len({sample.tobytes() for sample in samples}) <= 2
                              and all(all(sample.getprojection()[1]) for sample in samples)):
            continue
        if output is None:
            output = gray.copy()
        output.paste(255, (bars[0][0], top, bars[-1][1], bottom))
    return output


def without_margin_punches(gray, mask):
    """Clear a regular column of hollow holes separated from the printed area."""
    width = round(gray.width * .032)
    if width < 10:
        return None
    output = None
    for left, right in [(0,width), (gray.width-width,gray.width)]:
        margin = mask.crop((left,0,right,mask.height))
        bands = spans(margin.getprojection()[1])
        if len(bands) < 4:
            continue
        boxes = []
        for top, bottom in bands:
            band = margin.crop((0,top,width,bottom))
            x0,_,x1,_ = band.getbbox()
            mark = band.crop((x0,0,x1,band.height))
            w,h = mark.size
            if (min(w,h) < 7 or not .75 <= w/h <= 1.25 or mark.getpixel((w//2,h//2))
                    or not .2*w*h <= mark.histogram()[255] <= .65*w*h):
                break
            boxes.append((left+x0,top,left+x1,bottom))
        if len(boxes) != len(bands):
            continue
        x0 = [box[0] for box in boxes]
        pitch = [b[1]-a[1] for a,b in pairwise(boxes)]
        if max(x0)-min(x0) > 2 or max(pitch)-min(pitch) > 2:
            continue
        begin, end = (right, right+5) if left == 0 else (left-5, left)
        if mask.crop((begin,0,end,mask.height)).getbbox():
            continue
        if output is None:
            output = gray.copy()
        for box in boxes:
            output.paste(255, box)
    return output


def without_form_strokes(gray, mask):
    """Separate long rules and sparse outlines from nearby printed glyphs."""
    import cv2
    import numpy as np

    output = None
    for top, bottom in spans(mask.getprojection()[1], gap=1):
        height = bottom - top
        if height < 34 or height * gray.width > 6_000_000:
            continue
        band = mask.crop((0,top,gray.width,bottom))
        _, regions, stats, _ = cv2.connectedComponentsWithStats(np.asarray(band))
        text_sizes = [int(h) for _,_,w,h,area in stats[1:] if 5 <= w <= 1.4*h and h >= 10 and area >= .18*w*h]
        if len(text_sizes) < 5:
            continue
        letter_height = median(text_sizes)
        removal = np.zeros(regions.shape, dtype="uint8")
        pixels = np.asarray(gray.crop((0,top,gray.width,bottom)))
        for index, (_,_,w,h,area) in enumerate(stats[1:], 1):
            thin = w <= max(3,.12*letter_height) and h >= 1.7*letter_height and area >= .8*w*h
            outline = w >= 3.5*letter_height and h >= 1.4*letter_height and area < .085*w*h
            if thin or outline:
                ink = regions == index
                # Preserve darker print where it crosses a light decorative outline.
                if outline and np.count_nonzero(ink & (pixels >= 95)) > .7 * area:
                    ink &= pixels >= 95
                removal[ink] = 255
        if removal.any():
            if output is None:
                output = gray.copy()
            output.paste(255, (0,top,gray.width,bottom), Image.fromarray(removal))
    return output


def without_color_symbols(image, gray):
    """Separate filled status dots and printed arrow graphics from dark lettering."""
    if image.mode != "RGB" or image.width * image.height > 3_000_000:
        return None
    import cv2
    import numpy as np

    rgb = np.asarray(image)
    tone = np.asarray(gray)
    mask = ((rgb.max(axis=2) - rgb.min(axis=2) > 55) & (tone < 165)).astype("uint8")
    if not mask.any():
        return None
    _, tags, stats, _ = cv2.connectedComponentsWithStats(mask)
    dots, arrows = [], []
    for index, (x,y,w,h,area) in enumerate(stats[1:], 1):
        if min(w,h) < 9 or not .34*w*h <= area <= .86*w*h or w > .2*gray.width:
            continue
        sample = Image.fromarray((tags[y:y+h,x:x+w] == index).astype("uint8")*255).resize((32,32))
        template = Image.new("L", sample.size)
        draw = ImageDraw.Draw(template)
        if .8 <= w/h <= 1.2:
            draw.ellipse((0,0,31,31), fill=255)
            candidates = dots
        elif 1.4 <= w/h <= 2.7 and w >= 35:
            draw.polygon(((0,9),(18,9),(18,0),(31,15),(18,31),(18,22),(0,22)), fill=255)
            if sum(ImageChops.difference(sample,template).histogram()[100:]) > .14 * 1024:
                template = ImageOps.mirror(template)
            candidates = arrows
        else:
            continue
        if sum(ImageChops.difference(sample,template).histogram()[100:]) <= .14 * 1024:
            candidates.append((index,x,y,w,h))
    if not arrows and len(dots) != 2:
        return None
    output = gray.copy()
    for tag,_,y,_,height in arrows:
        # The pale printed field stays behind the text but can be normalized
        # to paper white once we have found a separate colored symbol in it.
        region = (0, max(0,y-4), image.width, min(image.height,y+height+4))
        output.paste(output.crop(region).point(lambda value: 255 if value >= 215 else value), region)
        fringe = Image.fromarray((tags == tag).astype("uint8")*255).filter(ImageFilter.MaxFilter(7))
        output.paste(255, mask=fringe)
    if len(dots) == 2:
        (a,x,y,w,h), (b,u,v,ww,hh) = sorted(dots, key=lambda dot: dot[1])
        if abs(y-v) <= 3 and abs(h-hh) <= 3 and u - x - w >= 4*max(w,ww):
            output.paste(255, mask=Image.fromarray(((tags == a) | (tags == b)).astype("uint8")*255))
    return output if ImageChops.difference(gray, output).getbbox() else None


def field_interiors(gray, mask):
    """Remove thin, closed field outlines while retaining the ink inside them."""
    output = None
    for top, bottom in spans(mask.getprojection()[1]):
        if bottom-top < 18:
            continue
        band = mask.crop((0, top, mask.width, bottom))
        for left, right in spans(band.getprojection()[0]):
            if right-left < 18:
                continue
            area = band.crop((left,0,right,band.height))
            _, y0, _, y1 = area.getbbox()
            area = area.crop((0,y0,area.width,y1))
            w,h = area.size
            if h < 18 or w > 10*h:
                continue
            sides = [(0,0,w,2),(0,h-2,w,h),(0,0,2,h),(w-2,0,w,h)]
            if any(sum(area.crop(side).getprojection()[axis]) < .94 * length
                   for side,axis,length in zip(sides,(0,0,1,1),(w,w,h,h))):
                continue
            # An inset white margin distinguishes rules from graphical panels or a solid fill.
            border = None
            for pad in range(1,min(7,h//4,w//4)):
                ring = [(pad,pad,w-pad,pad+1),(pad,h-pad-1,w-pad,h-pad),
                        (pad,pad,pad+1,h-pad),(w-pad-1,pad,w-pad,h-pad)]
                if all(area.crop(side).getextrema()[1] == 0 for side in ring):
                    border = pad
                    break
            if border:
                if output is None:
                    output = gray.copy()
                ImageDraw.Draw(output).rectangle((left,top+y0,right-1,top+y1-1), outline=255,width=border)
    return output


def parallel_rows(first, following):
    if len(first) < 2 or len(first) != len(following):
        return False
    height = max(b[3]-b[1] for b in first + following)
    return (following[0][1]-first[0][3] <= 4*height and
            all(abs(a[0]-b[0]) < height for a,b in zip(first, following)))


def scan_bands(image):
    """Keep a change in layout out of the preceding column of repeated text lines."""
    if image.height <= 2*image.width or image.height < 1800:
        return [(0, image.height)]
    mask = image.convert("L").point(lambda value: 255 if value < 215 else 0)
    rows = spans(mask.getprojection()[1], gap=1)
    if len(rows) < 20:
        return [(0,image.height)]
    top, bottom = rows[0]
    anchor = mask.crop((0,top,mask.width,bottom)).getbbox()
    step = rows[1][0]-top
    boundaries = [0]
    for i, (a,b) in enumerate(rows[1:],1):
        box = mask.crop((0,a,mask.width,b)).getbbox()
        similar = (abs((b-a)-(bottom-top)) <= max(2,.2*(bottom-top)) and
                   abs(box[0]-anchor[0]) <= bottom-top and abs(a-rows[i-1][0]-step) <= .2*step)
        if not similar and i < 16:
            return [(0,image.height)]
        if not similar or i%24 == 0:
            boundaries.append((rows[i-1][1]+a)//2)
        if not similar:
            break
    boundaries.append(image.height)
    return list(pairwise(boundaries))


def text_angle(mask):
    sample = mask.copy()
    sample.thumbnail((1100,1100),Image.Resampling.BOX)
    def strength(angle):
        turned = sample.rotate(angle,Image.Resampling.BILINEAR,expand=True)
        profile = turned.resize((1,turned.height),Image.Resampling.BOX).tobytes()
        return sum((a-b)**2 for a,b in pairwise(profile))*turned.width**2
    base = strength(0)
    best, angle = max((strength(a),a) for a in (-5,-4,-3,-2,-1,0,1,2,3,4,5))
    if not angle or best < 1.65*base:
        return 0
    return max((strength(a),a) for a in (angle-.25,angle,angle+.25))[1]


def unrotate(box, angle, source, rotated):
    theta = radians(angle)
    x0,y0,x1,y1 = box
    points = [(x-rotated.width/2,y-rotated.height/2) for x in (x0,x1) for y in (y0,y1)]
    xs = [source.width/2 + x*cos(theta)-y*sin(theta) for x,y in points]
    ys = [source.height/2 + x*sin(theta)+y*cos(theta) for x,y in points]
    return (max(0,min(xs)),max(0,min(ys)),min(source.width,max(xs)),min(source.height,max(ys)))


def ordered_boxes(rows):
    i = 0
    while i < len(rows):
        end = i+1
        while end < len(rows) and parallel_rows(rows[end-1], rows[end]):
            end += 1
        for column in zip(*rows[i:end]):
            yield from column
        i = end


def script_line(crop, reader):
    scripts = {**SCRIPTS, "ara": ("\u0600","\u06ff")}
    installed = [lang for lang in scripts if (MODEL_DIR / (lang+".traineddata")).is_file()]
    if not installed:
        return []
    recognize = getattr(reader,"recognize",reader)
    directory = ("--tessdata-dir", str(MODEL_DIR))
    probe = LanguageReader(recognize, ["eng", *installed], directory, False)
    observed = list(words(crop,probe,7))
    for lang in installed:
        low, high = scripts[lang]
        anchors = {text for text, _, conf, _ in observed if conf >= 80 and sum(low <= ch <= high and ch.isalnum() for ch in text) >= 2}
        if anchors:
            confirm = LanguageReader(recognize,[lang,"eng"],directory,False)
            readings = list(words(crop,confirm,7))
            if anchors <= {text for text, _, conf, _ in readings if conf >= 80}:
                return readings
    return []


def close_dot_matrix(crop):
    if not (14 <= crop.height <= 100 and 80 <= crop.width <= 3600):
        return None
    import numpy as np

    ink = np.asarray(crop) < 145
    profiles = (ink.sum(axis=0), ink.sum(axis=1))
    for period in (2,3,4):
        phases = [[profile[phase::period].mean() for phase in range(period)] for profile in profiles]
        if all(max(values) >= 2.1 * min(values) and min(values) > 0 for values in phases):
            size = period//2*2+1
            return crop.filter(ImageFilter.MinFilter(size)).filter(ImageFilter.MaxFilter(size))
    return None


def line_element(tokens, verified, fields):
    box = union(t["bbox"] for t in tokens)
    text = verified or " ".join(t["text"] for t in tokens)
    if fields and text.split() == [t["text"] for t in tokens]:
        readings = [(t["text"], t["bbox"], t["confidence"], ()) for t in tokens]
        failed = _field_candidates(readings, fields)
        tokens = [dict(t, **failed.get(t["bbox"], {})) for t in tokens]
    review = review_fields([{"text": text, "bbox": box, "word_readings": tokens}])
    return {"type": "paragraph", "text": text, "bbox": box,
            "ocr_confidence": round(median(t["confidence"] for t in tokens)), **review}


def read_line(gray, box, reader, fields):
    left, top, right, bottom = box
    height = bottom-top
    scale = min(40/height, 3600/(right-left))
    source = gray.crop(box)
    dot_matrix = close_dot_matrix(source)
    if dot_matrix is not None:
        source, scale = dot_matrix, 1
    crop = source.resize((max(1,round((right-left)*scale)), max(1,round(height*scale))), Image.Resampling.LANCZOS)
    padding = 16
    raster = ImageOps.expand(crop, border=padding, fill=255)
    tokens = []
    for text, (a,b,c,d), conf, _ in words(raster, reader, 7):
        rect = (max(left, left+(a-padding)/scale), max(top, top+(b-padding)/scale),
                min(right, left+(c-padding)/scale), min(bottom, top+(d-padding)/scale))
        if rect[2] > rect[0] and rect[3] > rect[1]:
            tokens.append({"text":text, "bbox":rect, "confidence":conf})
    if tokens:
        verified = verified_line(gray, box, tokens)
        guessed = " ".join(t["text"] for t in tokens)
        if dot_matrix is not None and min(t["confidence"] for t in tokens) >= 78:
            verified = guessed
        if verified and verified != guessed and all(w.isalpha() for w in guessed.split()):
            # A lossy scan can close the counter of a lowercase letter. Two
            # readings at different scales can corroborate its original spelling.
            native = list(words(ImageOps.expand(gray.crop(box),border=padding,fill=255),reader,7))
            if " ".join(t[0] for t in native)==guessed and all(t[2]>=85 for t in native):
                verified = guessed
        if not verified and scale != 1 and height >= 14:
            native = list(words(ImageOps.expand(gray.crop(box),border=padding,fill=255), reader, 7))
            if native:
                alternative = [{"text":s,"bbox":(left+a-padding,top+b-padding,left+c-padding,top+d-padding),
                                "confidence":conf} for s,(a,b,c,d),conf,_ in native]
                checked = verified_line(gray,box,alternative)
                if checked or min(t["confidence"] for t in alternative) > min(t["confidence"] for t in tokens)+3:
                    tokens, verified = alternative, checked
        if not verified and (min(t["confidence"] for t in tokens)<80 or
                             len(tokens)==1 and len(tokens[0]["text"])<=3):
            readings = script_line(ImageOps.expand(gray.crop(box),border=padding,fill=255), reader)
            if readings:
                tokens = [{"text":s, "bbox":(left+a-padding,top+b-padding,left+c-padding,top+d-padding),
                           "confidence":conf} for s,(a,b,c,d),conf,_ in readings]
                verified = " ".join(t["text"] for t in tokens)
        return line_element(tokens, verified, fields), bool(verified)


def separated_layout(image, reader, fields=()):
    gray, shaded = paper_surface(image)
    if not shaded:
        gray = ink_under_colored_outline(image,gray)
    if gray.histogram()[255] < .60 * gray.width * gray.height:
        return []
    cleaner_surface = without_color_symbols(image, gray)
    marks_removed = cleaner_surface is not None
    if cleaner_surface is not None:
        gray = cleaner_surface
    mask = gray.point(lambda value: 255 if value < 208 else 0)
    for tidy in (without_margin_punches, without_registration_bars):
        cleaned = tidy(gray, mask)
        if cleaned is not None:
            marks_removed = True
            gray = cleaned
            mask = gray.point(lambda value: 255 if value < 208 else 0)
    angle = text_angle(mask)
    if angle:
        gray = gray.rotate(angle,Image.Resampling.BICUBIC,expand=True,fillcolor=255)
        mask = gray.point(lambda value: 255 if value < 208 else 0)
    interiors = field_interiors(gray, mask)
    if interiors is not None:
        gray = interiors
        mask = gray.point(lambda value: 255 if value < 208 else 0)
    strokes = without_form_strokes(gray, mask)
    if strokes is not None:
        gray = strokes
        mask = gray.point(lambda value: 255 if value < 208 else 0)
        marks_removed = True
    rows, graphics = scan_rows(gray, mask)
    # A border, photograph or interleaved columns can connect many printed
    # lines into one projection band. Let the full-page engine segment it.
    if any(bottom-top > max(100, gray.height*.16) and bottom-top > (right-left)*.45
           for row in rows for left,top,right,bottom in row):
        return []
    columns = any(parallel_rows(a,b) for a,b in pairwise(rows))
    layout_evidence = columns or graphics or shaded or interiors is not None or marks_removed or bool(angle)
    if (not layout_evidence and len(rows)>=2 and all(len(row)==1 for row in rows)
            and max(row[0][0] for row in rows)-min(row[0][0] for row in rows)<gray.width*.04):
        tokens = [{"text": text, "bbox": box, "confidence": conf, "group": group}
                  for text, box, conf, group in words(gray, reader, 6)]
        lines = line_groups(tokens)
        if len(lines)==len(rows) and all(row[0][1]-2 <= (line[0]["bbox"][1]+line[0]["bbox"][3])/2 <= row[0][3]+2
                                         for row,line in zip(rows,lines)):
            grouped = []
            for row,line in zip(rows,lines):
                box = row[0]
                verified = verified_line(gray,box,line)
                if not verified and (min(t["confidence"] for t in line)<88 or
                                     len(line)==1 and len(line[0]["text"])<=3):
                    reading = read_line(gray,box,reader,fields)
                    if reading and (reading[1] or
                                    reading[0]["ocr_confidence"] > median(t["confidence"] for t in line)+4):
                        grouped.append(reading[0])
                        continue
                    if min(t["confidence"] for t in line)<65:
                        break
                grouped.append(line_element(line, verified, fields))
            else:
                # A weak reading normally falls through to paragraph OCR. Keep
                # that grouping when glyph checks rescue a compact paragraph.
                reviews = [w for block in grouped for w in block.get("ocr_review", [])]
                if (any(t["confidence"] < REVIEW_THRESHOLD for t in tokens)
                        and any(w.get("reason") == "revised_reading" for w in reviews)
                        and len({t["group"] for t in tokens}) == 1
                        and all(b[1]-a[3] <= 2 * min(a[3]-a[1], b[3]-b[1])
                                for a, b in pairwise(row[0] for row in rows))):
                    return [{"type": "paragraph", "text": " ".join(b["text"] for b in grouped),
                             "bbox": union(b["bbox"] for b in grouped),
                             "ocr_confidence": round(median(t["confidence"] for t in tokens)),
                             "ocr_review": reviews}]
                return grouped
    if sum(map(len, rows)) > (96 if layout_evidence else 12):
        return []
    result = []
    boxes = (box for row in rows for box in row) if interiors is not None else ordered_boxes(rows)
    for box in boxes:
        reading = read_line(gray, box, reader, fields)
        if not reading:
            return []
        line, verified = reading
        if not verified and not layout_evidence:
            return []
        if angle:
            line["bbox"] = unrotate(line["bbox"],angle,image,gray)
            for word in line.get("ocr_review",[]):
                word["bbox"] = unrotate(word["bbox"],angle,image,gray)
        result.append(line)
    return result
