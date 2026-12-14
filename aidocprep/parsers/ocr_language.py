"""Local script selection and sparse text recovery for raster documents."""
import csv
import io
import re
import shutil
import subprocess
import unicodedata
from functools import lru_cache

from PIL import Image, ImageChops, ImageFilter, ImageOps

from .runtime import DIRECTORY as MODEL_DIR

from .common import ParseError
from .recognition import REVIEW_THRESHOLD

SCRIPTS = {"tam": ("\u0b80", "\u0bff"), "hin": ("\u0900", "\u097f")}


def words(image, reader, mode, *, keep_lines=False):
    result = reader(image, ("--psm", str(mode), "tsv"))
    for record in csv.DictReader(io.StringIO(result), delimiter="\t", quoting=csv.QUOTE_NONE):
        if record["level"] == "5" and record["text"] and record["text"].strip():
            x, y, w, h = (int(record[k]) for k in ("left", "top", "width", "height"))
            text = record["text"].strip()
            # Tesseract can append a non-joiner to a Tamil word ending in pulli.
            # Leave word-internal shaping controls and other scripts intact.
            if text.endswith("\u0bcd\u200c"):
                text = text[:-1]
            group = (record["block_num"], record["par_num"])
            if keep_lines:
                group += (record["line_num"],)
            yield text, (x, y, x+w, y+h), float(record["conf"]), group


@lru_cache(maxsize=1)
def language_data():
    if all((MODEL_DIR / (lang + ".traineddata")).is_file() for lang in ("eng", *SCRIPTS)):
        return ("tam", "hin"), ("--tessdata-dir", str(MODEL_DIR))
    exe = shutil.which("tesseract")
    if not exe:
        raise ParseError("dependency", "Local OCR requires Tesseract on PATH.")
    result = subprocess.run([exe, "--list-langs"], check=False, capture_output=True, timeout=15)
    available = result.stdout.decode("utf-8", "replace").splitlines()
    return tuple(lang for lang in SCRIPTS if lang in available), ()


def preview(image, limit=1600):
    sample = image.convert("L")
    sample.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    return sample


def remove_background(gray):
    # Subtract local illumination to isolate dark ink on patterned cards.
    return ImageChops.subtract(gray.filter(ImageFilter.GaussianBlur(10)), gray).point(
        lambda value: 0 if value > 13 else 255)


def script_support(tokens, langs):
    scores = {}
    for lang in langs:
        lo, hi = SCRIPTS[lang]
        hits = [(sum(lo <= c <= hi and c.isalpha() for c in text), conf) for text, _, conf, _ in tokens]
        reliable = [n for n, conf in hits if n >= 2 and conf >= 70]
        if len(reliable) >= 2 or any(n >= 3 and conf >= 92 for n, conf in hits):
            scores[lang] = sum(reliable)
    return scores


class LanguageReader:
    def __init__(self, recognize, langs, directory, textured):
        self.recognize = recognize
        self.langs = "+".join(langs)
        self.directory = directory
        self.textured = textured

    def __call__(self, image, options=()):
        return self.recognize(image, options, languages=self.langs, directory=self.directory)


def choose_reader(image, recognize, report):
    langs, directory = language_data()
    if len(langs) < len(SCRIPTS):
        warning = (
            "Some OCR language models are unavailable. Run python -m setup_ocr "
            "(setup_ocr.py in a checkout) to enable English, Tamil and Hindi."
        )
        if warning not in report.warnings:
            report.warnings.append(warning)
    if not langs or min(image.size) < 10:
        return recognize
    sample = preview(image)
    probe = LanguageReader(recognize, ("eng", *langs), directory, False)
    support = script_support(list(words(sample, probe, 11)), langs)
    textured = False
    if not support and sum(sample.histogram()[40:222]) > sample.width * sample.height * .15:
        support = script_support(list(words(remove_background(sample), probe, 11)), langs)
        textured = bool(support)
    if not support:
        return recognize
    langs = sorted(support, key=support.get, reverse=True)
    return LanguageReader(recognize, (*langs, "eng"), directory, textured)


def sparse_words(image, reader, limit):
    sample = preview(image, limit)
    if reader.textured:
        sample = remove_background(sample)
    sparse = words(sample, reader, 11)
    sx, sy = image.width / sample.width, image.height / sample.height
    return [(text, (round(a*sx), round(b*sy), round(c*sx), round(d*sy)), conf, ("sparse", limit, *group))
            for text, (a,b,c,d), conf, group in sparse]


def spelling(text):
    # Signs, units and accounting parentheses change amounts even when every
    # digit agrees. Ignore incidental punctuation around ordinary words.
    numeric = any(c.isdecimal() for c in text)
    return "".join(c for c in unicodedata.normalize("NFC", text.casefold())
                   if unicodedata.category(c)[0] in {"L", "M", "N"}
                   or (numeric and (c in "+-−.,٫٬()%٪‰‱" or unicodedata.category(c) == "Sc")))


