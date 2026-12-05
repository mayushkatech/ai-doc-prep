"""Separately composed WordPerfect field memos and release forms."""

from struct import pack

from fieldwork_track import fact
from wp_second_producer import controls, packet
from wp_structure_track import Document, encode, function, word


def build(key):
    from next_wave import specimen

    number = int(key[-3:])
    doc = Document()
    absent = []
    if number == 397:
        plain = "Entry café-check cleared"
        decorated = (encode("Entry caf") + b"\xf2\x08\xf2" + encode("é")
                     + b"\xf3\x08\xf3" + encode("-check cleared"))
        doc.add(decorated + b"\xcc", plain)
    elif number == 398:
        doc.add(encode("North time") + b"\x82" + encode("keeper 031") + b"\xcc", "North timekeeper 031")
        doc.paragraph("South time-keeper 032")
    elif number == 399:
        for owner, stamp in [("Counter A", "2026-03-19"), ("Counter B", "2026-03-29")]:
            tab = function(0xe0, 0)
            doc.add(encode(owner + " Filed") + tab + encode(stamp) + b"\xcc", owner + " Filed " + stamp)
    elif number == 400:
        doc.header("Approved street directory", 0)
        selected = doc.gold.pop()
        doc.body.extend(function(0xd1, 2, b"\x04"))
        doc.paragraph("Cover release 39")
        doc.body.extend(b"\xc7")
        doc.paragraph("Published release 40")
        doc.gold.append(selected)
        retired = encode("Retired directory") + b"\xcc"
        doc.packet(8, pack("<HII", 1, 10, len(retired)) + retired)
        absent.append("Retired directory")
    elif number == 401:
        doc.paragraph("Stage one delivery")
        doc.paragraph("Stage two delivery")
        doc.add(encode("Final section") + function(0xe0, 2) + encode("Cleared ... 049") + b"\xcc",
                "Final section Cleared ... 049")
        doc.paragraph("Receiver countersign")
    elif number == 402:
        for owner, value in [("Locker", "031"), ("Depot", "034")]:
            cached = function(0xda, 4, flags=3) + encode(value) + function(0xda, 5, flags=3)
            doc.add(encode(owner + " Entry ") + cached + b"\xcc", owner + " Entry " + value)
    elif number == 403:
        # Graphics Rule has a different native function from a template-backed box.
        border = bytes.fromhex("00 00 19 00 04 00 00 00 00 00 11 00 00 10 00 01 0b 00 00 10 00 10 00 00 00 00 64 00 00")
        line = doc.packet(0x42, border)
        count = doc.packet(0x45, word(0))
        position = bytes.fromhex("00 0d b0 04 01 02 b0 04 10 00 78 1e 00 00 00 00")
        rendering = bytes.fromhex("00 00 00 64 00")
        doc.paragraph("Release ledger above the rule")
        doc.body.extend(function(0xdf, 3, bytes(14) + word(len(position)) + position
                                 + word(len(rendering)) + rendering, refs=(line,count)))
        doc.paragraph("Caption: archival seal 051")
        doc.paragraph("Closing inventory below the rule")
    else:
        doc.note("Inline record 083", " released", "Independent witness record 089")
        note = doc.gold.pop()
        for text in ("Standard 001", "Standard 002", "Standard 003"):
            doc.story(text)
        existing = function(0xdd, 10, word(0) + b"\x44", refs=(4,), flags=3)
        style = doc.packet(0x30, packet(doc.original, existing, typ=0x30))
        title = function(0xdd, 10, word(0) + b"\x44", refs=(style,), flags=3)
        doc.add(title + encode("First release heading") + function(0xdd, 11, flags=3) + b"\xcc",
                "First release heading", type="heading", level=1)
        doc.gold.insert(0, doc.gold.pop())
        doc.gold.append(note)
        start = doc.body.index(title)
        doc.body[:] = doc.body[start:] + doc.body[:start]

    list(controls(doc.body))
    result = specimen(key, doc.finish(), "Independent dispatch memo or release form",
                      "Separately composed WordPerfect field records using the documented native packet layout",
                      facts=[fact(**item) for item in doc.gold], absent=absent)
    if number == 402:
        from next_wave_workflows import bundle

        return bundle(key, [("confirmed.wpd", result)], recover=True)
    return result


RECIPES = {f"WPD-{number}": build for number in range(397, 405)}
