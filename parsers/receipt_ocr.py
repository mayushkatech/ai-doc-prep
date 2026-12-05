"""Verify ambiguous photographic receipt text against its printed lines."""

from collections import Counter
import re
from statistics import median

from .photo_detail import bounds, overlap, same_printed_row
from .receipt_initials import recover_receipt_initials
from .receipt_prices import discounted_unit_prices


_AMOUNT = r"[+-]?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2})?"
_PRICE = re.compile(_AMOUNT)
_LABEL_PRICE = re.compile(rf"([A-Za-z]+(?: [A-Za-z]+)*)\s*:\s*({_AMOUNT})")
_ITEM = re.compile(r"([0-9]{1,3}) ?([A-Z]{4,})(?= |$)")
_COMPOUND = re.compile(r"([A-Z]{2,})_([A-Z]{4,})")


def _single_substitution(first, second):
    return len(first) == len(second) and sum(a != b for a, b in zip(first, second)) == 1


def _flatten(gray, height):
    import cv2
    import numpy as np

    paper = cv2.GaussianBlur(gray, (0, 0), max(7, height * .4))
    flat = cv2.divide(gray, paper, scale=235)
    ink = np.maximum(0, 235 - flat.astype(np.float32))
    noise = cv2.GaussianBlur(ink**2, (0, 0), max(4, height * .7))
    local = np.uint8(np.clip(250 - 85 * ink / np.maximum(3, np.sqrt(noise)), 0, 255))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(1, round(height / 19)), max(1, round(height / 24))))
    return flat, local, cv2.erode(local, kernel)


def _crop(image, quad, *, pad=False):
    import cv2
    import numpy as np
    from rapidocr.utils.process_img import get_rotate_crop_image

    quad = quad.astype(np.float32)
    if pad:
        quad += np.float32([[-4, -3], [4, -3], [4, 3], [-4, 3]])
    crop = get_rotate_crop_image(image, quad)
    if pad:
        crop = cv2.copyMakeBorder(crop, 5, 5, 8, 8, cv2.BORDER_CONSTANT, value=248)
    return crop