def merge_readings(primary, candidates, conflicts):
    for text, box, conf, group in candidates:
        if not any(c.isalnum() for c in text):
            continue
        a,b,c,d = box
        area = (c-a)*(d-b)
        matches = []
        for i, (_, (x,y,z,w), _, _) in enumerate(primary):
            overlap = max(0, min(c,z)-max(a,x)) * max(0, min(d,w)-max(b,y))
            old_area = (z-x)*(w-y)
            if overlap and overlap >= .45*min(area, old_area):
                matches.append((i, overlap/max(area, old_area)))
        if not matches:
            primary.append((text, box, conf, group))
        elif len(matches) == 1:
            i, overlap = matches[0]
            old_text, _, old_conf, old_group = primary[i]
            if (overlap >= .55 and min(conf, old_conf) >= 55 and abs(conf-old_conf) <= 15
                    and spelling(text) != spelling(old_text)):
                conflicts.add(i)
            # An alternate scale can resolve a faint Indic label read as Latin.
            if overlap >= .55 and conf >= old_conf+12 and any(
                    lo <= ch <= hi and ch.isalpha() for ch in text for lo,hi in SCRIPTS.values()):
                primary[i] = (text, box, conf, old_group)


def layout_words(image, reader):
    if not isinstance(reader, LanguageReader):
        return list(words(image, reader, 3)), set()
    sparse = sparse_words(image, reader, 1600)
    dense = list(words(image, reader, 3))
    primary, extra = (sparse, dense) if reader.textured else (dense, sparse)
    def page_artifact(word):
        text, (a,b,c,d), conf, _ = word
        return (conf < REVIEW_THRESHOLD and not any(ch.isalnum() for ch in text) and
                c-a > .5*image.width and d-b > .25*image.height)
    primary = [word for word in primary if not page_artifact(word)]
    conflicts = set()
    merge_readings(primary, extra, conflicts)
    if max(image.size) > 1440:
        merge_readings(primary, sparse_words(image, reader, 1440), conflicts)
    return primary, {primary[i][1] for i in conflicts}


_LOOKALIKES = str.maketrans("OoIilBS", "0011185")


def _digit_conflict(first, second):
    """Require actual digit/letter disagreement, not just case or punctuation."""
    if not second.isascii() or not second.isalnum() or abs(len(first) - len(second)) > 1:
        return False
    left, right = (word.translate(_LOOKALIKES).casefold() for word in (first, second))
    substitutions = sum(a.isdigit() != b.isdigit() and x == y
                        for a, b, x, y in zip(first, second, left, right))
    # One merged pair of narrow strokes can change the length. In that case,
    # require two separate digit/letter disagreements at matching positions.
    if left == right:
        return substitutions >= 1
    return (len(first) != len(second) and substitutions >= 2
            and sum(x != y for x, y in zip(left, right)) <= 1)


def _inconsistent_digits(crop, text):
    """Check whether two copies of a digit have distinctly different printed widths."""
    from .printed_text import profile_runs

    # Require one segment per character at both contrast levels. Connected
    # letters, noise and uncertain boundaries cannot support this comparison.
    suspects = {digit for digit in "01" if text.count(digit) >= 2}
    for threshold in (105, 145):
        ink = crop.point(lambda value: 255 if value < threshold else 0)
        widths = [end - start for start, end in profile_runs(ink.getprojection()[0])]
        if len(widths) != len(text):
            return False
        for digit in tuple(suspects):
            sizes = [width for width, char in zip(widths, text) if char == digit]
            if max(sizes) - min(sizes) < 4 or min(sizes) > .8 * max(sizes):
                suspects.remove(digit)
        if not suspects:
            return False
    return True


def _field_candidates(tokens, fields):
    """Prioritize a failed labeled value even when it follows eight other codes."""
    failed = {}
    for field in fields:
        if field.column is not None:
            continue  # Columns are validated once table geometry is available.
        if field.label is None:
            if len(tokens) == 1 and (issue := field.issue(tokens[0][0])):
                failed[tokens[0][1]] = dict(field=field.name, field_issue=issue)
            continue
        names = field.label.casefold().rstrip(":# ").split()
        for i in range(len(names), len(tokens)):
            if not names or any(tokens[i-j][0].casefold().rstrip(":#") != name
                                for j, name in enumerate(reversed(names), 1)):
                continue
            if tokens[i][0] in (":", "#"):
                i += 1
                if i >= len(tokens):
                    continue
            text, box, _, _ = tokens[i]
            before = tokens[i-1][1]
            if before[3] <= box[1] or box[3] <= before[1] or text.casefold().rstrip(":#") == names[0]:
                continue
            if field.pattern and len(text) < len(field.pattern) and i+1 < len(tokens):
                following, bounds, *_ = tokens[i+1]
                if bounds[1] < box[3] and box[1] < bounds[3] and len(text+following) == len(field.pattern):
                    continue  # Review both fragments together after layout.
            if issue := field.issue(text):
                failed[box] = dict(field=field.name, field_issue=issue)
    return failed


