"""Additional source-labelled cases from common document and export workflows."""

from fixtures import Case

FIRST, LAST = 201, 204
TEXT = ["CSV", "EML", "EPUB", "HTML", "IPYNB", "JSON", "JSONL", "MD", "ORG", "RST", "RTF", "TSV", "TXT", "XML", "ZIP"]
OFFICE = ["DOC", "DOCX", "MSG", "ODP", "ODS", "ODT", "PPT", "PPTX", "WPD", "XLS", "XLSB", "XLSX"]
VISUAL = ["BMP", "GIF", "HEIC", "JPEG", "PDF", "PNG", "TIFF", "WEBP"]


def ids():
    return {f"{fmt}-{number:03}" for fmt in TEXT + OFFICE + VISUAL
            for number in range(FIRST, LAST + 1)}


def fact(text=None, *, contains=False, count=1, same_element=False, **fields):
    return {"text": text, "contains": contains, "count": count, "same_element": same_element, "fields": fields}


def specimen(key, subject, data, facts, *, shared=(), absent=(), producer, **options):
    return Case(key, data, "fieldwork", {"subject": subject, "facts": facts,
                "shared": list(shared), "absent": list(absent)}, producer=producer, **options)


def build(key):
    fmt, number = key.split("-")
    if fmt in TEXT:
        from fieldwork_text import build_text
        return build_text(key, fmt, int(number) - FIRST)
    if fmt in OFFICE:
        from fieldwork_office import build_office
        return build_office(key, fmt, int(number) - FIRST)
    from fieldwork_visual import build_visual
    return build_visual(key, fmt, int(number) - FIRST)


def check(case, elements, reference):
    if reference:
        text = " ".join(" ".join(e["text"].split()) for e in elements)
        offset = 0
        result = {}
        for phrase in case.gold["shared"]:
            start = text.find(phrase, offset)
            result[f"shared text in order: {phrase}"] = start != -1
            if start != -1:
                offset = start + len(phrase)
        return result

    result = {}
    previous = (-1, -1)
    for number, expected in enumerate(case.gold["facts"], 1):
        matches = []
        for index, element in enumerate(elements):
            target = expected["text"]
            if target is not None:
                actual = element["text"]
                if not (target in actual if expected["contains"] else target == actual):
                    continue
            if all(element.get(k) == v for k, v in expected["fields"].items()):
                matches.append((index, element["text"].find(target) if target else 0))
        result[f"fact {number} count"] = len(matches) == expected["count"]
        if expected["count"]:
            after = [match for match in matches if match[0] > previous[0]
                     or (expected.get("same_element", False) and match > previous)]
            result[f"fact {number} in order"] = bool(after)
            if after:
                previous = after[0]
    full_text = "\n".join(e["text"] for e in elements)
    for phrase in case.gold["absent"]:
        result[f"excluded text: {phrase}"] = phrase not in full_text
    if "grid" in case.gold:
        from office_track_sheets import check as check_grid
        grid = Case(case.id, b"", "office-grid", case.gold["grid"])
        result.update(check_grid(grid, elements, False))
    return result
