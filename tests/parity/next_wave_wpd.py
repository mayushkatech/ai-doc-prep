"""Additional native WordPerfect text and story controls."""

from fieldwork_track import fact
from fixtures import PairedCase
from wp_second_producer import controls
from wp_structure_track import Document, encode, function


def native(key, group, probe, marker, alternate=False):
    from next_wave import specimen

    document = Document()
    outside = "Pending field ticket"
    if probe == 1:
        document.paragraph("Immediately prior ticket 41")
    elif probe == 6:
        document.paragraph("R" * 4100)

    if group == 1:
        name = "Workorder" if not alternate else "Work-book"
        raw = b"Work\x82order" if not alternate else b"Work-book"
        document.add(raw + encode(" " + marker) + b"\xcc", name + " " + marker)
        document.paragraph("Counter-signed ticket #37")
    elif group == 2:
        date = "2026-04-17" if not alternate else "2026-04-27"
        align = function(0xd3, 5, b"\x02\0")
        document.add(encode(marker + " ") + align + encode(date) + b"\xcc", marker + " " + date)
        document.paragraph("Filed separately on 2026-05-04")
    elif group == 3:
        document.note("Routing " + marker, " accepted", "Source approval in register 83" if not alternate else "Archive register 86")
        preview = document.gold.pop()
        document.paragraph("Independent countersign")
        document.gold.append(preview)
    elif group == 6:
        strong, stop_strong = b"\xf2\x0c\xf2", b"\xf3\x0c\xf3"
        emphasis, stop_emphasis = b"\xf2\x08\xf2", b"\xf3\x08\xf3"
        word = "état" if not alternate else "étage"
        document.add(strong + encode(word[:1]) + emphasis + encode(word[1:]) + stop_emphasis
                     + encode(" " + marker) + stop_strong + b"\xcc", word + " " + marker)
        document.paragraph("Independent release")
    elif group == 8:
        tab = function(0xe0, 2 if alternate else 0)
        document.add(encode(marker) + tab + encode("Reviewed ... terminal") + b"\xcc", marker + " Reviewed ... terminal")
    else:
        for value in ["0047", "0058" if not alternate else "0063"]:
            field = function(0xda, 4, flags=3) + encode(value) + function(0xda, 5, flags=3)
            document.add(encode("Page " + marker + " ") + field + b"\xcc", "Page " + marker + " " + value)
    if probe in {2,4,5,7}:
        paragraph = outside + " " + str(probe)
        if group == 3:
            preview = document.gold.pop()
            document.paragraph(paragraph)
            document.gold.append(preview)
        else:
            document.paragraph(paragraph)
    list(controls(document.body))
    return specimen(key, document.finish(), f"WordPerfect native control group {group+1}",
                    "WordPerfect stream and verified archived function framing",
                    facts=[fact(**item) for item in document.gold])


def build(key):
    group, probe = divmod(int(key[-3:]) - 205, 8)
    if group >= 12:
        from next_wave_workflows import execute

        return execute(key, probe, lambda marker: native(key, group - 12, 0, marker), "Delivery 47", "Delivery 58")
    original = native(key, group, probe, "Delivery 47")
    if probe == 3:
        return PairedCase(key, {"original": original, "alternate": native(key, group, probe, "Delivery 47", True)})
    return original


GROUPS = (1, 2, 3, 6, 8, 9)
RECIPES = {f"WPD-{205 + 8 * group + probe}": build
           for offset in (0, 12) for group in (base + offset for base in GROUPS) for probe in range(8)}