def _low_contrast(gray, lines):
    import numpy as np

    contrasts = []
    for text, box, _ in lines:
        if len(text) < 5 or not any(char.isalpha() for char in text):
            continue
        crop = _crop(gray, box)
        h, w = crop.shape[:2]
        if h >= 8 and w >= 20:
            low, high = np.percentile(crop[h//5:h-h//5, w//12:w-w//12], (10, 90))
            contrasts.append(high - low)
    return len(contrasts) >= 3 and median(contrasts) < 50


def _tesseract(crop, scale, reader, mode="7"):
    from PIL import Image
    from .common import ParseError

    if not crop.size:
        return ""
    image = Image.fromarray(crop)
    image = image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)
    try:
        return reader(image, ("--psm", mode))
    except ParseError:
        return ""


def _item_text(text, match, views, quad, reader):
    qty, word = match.groups()
    votes = Counter()
    for index, (view, scale) in enumerate(zip(views, (3, 2, 3, 3), strict=True)):
        reading = _tesseract(_crop(view, quad, pad=True), scale, reader)
        candidate = re.match(r"([0-9]{1,3}) ([A-Z]{4,})\b", reading)
        if candidate and candidate[1] == qty:
            alternative = candidate[2]
            if alternative == word or _single_substitution(word, alternative):
                votes[alternative] += 1
        if index == 1 and votes[word] == 2 and match[0] == f"{qty} {word}":
            return text
    if not votes:
        return text
    highest = max(votes.values())
    if highest < 2:
        return text
    choices = {token for token, count in votes.items() if count == highest}
    if len(choices) > 1:
        # Neighboring rows can contribute small marks at either edge of the
        # crop. Read the unenhanced center as a raw line to resolve a tie.
        crop = _crop(views[0], quad, pad=True)
        h, w = crop.shape[:2]
        clean = crop[round(.15*h):round(.86*h), round(.03*w):round(.97*w)]
        check = re.match(r"([0-9]{1,3}) ([A-Z]{4,})\b", _tesseract(clean, 3, reader, mode="13"))
        if not check or check[1] != qty or check[2] not in choices:
            return text
        choices = {check[2]}
    return f"{qty} {choices.pop()}" + text[match.end():]


def _faint_text(text, quad, gray, local, ink, recognizer, english):
    import cv2
    from rapidocr.ch_ppocr_rec.typings import TextRecInput

    words = text.split()
    if len(words) < 2 or " ".join(words) != text or not all(word.isascii() and word.isalpha() for word in words):
        return text
    local_crop, ink_crop, original_crop = [cv2.cvtColor(_crop(view, quad, pad=True), cv2.COLOR_GRAY2BGR)
                                          for view in (local, ink, gray)]
    primary = recognizer.text_rec(TextRecInput(img=[local_crop, ink_crop]))
    secondary = english.text_rec(TextRecInput(img=original_crop))
    votes = [Counter() for _ in words]
    for reading, score in zip((*primary.txts, *secondary.txts), (*primary.scores, *secondary.scores)):
        candidate = reading.split()
        if score < .82 or len(candidate) != len(words):
            continue
        for column, (first, second) in enumerate(zip(words, candidate)):
            if second == first or (len(first) >= 5 and first.isupper() and second.isupper() and
                                   second.isalpha() and _single_substitution(first, second)):
                votes[column][second] += 1
    for column, counts in enumerate(votes):
        for word, count in counts.items():
            if count >= 2:
                words[column] = word
    return " ".join(words)


def _compound_text(text, quad, local, ink, nearby, reader):
    compound = _COMPOUND.fullmatch(text)
    if not compound:
        return text
    prefix, suffix = compound.groups()
    options = {word for word in nearby if _single_substitution(word, suffix)}
    if len(options) != 1:
        return text
    candidate = options.pop()
    for view, scale in ((local, 3), (ink, 4)):
        crop = _crop(view, quad, pad=True)
        h, w = crop.shape[:2]
        # Isolate the right-hand part of the line without requiring a clean
        # recognition of the underscore or any creased pixels to its left.
        left = round(w * len(prefix) / (2 * len(text)))
        crop = crop[round(.17*h):round(.85*h), left:round(.96*w)]
        if not crop.size or _tesseract(crop, scale, reader).split()[-1:] != [candidate]:
            return text
    return f"{prefix}_{candidate}"


def _missing_lines(gray_views, engine, scale, lines, amount_boxes):
    from PIL import Image

    observations = []
    for view in gray_views:
        output = engine(Image.fromarray(view).convert("RGB"), use_det=True, use_cls=False, use_rec=True)
        records = []
        if output.txts:
            for text, quad, confidence in zip(output.txts, output.boxes, output.scores):
                if re.fullmatch(r"[A-Z]{5,}(?: [A-Z]{3,})?", text) and confidence >= .83:
                    records.append((text, quad * scale, confidence))
        observations.append(records)
    boxes = [bounds(quad) for _, quad, _ in lines]
    found = []
    for text, quad, score in observations[1]:
        box = bounds(quad)
        x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        if score < .94 or any(left <= x <= right and top <= y <= bottom or
                              overlap(box, (left, top, right, bottom)) >= .35
                              for left, top, right, bottom in boxes):
            continue
        if not any(box[2] < price[0] and same_printed_row(box, price) for price in amount_boxes):
            continue
        if any(text == other and overlap(box, bounds(q)) >= .65 for other, q, _ in observations[0]):
            found.append((text, quad, score))
            boxes.append(box)
    return found


def refine_receipt(image, output, engine, english_engine, reader):
    import numpy as np

    lines = list(zip(output.txts, output.boxes, output.scores))
    amount_boxes = [bounds(quad) for text, quad, _ in lines if _PRICE.fullmatch(text)]
    if len(amount_boxes) + sum(bool(_LABEL_PRICE.fullmatch(text)) for text, _, _ in lines) < 3:
        return lines, set()

    before = [text for text, _, _ in lines]
    view = image.convert("L")
    view.thumbnail((2500, 2500))
    gray = np.asarray(view)
    scale = np.array([image.width / view.width, image.height / view.height])
    sample = [(text, quad / scale, score) for text, quad, score in lines]
    for i, amount in discounted_unit_prices(gray, sample).items():
        _, quad, score = lines[i]
        lines[i] = amount, quad, score
    for i, reading in recover_receipt_initials(image, lines, reader).items():
        _, quad, score = lines[i]
        lines[i] = reading, quad, score
    faint = _low_contrast(gray, sample)
    quantities = {i: match for i, (text, _, _) in enumerate(lines) if (match := _ITEM.match(text))}
    if faint or len(quantities) >= 3:
        height = median(float(np.linalg.norm(quad[3] - quad[0])) for _, quad, _ in sample)
        flat, local, ink = _flatten(gray, height)
        if faint and (english := english_engine()) is not None:
            # A recognition-only call initializes the optional English model.
            from PIL import Image
            if english.text_rec is None:
                english(Image.new("RGB", (64, 32), "white"), use_det=False, use_cls=False, use_rec=True)
            for i, (text, quad, score) in enumerate(lines):
                rect = bounds(quad)
                nearby = [word for word, other, confidence in lines if confidence >= .96 and word.isalpha()
                          and abs(rect[0] - bounds(other)[0]) < rect[3] - rect[1]
                          and abs(rect[1] - bounds(other)[1]) < 3 * (rect[3] - rect[1])]
                if reader is not None:
                    text = _compound_text(text, quad / scale, local, ink, nearby, reader)
                text = _faint_text(text, quad / scale, gray, local, ink, engine, english)
                lines[i] = text, quad, score
            lines.extend(_missing_lines((flat, ink), engine, scale, lines, amount_boxes))
        if len(quantities) >= 3 and reader is not None:
            for i, match in quantities.items():
                text, quad, score = lines[i]
                if text == before[i]:
                    lines[i] = _item_text(text, match, (gray, flat, local, ink), quad / scale, reader), quad, score

    changed = {i for i, text in enumerate(before) if lines[i][0] != text}
    changed.update(range(len(before), len(lines)))
    for i, (text, quad, score) in enumerate(lines):
        if label := _LABEL_PRICE.fullmatch(text):
            lines[i] = f"{label[1]}: {label[2]}", quad, score
    return lines, changed
