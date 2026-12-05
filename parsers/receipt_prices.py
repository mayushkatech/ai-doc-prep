"""Corroborate a partly covered unit price with nearby print and receipt arithmetic."""

from decimal import Decimal
import re

from .pdf_ocr import line_groups
from .photo_detail import bounds


_ONE_ITEM = re.compile(r"1 ?[xX×]")
_UNIT_PRICE = re.compile(r"[1-9][0-9]{2,7}")
_GROUPED_PRICE = re.compile(r"([1-9][0-9]{0,2})([,.])[0-9]{3}(?:\2[0-9]{3})?")
_DISCOUNT = re.compile(r"DISC(?:OUNT)?\.? ITEM", re.IGNORECASE)
_PERCENT = re.compile(r"-([0-9]{1,2}(?:[.,][0-9]{1,3})?)%")


def _glyph(crop, index, *, fragment=False):
    import cv2
    import numpy as np

    _, ink = cv2.threshold(crop, 0, 255, cv2.THRESH_OTSU | cv2.THRESH_BINARY_INV)
    spans = np.flatnonzero(np.diff(np.r_[False, ink.any(axis=0), False])).reshape(-1, 2)
    if index >= len(spans):
        return None
    left, right = spans[index]
    rows = np.flatnonzero(ink[:, left:right].any(axis=1))
    if right - left < 3 or len(rows) < crop.shape[0] * .35:
        return None
    if fragment:
        if left < 4:
            return None
        columns = crop[:, :left+1].astype(np.float32)
        steps = np.abs(np.diff(columns, axis=1)).mean(axis=0)
        if steps[-1] < max(10, 3 * np.median(steps[:-1])):
            return None
    top = max(0, rows[0]-1)
    bottom = rows[-1] + (2 if fragment else 1)
    return crop[top:bottom, left:right]


def _fit_right_edge(fragment, sample):
    import cv2
    import numpy as np
    import numpy as np

    height, width = fragment.shape
    scores = []
    for sample_width in range(max(width, sample.shape[1]-1), sample.shape[1]+2):
        resized = cv2.resize(sample, (sample_width, height), interpolation=cv2.INTER_LINEAR)
        matching_edge = resized[:, -width:]
        if np.std(matching_edge) < 4 or np.std(fragment) < 4:
            continue
        score = cv2.matchTemplate(matching_edge, fragment, cv2.TM_CCOEFF_NORMED)[0, 0]
        scores.append(float(score))
    return max(scores, default=0)


def _matches_visible_digit(gray, unit, extended, discount):
    import numpy as np
    from rapidocr.utils.process_img import get_rotate_crop_image

    price, total, deduction = [get_rotate_crop_image(gray, quad.astype(np.float32))
                               for quad in (unit, extended, discount)]
    fragment = _glyph(price, 0, fragment=True)
    expected = _glyph(total, 0)
    observed = _glyph(deduction, 1)  # The first component is the minus sign.
    if fragment is None or expected is None or observed is None or fragment.shape[1] < 4:
        return False
    if fragment.shape[1] > .8 * min(expected.shape[1], observed.shape[1]):
        return False
    # The glyph must agree even when the column nearest the mask is excluded.
    for edge in (fragment, fragment[:, 1:]):
        fit = _fit_right_edge(edge, expected)
        if fit < .80 or fit - _fit_right_edge(edge, observed) < .08:
            return False
    return True


def discounted_unit_prices(gray, lines):
    """Return changes by line index for a single item with a printed discount."""
    if not any(_DISCOUNT.fullmatch(text) for text, _, _ in lines):
        return {}
    rows = line_groups([{"index": i, "bbox": bounds(quad)} for i, (_, quad, _) in enumerate(lines)])
    repairs = {}
    for offset in range(len(rows)-3):
        block = rows[offset:offset+4]
        if any(len(row) != 2 for row in block):
            continue
        qty, unit, name, extended, label, rate, caption, discount = [
            lines[entry["index"]] for row in block for entry in row]
        if not (_ONE_ITEM.fullmatch(qty[0]) and _UNIT_PRICE.fullmatch(unit[0]) and
                any(char.isalpha() for char in name[0]) and _DISCOUNT.fullmatch(label[0])):
            continue
        total = _GROUPED_PRICE.fullmatch(extended[0])
        percent = _PERCENT.fullmatch(rate[0])
        deduction = _GROUPED_PRICE.fullmatch(discount[0][1:]) if discount[0].startswith("-") else None
        caption_text = caption[0].upper()
        if (not total or not percent or not deduction or total[2] != deduction[2] or
                len(caption_text) != 6 or not caption_text.isalpha() or
                sum(a != b for a, b in zip(caption_text, "AMOUNT")) > 1 or
                min(qty[2], extended[2], label[2], rate[2], discount[2]) < .9):
            continue
        amount_text = extended[0].replace(total[2], "")
        if amount_text == unit[0] or amount_text[1:] != unit[0][1:] or deduction[1][0] != unit[0][0]:
            continue
        reduction = int(discount[0][1:].replace(deduction[2], ""))
        rate_value = Decimal(percent[1].replace(",", "."))
        if reduction * 100 != int(amount_text) * rate_value:
            continue
        # Require a compact block with consistent label and amount columns.
        boxes = [[entry["bbox"] for entry in row] for row in block]
        height = max(box[3]-box[1] for pair in boxes for box in pair)
        if (boxes[-1][0][1] - boxes[0][0][1] > 4 * height or
                max(pair[0][0] for pair in boxes) - min(pair[0][0] for pair in boxes) > height or
                max(pair[1][2] for pair in boxes[1:]) - min(pair[1][2] for pair in boxes[1:]) > height):
            continue
        if _matches_visible_digit(gray, unit[1], extended[1], discount[1]):
            repairs[block[0][1]["index"]] = amount_text
    return repairs
