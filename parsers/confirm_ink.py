"""Check a possible missing letter against two contrast renderings of the source."""
from .photo_detail import bounds, overlap


def insertion_index(original, reading):
    if len(reading) != len(original) + 1:
        return None
    slot = next((i for i, (a, b) in enumerate(zip(original, reading)) if a != b), len(original))
    if slot == len(original) or not reading[slot].isalpha():
        return None
    if reading[:slot] + reading[slot+1:] != original:
        return None
    return slot


def inserted_word(text, slot, characters, scale):
    import numpy as np

    if "".join(c for c, _, _ in characters) != "".join(text.split()):
        return None
    start = slot
    while start and not text[start-1].isspace():
        start -= 1
    end = slot + 1
    while end < len(text) and not text[end].isspace():
        end += 1
    first_char = sum(not c.isspace() for c in text[:start])
    word_quads = [q for _, _, q in characters[first_char:first_char+end-start]]
    word_box = bounds(np.concatenate(word_quads) * scale)
    ch, confidence, quad = characters[first_char + slot-start]
    if ch != text[slot] or confidence < .88:
        return None
    return text[start:end], word_box, bounds(quad)


def additions(reading, original, original_boxes, response, scale):
    import numpy as np

    choices = {}
    if not reading.txts or not reading.word_results:
        return choices
    for text, quad, confidence, chars in zip(reading.txts, reading.boxes, reading.scores, reading.word_results):
        if confidence < .92 or not chars:
            continue
        box = bounds(quad * scale)
        i, fit = max(((i, overlap(box, old)) for i, old in original_boxes.items()), key=lambda pair: pair[1])
        if fit < .72:
            continue
        slot = insertion_index(original.txts[i], text)
        if slot is None:
            continue
        word = inserted_word(text, slot, chars, scale)
        if word is None:
            continue
        token, word_box, letter_box = word
        x, y, right, bottom = letter_box
        ink = response[max(0, int(y)):int(bottom)+1, max(0, int(x)):int(right)+1]
        if ink.size and np.count_nonzero(ink > 1.5) >= .025 * ink.size:
            # Multiple proposals for the same original line leave its reading unresolved.
            choices[i] = (text, slot, letter_box, token, word_box) if i not in choices else None
    return {i: data for i, data in choices.items() if data is not None}


def confirm_faint_letters(image, output, engine):
    """Return revised words for review, indexed by the primary reader's line."""
    import cv2
    import numpy as np
    from PIL import Image

    originals = {i: bounds(quad) for i, (text, conf, quad) in enumerate(zip(output.txts, output.scores, output.boxes))
                 if len(text.split()) >= 3 and len(text) >= 8 and .7 <= conf < .985}
    if not originals:
        return {}
    view = image.convert("L")
    view.thumbnail((2500, 2500))
    gray = np.asarray(view)
    paper = cv2.GaussianBlur(gray, (0, 0), max(8, min(gray.shape)/43))
    flat = cv2.divide(gray, paper, scale=228)
    width = max(3, round(min(gray.shape)/80) | 1)
    # Dark print contrasts with the paper in both axes. A long crease can
    # have strong contrast in just one axis.
    horizontal = cv2.morphologyEx(flat, cv2.MORPH_BLACKHAT, np.ones((1, width), "uint8"))
    vertical = cv2.morphologyEx(flat, cv2.MORPH_BLACKHAT, np.ones((width, 1), "uint8"))
    ink = np.sqrt(horizontal.astype(np.float32) * vertical)
    response = ink / np.maximum(3, np.sqrt(cv2.GaussianBlur(ink**2, (0, 0), 10)))
    scale = np.array([image.width/view.width, image.height/view.height])

    # RapidOCR stores inference arguments on the shared reader, including
    # options that a later caller can omit. Restore them while its lock is held.
    options = {name: getattr(engine, name) for name in
               ("use_det", "use_cls", "use_rec", "return_word_box", "return_single_char_box")}
    views = []
    try:
        for weight in (65, 115):
            detail = np.uint8(np.clip(249-weight*response, 0, 255))
            reading = engine(Image.fromarray(detail).convert("RGB"), use_det=True, use_cls=False, use_rec=True,
                             return_word_box=True, return_single_char_box=True)
            proposals = additions(reading, output, originals, response, scale)
            if not proposals:
                return {}
            views.append(proposals)
    except (OSError, RuntimeError, ValueError, cv2.error):
        return {}
    finally:
        engine.update_params(**options)

    review = {}
    texts = list(output.txts)
    for i in views[0].keys() & views[1].keys():
        first, second = views[0][i], views[1][i]
        if first[:2] == second[:2] and overlap(first[2], second[2]) >= .65:
            texts[i] = first[0]
            review[i] = {"text": first[3], "bbox": list(map(float, first[4])), "reason": "revised_reading"}
    if review:
        output.txts = tuple(texts)
    return review