def identifier_conflicts(image, reader, tokens, known=(), *, fields=(), details=None):
    """Check at most eight crops and make at most two OCR calls. Keep the input text."""
    conflicts = set()
    failed = _field_candidates(tokens, fields)
    if details is not None:
        details.update(failed)
    if failed:
        tokens = sorted(tokens, key=lambda t: t[1] not in failed)
    attempts = crops = 0
    for text, box, confidence, _ in tokens:
        if crops >= 8:
            break
        priority = box in failed
        if not priority:
            if box in known or confidence < REVIEW_THRESHOLD:
                continue
            if not (2 <= len(text) <= 12 and text.isascii() and text.isalnum()):
                continue
            if sum(c in "OoIil01" for c in text) < max(2, len(text) / 2) and not (
                text.isupper() and any(c.isdigit() for c in text) and any(c in "B8S5" for c in text)
            ):
                continue
        a, b, c, d = box
        if not (10 <= d - b <= 320 and 4 <= c - a <= 2400):
            continue
        crops += 1
        crop = image.crop(box).convert("L")
        if (text.count("0") >= 2 or text.count("1") >= 2) and _inconsistent_digits(crop, text):
            conflicts.add(box)
            if not priority:
                continue
        # High scores still hide O/0 and I/1 substitutions. For a string
        # of digits, change contrast as well as the segmentation mode.
        binary = text.isascii() and text.isdigit()
        if attempts >= 2 or (confidence >= 90 and not (priority or binary)):
            continue
        padded = ImageOps.expand(crop, border=round(.6 * crop.height), fill=255)
        modes = (7, 8) if binary else (8,)
        if priority or confidence >= 90:
            modes = (7,)
        for mode in modes:
            if attempts >= 2:
                break
            attempts += 1
            probe = padded
            if mode == 7:
                probe = padded.resize((2*padded.width, 2*padded.height), Image.Resampling.LANCZOS)
                probe = probe.point(lambda value: 255 if value >= 140 else 0)
            try:
                alternate = list(words(probe, reader, mode))
            except ParseError:
                return conflicts  # A failed optional check cannot invalidate the page.
            if len(alternate) != 1 or alternate[0][2] < 50:
                continue
            candidate = alternate[0][0]
            if (priority and text != candidate) or _digit_conflict(text, candidate):
                conflicts.add(box)
                if details is not None:
                    details.setdefault(box, {})["alternative"] = candidate
                break
    return conflicts


def recheck_identifiers(image, reader, tokens, conflicts, *, fields=(), details=None):
    """Record competing readings and fix only independently verified doubled separators."""
    from .printed_text import profile_runs

    result = list(tokens)
    conflicts.update(identifier_conflicts(image, reader, result, conflicts, fields=fields, details=details))
    revised = set()
    attempts = 0
    for index, (text, box, confidence, group) in enumerate(result):
        if attempts >= 4:
            break
        if confidence >= REVIEW_THRESHOLD or box in conflicts or (details and box in details):
            continue
        parts = re.fullmatch(r"([A-Za-z]{2,32})([-_/:]{2})([0-9]{2,32})", text)
        if not parts:
            continue
        a, b, c, d = box
        if not (48 <= d - b <= 320 and d - b < c - a <= 2400):
            continue
        # Separate ink columns must support exactly one fewer symbol. Never
        # remove a separator merely because the spelling looks unusual.
        attempts += 1
        patch = image.crop(box).convert("L")
        mask = patch.point(lambda value: 255 if value < 140 else 0)
        if len(list(profile_runs(mask.getprojection()[0]))) != len(text) - 1:
            continue
        region = max(0, a - 4), max(0, b - 6), min(image.width, c + 4), min(image.height, d + 6)
        crop = image.crop(region).convert("L")
        choices = {parts[1] + char + parts[3] for char in parts[2]}
        for height in (32, 48):
            size = round(crop.width * height / crop.height), height
            scaled = crop.resize(size, Image.Resampling.LANCZOS)
            try:
                reading = list(words(ImageOps.expand(scaled, border=16, fill=255), reader, 7))
            except ParseError:
                break
            if len(reading) != 1 or reading[0][2] < 85 or reading[0][0] not in choices:
                break
            choices = {reading[0][0]}
        else:
            result[index] = (reading[0][0], box, confidence, group)
            revised.add(box)
    return result, revised
