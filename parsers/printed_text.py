"""Verify ambiguous OCR glyphs against the ink of clean machine-printed lines."""
from functools import lru_cache
from itertools import groupby
from string import ascii_letters, digits, punctuation

from PIL import Image, ImageChops, ImageFont


@lru_cache(maxsize=128)
def font_at(name, size):
    try:
        if name is None:
            return ImageFont.load_default(size=size)
        return ImageFont.truetype(name, size)
    except OSError:
        return None


def render_ink(name, size, text):
    font = font_at(name, size)
    if font is None or not text:
        return None
    mask, (x,y) = font.getmask2(text, mode="L", anchor="ls")
    if not mask.size[0] or not mask.size[1]:
        return None
    raster = Image.frombytes("L", mask.size, bytes(mask)).point(lambda v: 255 if v > 110 else 0)
    box = raster.getbbox()
    if box is None:
        return None
    return raster.crop(box), x+box[0], y+box[1]


@lru_cache(maxsize=8192)
def ink(name, size, text):
    return render_ink(name, size, text)


def signature(image):
    thumb = image.resize((16, 20), Image.Resampling.BOX).point(lambda v: 255 if v > 127 else 0)
    return int.from_bytes(thumb.convert("1").tobytes(), "big")


def mismatch(target, sample):
    return (abs(target[0]-sample[0]) + abs(target[1]-sample[1]) +
            (target[2]^sample[2]).bit_count()/16)


@lru_cache(maxsize=8192)
def metric(name, size, text):
    record = ink(name, size, text)
    if record:
        img, _, _ = record
        return *img.size, signature(img)


def profile_runs(profile):
    for present, positions in groupby(range(len(profile)), profile.__getitem__):
        if present:
            indices = list(positions)
            yield indices[0], indices[-1]+1


def token_ink(mask, box):
    a,b,c,d = box
    clipped = max(0,round(a)-2), max(0,round(b)-2), min(mask.width,round(c)+2), min(mask.height,round(d)+2)
    if clipped[0] >= clipped[2] or clipped[1] >= clipped[3]:
        return None
    token = mask.crop(clipped)
    bounds = token.getbbox()
    if not bounds:
        return None
    token = token.crop(bounds)
    return (token.width, token.height, signature(token)), clipped[1]+bounds[1]


FONTS = ("arial.ttf", "LiberationSans-Regular.ttf", "DejaVuSans.ttf", "segoeui.ttf")
NUMERIC_FONTS = (*FONTS, "consola.ttf", "LiberationMono-Regular.ttf", "DejaVuSansMono.ttf", None)


def identify(mask, tokens):
    fonts = NUMERIC_FONTS if any(c.isdecimal() for t in tokens for c in t["text"]) else FONTS
    for token in sorted(tokens, key=lambda t: len(t["text"]), reverse=True):
        word = token["text"]
        if not (3 <= len(word) <= 32 and word.isalnum()):
            continue
        observed = token_ink(mask, token["bbox"])
        if not observed:
            continue
        shape, top = observed
        for name in fonts:
            reference = metric(name, 50, word)
            if not reference:
                continue
            estimate = round(50 * shape[0] / reference[0])
            if not 9 <= estimate <= 128:
                continue
            for size in (estimate, estimate-1, estimate+1):
                candidate = metric(name, size, word)
                if candidate and mismatch(shape,candidate) <= 2.3:
                    return name, size, top-ink(name,size,word)[2]
    return None


ALPHABET = ascii_letters + digits + punctuation + "–—−×÷±€£¥₹½¼¾¹²³°‰ÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸàâäçéèêëîïôöùûüÿ"
SUPERSCRIPT_DIGITS = str.maketrans("¹²³", "123")


@lru_cache(maxsize=32)
def alphabet(name, size):
    return {c: (*metric(name,size,c), ink(name,size,c)[2]) for c in ALPHABET if metric(name,size,c)}


