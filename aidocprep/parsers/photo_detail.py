"""Recover faint photographic print using an independent, upright reading."""
import re


def bounds(quad):
    xs, ys = zip(*quad)
    return min(xs), min(ys), max(xs), max(ys)


def overlap(a, b):
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = width * height
    total = (a[2]-a[0]) * (a[3]-a[1]) + (b[2]-b[0]) * (b[3]-b[1])
    return area / (total - area) if area else 0


def same_printed_row(box, other):
    h, h2 = box[3]-box[1], other[3]-other[1]
    return (min(h,h2) >= .55*max(h,h2) and
            abs((box[1]+box[3]) - (other[1]+other[3])) <= max(h,h2))


def separate_number_marker(image, text, quad):
    """Separate a mid-height printed dot from a number when the pixels show a gap."""
    if not re.fullmatch(r"[.·•][0-9][0-9,.]*", text):
        return text
    import cv2
    import numpy as np

    left, top, right, bottom = bounds(quad)
    roi = image.crop((int(left),int(top),int(right)+1,int(bottom)+1)).convert("L")
    w,h = roi.size
    if min(w,h) < 8:
        return text
    _, mask = cv2.threshold(np.asarray(roi),0,255,cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    stats = cv2.connectedComponentsWithStats(mask)[2][1:]
    # Exclude the tops and bottoms of neighboring lines at the crop boundaries.
    parts = sorted((int(x),int(y),int(dx),int(dy)) for x,y,dx,dy,area in stats
                   if area >= 3 and .13*h < y+dy/2 < .87*h)
    if len(parts) < 3:
        return text
    x,y,dx,dy = parts[0]
    leftmost_digit = parts[1][0]
    if (dx <= .24*h and dy <= .24*h and .6*dy <= dx <= 1.6*dy and
            .32*h <= y+dy/2 <= .58*h and leftmost_digit-(x+dx) >= dx):
        return text[0]+" "+text[1:]
    return text


def refine_photo(image, original, reader):
    from copy import copy

    import cv2
    import numpy as np
    from PIL import Image

    if len(original.txts or ()) < 3 or not any(score < .98 for score in original.scores):
        return original
    view = image.copy() if image.mode == "RGB" else image.convert("RGB")
    view.thumbnail((2400, 2400))
    rgb = np.asarray(view)
    red, green, blue = cv2.split(rgb)
    # A colored stamp can cross black print. Its lightest channel preserves
    # neutral strokes even where the grayscale rendering merges them.
    red_ink = cv2.subtract(red, np.maximum(green, blue)) > 30
    gray = red if .003 < red_ink.mean() < .15 else cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(gray)
    try:
        detail = reader(Image.fromarray(gray).convert("RGB"), use_det=True, use_rec=True, use_cls=False)
    except (OSError, RuntimeError, ValueError, cv2.error):
        return original
    if not detail.txts:
        return original
    factor = np.array([image.width/view.width, image.height/view.height])
    quads = detail.boxes * factor
    boxes = [bounds(q) for q in original.boxes]
    matches = []
    agreements = set()
    for text, quad, score in zip(detail.txts, quads, detail.scores):
        box = bounds(quad)
        i, fraction = max(enumerate(overlap(box, other) for other in boxes), key=lambda pair: pair[1])
        matches.append((i, fraction, text, quad, score))
        if fraction >= .5 and text.casefold() == original.txts[i].casefold():
            agreements.add(i)
    # Maintain the orientation assigned by the primary reader on inverted pages
    # and on mixed-orientation documents without upright textual agreement.
    if len(agreements) < max(2, .20 * min(len(boxes), len(quads))):
        return original
    merged = list(zip(original.txts, original.boxes, original.scores))
    for i, fraction, text, quad, score in matches:
        old_text, old_quad, old_score = merged[i]
        if fraction >= .55 and score > old_score + .025 and len(text) >= .7 * len(old_text):
            merged[i] = text, old_quad, score
        elif fraction < .10 and score >= .92 and len(text.strip()) >= 2:
            box = bounds(quad)
            cx, cy = (box[0]+box[2])/2, (box[1]+box[3])/2
            if any(a <= cx <= c and b <= cy <= d for a,b,c,d in boxes):
                continue
            if any(same_printed_row(box, other) for other in boxes):
                merged.append((text, quad, score))
    result = copy(original)
    result.txts = tuple(separate_number_marker(image,text,q) for text,q,score in merged)
    _, quads, result.scores = zip(*merged)
    result.boxes = np.asarray(quads)
    return result
