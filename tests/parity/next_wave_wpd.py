"""Additional native WordPerfect text and story controls."""

from fieldwork_track import fact
from fixtures import PairedCase
from wp_second_producer import controls, packet
from wp_structure_track import Document, encode, function, word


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
    elif group == 4:
        document.body.extend(function(0xd8, 6, b"\x01\x00" + word(1)))
        for level, ordinal, label in [(0, 1, "Parent: " + marker), (1, 1, "Subsection begins"),
                                      (1, 2, "Subsection continues"), (0, 2, "Following parent")]:
            if alternate and level == 1:
                ordinal += 2
            number = (function(0xd4, 0x32, word(0x6520) + bytes([level, 1]), flags=3)
                      + function(0xda, 12, b"\0", flags=3) + encode(str(ordinal))
                      + function(0xda, 13, flags=3) + b"." + function(0xd4, 0x33, flags=3))
            document.add(number + encode(" " + label) + b"\xcc", label, type="list_item", list_ordinal=ordinal)
    elif group == 5:
        document.header("General dispatch heading")
        document.body.extend(function(0xd1, 2, b"\x04"))
        header = document.gold.pop()
        document.paragraph("First section: " + marker)
        document.body.extend(b"\xc7")
        document.paragraph("Second applicable section")
        if alternate:
            document.header("Later distinct heading", 0)
            late = document.gold.pop()
            document.gold.extend((header, late))
        else:
            document.gold.append(header)
    elif group == 6:
        strong, stop_strong = b"\xf2\x0c\xf2", b"\xf3\x0c\xf3"
        emphasis, stop_emphasis = b"\xf2\x08\xf2", b"\xf3\x08\xf3"
        accented = "état" if not alternate else "étage"
        document.add(strong + encode(accented[:1]) + emphasis + encode(accented[1:]) + stop_emphasis
                     + encode(" " + marker) + stop_strong + b"\xcc", accented + " " + marker)
        document.paragraph("Independent release")
    elif group == 8:
        tab = function(0xe0, 2 if alternate else 0)
        document.add(encode(marker) + tab + encode("Reviewed ... terminal") + b"\xcc", marker + " Reviewed ... terminal")
    elif group == 9:
        for value in ["0047", "0058" if not alternate else "0063"]:
            field = function(0xda, 4, flags=3) + encode(value) + function(0xda, 5, flags=3)
            document.add(encode("Page " + marker + " ") + field + b"\xcc", "Page " + marker + " " + value)
    else:
        for n in range(8 if not alternate else 10):
            document.story(f"Registered packet {n}")
        inherited = function(0xdd, 10, word(0) + bytes([69]), refs=(4,), flags=3)
        style_data = packet(document.original, inherited, typ=0x30)
        assert style_data
        late_style = document.packet(0x30, style_data)
        tag = function(0xdd, 10, word(0) + bytes([69]), refs=(late_style,), flags=3)
        document.add(tag + encode(marker) + function(0xdd, 11, flags=3) + b"\xcc", marker, type="heading", level=2)
        document.paragraph("Ordinary declaration following the styled heading")
    if probe in {2,4,5,7}:
        paragraph = outside + " " + str(probe)
        if group == 3:
            preview = document.gold.pop()
            document.paragraph(paragraph)
            document.gold.append(preview)
        elif group == 5:
            stories = [item for item in document.gold if item.get("part") == "header"]
            document.gold = [item for item in document.gold if item.get("part") != "header"]
            document.paragraph(paragraph)
            document.gold.extend(stories)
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


GROUPS = (1, 2, 3, 4, 5, 6, 8, 9, 11)
RECIPES = {f"WPD-{205 + 8 * group + probe}": build
           for offset in (0, 12) for group in (base + offset for base in GROUPS) for probe in range(8)}