def verified_word(mask, box, guessed, name, size, baseline):
    stamp = mask.crop(box)
    target = stamp.width, stamp.height, signature(stamp)
    choices = {guessed}
    # In a connected cluster an OCR engine can normalize typographic punctuation.
    for variants in ("-–—−", "0Oo", "I1l|", ".,", "½¼¾%", "EÉÈÊË", "eéèêë"):
        for index, char in enumerate(guessed):
            if char in variants:
                choices.update(guessed[:index]+v+guessed[index+1:] for v in variants)
    for index, char in enumerate(guessed):
        if char == "?":
            choices.update(guessed[:index]+v+guessed[index+1:] for v in "¹²³")
    shapes = alphabet(name,size)
    letters = []
    for left,right in profile_runs(stamp.getprojection()[0]):
        part = stamp.crop((left,0,right,stamp.height))
        crop = part.getbbox()
        part = part.crop(crop)
        sample = part.width, part.height, signature(part)
        offset = box[1] + crop[1] - baseline
        errors = ((mismatch(sample, shape) + abs(offset - shape[3]), char)
                  for char, shape in shapes.items())
        score, letter = min(errors, key=lambda match: match[0])
        if score > 5:
            break
        letters.append(letter)
    else:
        choices.add("".join(letters))
    matches = []
    for candidate in choices:
        shape = metric(name,size,candidate)
        if shape:
            score = mismatch(target,shape) + abs(box[1]-baseline-ink(name,size,candidate)[2])
            if score <= 4 and abs(shape[0]-stamp.width) <= 2 and abs(shape[1]-stamp.height)<=1:
                pattern = ink(name,size,candidate)[0].resize(stamp.size,Image.Resampling.NEAREST)
                difference = ImageChops.difference(stamp,pattern).histogram()[255] / max(1,stamp.histogram()[255])
                if difference < .23:
                    matches.append((difference, candidate != guessed,candidate))
    if not matches:
        return None
    best = min(matches)[2]
    if guessed.isdecimal() and best.translate(SUPERSCRIPT_DIGITS) == guessed:
        return guessed
    # Font hinting and fractional placement can make a vertical stroke
    # indistinguishable from an uppercase I, lowercase l or vertical bar.
    vertical = str.maketrans({"I":"|","l":"|"})
    return guessed if guessed and guessed.translate(vertical)==best.translate(vertical) else best


def verified_line(gray, box, tokens):
    left, top, right, bottom = box
    if right-left > 3200 or len(tokens)>40 or bottom-top<10:
        return None
    mask = gray.crop(box).point(lambda value: 255 if value < 145 else 0)
    local = [dict(token, bbox=(a-left,b-top,c-left,d-top))
             for token in tokens for a,b,c,d in [token["bbox"]]]
    face = identify(mask,local)
    if not face:
        return None
    name,size,baseline = face
    groups = []
    for a,b in profile_runs(mask.getprojection()[0]):
        if groups and a-groups[-1][1] < size*.23:
            groups[-1] = groups[-1][0],b
        else:
            groups.append((a,b))
    parts = []
    previous = None
    for a,b in groups:
        region = mask.crop((a,0,b,mask.height)).getbbox()
        word_box = a,region[1],b,region[3]
        guess = "".join(t["text"] for t in local if a-1 <= (t["bbox"][0]+t["bbox"][2])/2 <= b+1)
        if len(guess) > 64:
            return None
        word = verified_word(mask,word_box,guess,name,size,baseline)
        if not word:
            return None
        if previous is not None:
            last, start = previous
            advance = font_at(name,size).getlength(last) - ink(name,size,last)[1] + ink(name,size,word)[1]
            if a-start-advance > font_at(name,size).getlength(" ")/2:
                parts.append(" ")
        parts.append(word)
        previous = word,a
    result = "".join(parts)
    original = " ".join(t["text"] for t in tokens)
    if result != original and any(c.isdecimal() for c in result + original):
        # A clipped or faint word can disappear from the binary mask.
        if len(original) > 256 or not all(token_ink(mask, t["bbox"]) for t in local):
            return None
        # Fractional placement can make an isolated digit look like a letter.
        # Require a better fit of the entire printed line, including punctuation.
        stamp = mask.crop(mask.getbbox())

        def errors(text):
            # A whole line is used only once. Keep it out of the glyph cache.
            sample = render_ink(name, size, text)
            if not sample or sample[0].size != stamp.size:
                return stamp.width * stamp.height
            return ImageChops.difference(stamp, sample[0]).histogram()[255]

        prior = errors(original)
        if not prior:
            return original
        changed = errors(result)
        if changed > .05 * stamp.histogram()[255] or changed >= prior:
            return None
    return result or None
