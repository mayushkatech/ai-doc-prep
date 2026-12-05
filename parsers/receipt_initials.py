"""Confirm a clipped initial on Indonesian receipt lines with surviving ink."""

import re
from functools import partial

from PIL import Image, ImageOps

from .common import ParseError
from .ocr_language import MODEL_DIR
from .photo_detail import bounds


_WORD = re.compile(r"[A-Za-z]+")
_RECEIPT_WORDS = frozenset({"ayam", "bayar", "goreng", "ikan", "jumlah", "kembali", "minuman", "nasi",
                            "pajak", "pedas", "polos", "sambal", "tahu", "telur", "tempe", "tunai"})


def _ink_fragment(pixels, line_start, line_height):
    import numpy as np

    if line_height < 25:
        return None
    rgb = pixels.astype(np.float32)
    gray = rgb.mean(axis=2)
    blue = rgb[:, :, 2] - rgb[:, :, :2].mean(axis=2)
    steps = np.abs(np.diff(gray, axis=1)).mean(axis=0)
    left = max(3, round(line_start - .10 * line_height))
    right = min(len(steps), round(line_start + .20 * line_height))
    if left >= right:
        return None
    edge = left + np.argmax(steps[left:right]) + 1
    prev = max(0, edge - round(.15 * line_height))
    if steps[edge-1] < max(12, 4 * np.median(steps[prev:edge-2])):
        return None
    # The surviving stroke is followed by paper before the first complete letter.
    width = max(6, round(.22 * line_height))
    stripe = gray[:, edge:edge+width]
    paper = np.percentile(stripe, 85)
    columns = np.count_nonzero((stripe < paper - 25) & (blue[:, edge:edge+width] > 25), axis=0)
    ink = columns >= max(3, round(.1 * line_height))
    gaps = np.flatnonzero(~ink[:max(3, round(.10 * line_height))])
    if not ink[0] or not gaps.size:
        return None
    end = gaps[0]
    if end < 2 or len(ink) < end + 3 or ink[end:end+2].any() or not ink[end+2:].any():
        return None
    return edge + end


def _read_line(image, reader, *, double=False):
    if double:
        image = image.resize((2 * image.width, 2 * image.height), Image.Resampling.LANCZOS)
    try:
        return _WORD.findall(reader(ImageOps.expand(image, border=12, fill=255), ("--psm", "7")))
    except ParseError:
        return []


def _reread(text, first, crop, fragment_end, evidence, reader):
    gray = crop.convert("L")
    native = _read_line(gray, reader)
    higher = _read_line(ImageOps.autocontrast(gray, cutoff=2), reader, double=True)
    if not native or not higher or native[0] != higher[0]:
        return text
    word = native[0]
    if (word[1:].casefold() != first[0].casefold() or not word[0].isupper() or
            any(len(evidence.intersection(w.casefold() for w in reading[1:])) < 2 for reading in (native, higher))):
        return text
    # A reading produced without the partial glyph can be a contextual guess.
    excluded = _read_line(gray.crop((fragment_end, 0, gray.width, gray.height)), reader)
    if not excluded or excluded[0].casefold() == word.casefold():
        return text
    return word + text[first.end():]


def recover_receipt_initials(image, lines, reader):
    if reader is None or not (MODEL_DIR / "ind.traineddata").is_file():
        return {}
    import numpy as np

    recognize = partial(reader, languages="ind", directory=("--tessdata-dir", str(MODEL_DIR)))
    changes = {}
    for i, (text, quad, _) in enumerate(lines):
        first = _WORD.match(text)
        if not first or not first[0].islower() or not 3 <= len(first[0]) <= 12:
            continue
        context = _RECEIPT_WORDS.intersection(word.casefold() for word in _WORD.findall(text[first.end():]))
        if len(context) < 2:
            continue
        x0, y0, x1, y1 = bounds(quad)
        height = y1 - y0
        left = max(0, round(x0 - .48 * height))
        crop = image.crop((left, max(0, round(y0 - .04 * height)),
                           min(image.width, round(x1 + .17 * height)), min(image.height, round(y1 + .13 * height))))
        fragment_end = _ink_fragment(np.asarray(crop.convert("RGB")), x0-left, height)
        if fragment_end is not None:
            reading = _reread(text, first, crop, fragment_end, context, recognize)
            if reading != text:
                changes[i] = reading
    return changes
