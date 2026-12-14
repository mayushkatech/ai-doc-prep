"""Bounded, opt-in second readings of identifiers. Never edit document text."""
from itertools import groupby
from math import isfinite

from .common import ParseError
from .ocr_fields import label_positions, review_element
from .ocr_language import words
from .pdf_geometry import union

MAX_CROPS = 12
_LETTERS = dict(zip("015826", "OISBZG"))
_DIGITS = {**{v: k for k, v in _LETTERS.items()}, "L": "1", "|": "1"}


def _candidate(field, text):
    if len(text) != len(field.pattern) or not text.isascii():
        return None
    candidate = "".join(
        _LETTERS.get(c.upper(), c.upper()) if kind == "A" else
        _DIGITS.get(c.upper(), c) if kind == "9" else c
        for kind, c in zip(field.pattern, text)
    )
    return candidate if field.issue(candidate) is None else None


def alternatives(crop):
    """Read an isolated crop with installed models only. Scores are model-specific."""
    from .photo_ocr import _engine, _lock

    evidence = []
    with _lock:
        for english, model in ((False, "rapidocr-multilingual"), (True, "rapidocr-english")):
            engine = _engine(english)
            if engine is None:
                break
            result = engine(crop.convert("RGB"), use_det=False, use_cls=False, use_rec=True)
            reading = {"model": model, "text": " ".join(result.txts or ())}
            scores = getattr(result, "scores", None)
            if scores is not None and len(scores) == 1 and isfinite(scores[0]):
                reading["score"] = float(scores[0])
            evidence.append(reading)
    return evidence


def suggest(field, mark, crop):
    """Require a valid two-of-three reading. A vote never clears the review flag."""
    try:
        evidence = alternatives(crop)
    except (MemoryError, SystemError):
        raise
    except Exception:
        # Optional native models or their runtime may be absent or unusable.
        evidence = []
    mark["recognition_evidence"] = evidence
    if len(evidence) != 2:
        mark["suggestion_status"] = "unavailable"
        return
    votes = [_candidate(field, entry["text"]) for entry in (mark, *evidence)]
    for candidate in votes:
        if candidate and votes.count(candidate) >= 2:
            mark.update(suggestion=candidate, suggestion_status="review")
            return
    mark["suggestion_status"] = "no_agreement"


def _retry(bitmap, reader, short, fields):
    """One alternate layout shared by all short labels. Keep each TSV line separate."""
    found = {index: [] for index in short}
    tokens = words(bitmap, reader, 6, keep_lines=True)
    for _, group in groupby(tokens, key=lambda word: word[3]):
        line = list(group)
        text = " ".join(w[0] for w in line)
        bounds = []
        offset = 0
        for token, box, confidence, _ in line:
            end = offset + len(token)
            bounds.append((offset, end, box, confidence))
            offset = end + 1
        labels = label_positions(text, fields)
        for index, field in short.items():
            for start, end in field.spans(text, labels):
                if start == end:
                    continue
                parts = [b for b in bounds if b[0] < end and start < b[1]]
                value = text[start:end]
                mark = dict(text=value, bbox=union(b[2] for b in parts), field=field.name,
                            reason="alternate_layout")
                precise = parts[0][0] == start and parts[-1][1] == end
                if precise and len(parts) == 1 and 0 <= parts[0][3] <= 100:
                    mark["confidence"] = parts[0][3]
                if issue := field.issue(value):
                    mark["field_issue"] = issue
                found[index].append((mark, precise))
    return found


def _crop(bitmap, box):
    left, top, right, bottom = map(round, box)
    height, width = bottom-top, right-left
    if not (4 <= height <= 320 and 4 <= width <= min(2400, height*32)):
        return None
    gap = round(.4 * height)
    return bitmap.crop((max(0, left-gap), max(0, top-gap),
                        min(bitmap.width, right+gap), min(bitmap.height, bottom+gap)))


def check_raster(items, bitmap, report, reader):
    """Check one oriented frame or scan before projecting pixels to PDF points or runs."""
    fields = report.recognition.fields
    if not fields:
        return items
    readings = [[] for _ in fields]
    checked = [review_element(dict(item, method="ocr"), fields, readings=readings) for item in items]
    first = next((e for e in checked if e.get("text", "").strip() or "rows" in e), None)
    if first is None:
        if not any(f.min_occurrences for f in fields):
            return checked
        report.skip("No primary OCR text. Verify any alternate field readings against the original.")
        first = dict(type="image", text="", method="ocr", bbox=(0, 0, *bitmap.size),
                     ocr_status="no_text_recognized")
        checked.append(first)

    counts = [sum(bool(mark["text"]) for mark, _ in pairs) for pairs in readings]
    short = {i: f for i, f in enumerate(fields) if f.label and counts[i] < f.min_occurrences}
    retry = {}
    if short and not report.recognition.custom:
        try:
            retry = _retry(bitmap, reader, short, fields)
        except (ParseError, OSError, KeyError, ValueError):
            pass  # Report the original count and the failed layout check below.

    remaining = MAX_CROPS
    for i, field in enumerate(fields):
        if not (field.min_occurrences or field.suggest):
            continue
        pairs = readings[i]
        initial = located = counts[i]
        layout = "original"
        if i in short:
            layout = "unavailable" if i not in retry else "no_improvement"
            if len(retry.get(i, ())) > initial:
                layout = "alternate"
                pairs = retry[i]
                located = len(pairs)
                first.setdefault("ocr_review", []).extend(mark for mark, _ in pairs)
        missing = max(0, field.min_occurrences - located)
        if missing:
            report.skip(f"OCR field {field.name!r} required {field.min_occurrences} occurrences, found {located}.")
            first.setdefault("ocr_review", []).append(dict(
                field=field.name, field_issue="insufficient_occurrences", text="", bbox=(0, 0, *bitmap.size)))
        unresolved = max(0, field.min_occurrences - len(pairs))
        for mark, precise in pairs:
            if not mark.get("field_issue"):
                continue
            unresolved += 1
            if not field.suggest:
                continue
            if report.recognition.custom:
                mark["suggestion_status"] = "custom_provider"
            elif not remaining:
                mark["suggestion_status"] = "limit"
            elif not precise or not mark["text"] or (crop := _crop(bitmap, mark["bbox"])) is None:
                mark["suggestion_status"] = "no_crop"
            else:
                remaining -= 1
                suggest(field, mark, crop)
        first.setdefault("ocr_field_checks", []).append(dict(
            field=field.name, minimum=field.min_occurrences, initial=initial, located=located,
            missing=missing, unresolved=unresolved, layout=layout,
            readings=[dict(mark) for mark, _ in pairs]))
    return checked
