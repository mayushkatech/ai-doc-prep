"""Checked native Office and WordPerfect specimens for previously untested encodings."""

import itertools
from io import BytesIO
from struct import pack, pack_into, unpack_from

from fieldwork_track import fact
from fixtures import PairedCase, archive


def ods(key, probe, alternate, marker=None):
    from decimal import Decimal
    from xml.etree import ElementTree as ET
    from zipfile import ZipFile

    from next_wave import specimen
    from office_track_sheets import Grid
    from office_track_sheets import ods as template

    grid = Grid()
    name = "Release counts"
    numeric = marker or ("7.25%" if alternate else "12.5%")
    fraction = str(Decimal(numeric.removesuffix("%")) / 100)
    row, col = positions(probe)
    grid.cell(name, row, col, numeric)
    grid.cell(name, row, col + 1, numeric)
    grid.cell(name, row + 1, col, "Following receipt")

    def edit(parts):
        from odf_track import NS
        root = ET.fromstring(parts["content.xml"])
        first = next(node for node in root.iter(f"{{{NS['table']}}}table-cell")
                     if node.findtext(f"{{{NS['text']}}}p") == numeric)
        first.set(f"{{{NS['office']}}}value-type", "percentage")
        first.set(f"{{{NS['office']}}}value", fraction)
        parts["content.xml"] = ET.tostring(root, encoding="utf-8")

    with ZipFile(BytesIO(template(grid, False))) as package:
        files = {name: package.read(name) for name in package.namelist()}
        edit(files)
        data = archive([(name, blob, package.getinfo(name).compress_type) for name, blob in files.items()])
    cases = grid.facts("ODS")
    cases["cells"][0].update(value_type="percentage", cached=fraction)
    cases["cells"][1]["value_type"] = "string"
    return specimen(key, data, "ODS typed percentage alongside its text representation",
                    "Verified ODF XML writer", grid=cases)


def odt(key, probe, alternate, marker="Issued regional permit"):
    from next_wave import specimen
    from odf_track import package, para

    revision = "Approved wording" if not alternate else "Revised wording"
    track = ('<text:tracked-changes><text:changed-region text:id="removed-ledger"><text:deletion>'
             '<office:change-info/><text:p>Withdrawn unsafe route</text:p></text:deletion></text:changed-region>'
             '<text:changed-region text:id="issued-ledger"><text:insertion><office:change-info/></text:insertion>'
             '</text:changed-region></text:tracked-changes>')
    lines = labels(probe)
    visible = marker + " " + revision + " after review"
    recorded = para(marker + ' <text:change text:change-id="removed-ledger"/>'
                    '<text:change-start text:change-id="issued-ledger"/>' + revision
                    + '<text:change-end text:change-id="issued-ledger"/> after review')
    body = track + "".join(para(s) for s in lines[:1]) + recorded + "".join(para(s) for s in lines[1:])
    facts = [fact(lines[0], count=lines.count(lines[0])), fact(visible),
             *[fact(s, count=lines.count(s)) for s in lines[1:]]]
    return specimen(key, package("ODT", body, "", {}), "ODT accepted revision and ordinary prose",
                    "Native OpenDocument track-change markup", facts=facts, shared=[marker],
                    absent=["Withdrawn unsafe route"])


def odp(key, probe, alternate, marker=None):
    from next_wave import specimen
    from odf_track import frame, package, para, textbox

    slides = [marker or labels(probe)[0], "Authoring-only slide label", "Published last slide"]
    hidden = {2}
    if probe == 1:
        slides[1] = "Published penultimate slide"
    elif probe == 2:
        slides[0] = slides[1]
    elif probe == 4:
        slides.insert(2, "Additional hidden checkpoint")
        hidden.add(3)
    elif probe == 6:
        slides = [f"Prelude {i:02}" for i in range(1, 18)] + slides
        hidden = {19}
    elif probe == 7:
        slides.insert(2, "Authoring-only slide label")
    presentation = []
    facts = []
    for index, text in enumerate(slides, 1):
        attrs = ' presentation:visibility="hidden"' if index in hidden and not alternate else ""
        name = f"Section {index}"
        contents = frame(textbox(para(text)))
        if probe == 5 and index == 2:
            contents += "<presentation:notes>" + frame(textbox(para("Hidden author's note"))) + "</presentation:notes>"
        presentation.append(f'<draw:page draw:name="{name}" {attrs}>{contents}</draw:page>')
        facts.append(fact(text, slide=index, slide_name=name))
        if probe == 5 and index == 2:
            facts.append(fact("Hidden author's note", slide=2, part="speaker_notes"))
    return specimen(key, package("ODP", "".join(presentation), "", {}), "Hidden ODP slide retains authored order",
                    "Native OpenDocument presentation", facts=facts)


def msg(key, probe, alternate, marker=None):
    from next_wave import specimen
    from office_track_msg import message

    subject = "Private sender scope"
    body = (marker or labels(probe)[0]) + " holds the final receipt"
    display = "Named intake agent"
    mail_address = "intake@example.invalid"
    recipients = [("Dispatch Centre", "dispatch@example.invalid"), ("Warehouse East", "warehouse@example.invalid")]
    if probe == 1:
        recipients.append(("Warehouse E", "east@example.invalid"))
    elif probe == 2:
        recipients.append(("Warehouse East", "replacement@example.invalid"))
    elif probe == 6:
        recipients.extend((f"Intake {i:02}", f"intake{i:02}@example.invalid") for i in range(3, 22))
    elif probe == 7:
        recipients.append(("Warehouse West", "west@example.invalid"))
    if probe == 4:
        recipients.reverse()
    observed = "; ".join(f"{name} <{address}>" for name, address in recipients)
    data = message(subject, body, recipients=recipients, extra={
        0x0c1a001f: display, 0x0c1f001f: "/O=Company/OU=Delivery/CN=Recipients/CN=Intake",
        0x5d01001f: mail_address,
    }, headers="From: Earlier header <draft@example.invalid>" if probe == 5 else None,
        alternate=alternate, verify=True)
    return specimen(key, data, "Represented MSG sender and independently decoded SMTP recipient rows",
                    "Native verified MAPI properties", shared=[body],
                    facts=[fact(subject, headers={"Subject": subject}),
                           fact(f"From: {display}", label="From"),
                           fact("Recipients: " + observed, headers={"To": observed}), fact(body)],
                    absent=["/O=Company"])


def wpd(key, probe, alternate, marker=None):
    from next_wave import specimen
    from wp_second_producer import controls
    from wp_structure_track import Document, encode

    revision = "Résumé-7" if not alternate else "Résumé-9"
    control = "Plain checkpoint"
    doc = Document()
    opening = marker or labels(probe)[0]
    doc.paragraph(opening)
    # A native paired font-weight control falls between the encoded extended
    # character and ordinary hyphen, explicitly testing the run transition.
    partial = encode(revision[:-2])
    raw = partial + b"\xf2\x0c\xf2" + encode(revision[-2:]) + b"\xf3\x0c\xf3\xcc"
    list(controls(raw))
    doc.add(raw, revision)
    doc.paragraph(control)
    return specimen(key, doc.finish(), "Native WP6 accented characters across a character-run transition",
                    "Independent WordPerfect document-stream writer",
                    facts=[fact(opening, part="body"), fact(revision, part="body"),
                           fact(control, part="body")])


def labels(probe):
    return {0: ["Opening dispatch record"], 1: ["Similar record 048"], 2: ["Repeated registry entry", "Repeated registry entry"],
            3: ["Visible alternate control"], 4: ["Closed entry", "Historian's note"],
            5: ["Approved report", "Earlier draft comparison"], 6: ["Long lead " + "A" * 3900, "Late entry"],
            7: ["Warehouse A", "Warehouse B"]}[probe]


def positions(probe):
    return [(2, 2), (2, 3), (4, 2), (2, 4), (3, 4), (4, 3), (87, 2), (8, 7)][probe]


def xls(key, probe, alternate, marker="filed 47"):
    import olefile
    import xlrd
    import xlwt
    from doc_piece_track import replace_streams
    from next_wave import specimen
    from office_track_sheets import Grid

    sheet_name = "Archive ledger"
    row, col = positions(probe)
    label = str(probe) + "G" * 8218 + " " + marker
    workbook = xlwt.Workbook()
    worksheet = workbook.add_sheet(sheet_name)
    worksheet.write(row - 1, col - 1, label)
    worksheet.write(row, col, 47)
    buf = BytesIO()
    workbook.save(buf)
    data = buf.getvalue()
    with olefile.OleFileIO(BytesIO(data)) as saved:
        stream = saved.openstream("Workbook").read()
    chunks, at = [], 0
    flip = False
    while at + 4 <= len(stream):
        kind, length = unpack_from("<HH", stream, at)
        payload = stream[at + 4:at + 4 + length]
        chunks.append((kind, payload))
        if kind == 0xfc:
            assert payload[10] == 0 and len(payload) > 8200
            flip = True
        elif flip:
            assert kind == 0x3c and payload[0] == 0
            follow = payload[1:].decode("latin-1")
            if not alternate:
                chunks[-1] = (kind, b"\x01" + follow.encode("utf-16-le"))
            break
        at += 4 + length
    assert flip and chunks[-1][0] == 0x3c
    suffix = stream[at + 4 + length:]
    delta = len(chunks[-1][1]) - length
    rebuilt = []
    for kind, payload in chunks:
        if kind == 0x85 and delta:
            payload = pack("<I", unpack_from("<I", payload)[0] + delta) + payload[4:]
        rebuilt.append(pack("<HH", kind, len(payload)) + payload)
    native = replace_streams(data, {"Workbook": b"".join(rebuilt) + suffix})
    read = xlrd.open_workbook(file_contents=native).sheet_by_name(sheet_name)
    assert read.cell_value(row - 1, col - 1) == label
    grid = Grid()
    grid.cell(sheet_name, row, col, label)
    grid.cell(sheet_name, row + 1, col + 1, 47)
    return specimen(key, native, "BIFF8 shared string continuation changes between single-byte and UTF-16",
                    "xlwt, verified BIFF8 record rewrite and independent xlrd reader",
                    grid=grid.facts("XLS"), shared=[marker])


def xlsb(key, probe, alternate, marker=None):
    from legacy_grid_track import binary_records, varint
    from next_wave import specimen
    from office_track_sheets import Grid, legacy_encoder
    from pilot import stable_package

    row, col = positions(probe)
    grid = Grid()
    sheet = "Inventory receipts"
    grid.cell(sheet, row, col, marker or labels(probe)[0])
    grid.cell(sheet, row, col + 26, 47, format="0000")

    def edit(parts):
        name = "xl/worksheets/sheet1.bin"
        out = bytearray()
        inserted = False
        for kind, payload in binary_records(parts[name]):
            if kind == 0 and unpack_from("<I", payload)[0] == row - 1:
                assert not inserted
                blank = pack("<II", col - 2, 0 if alternate else 1)
                out.extend(varint(kind) + varint(len(payload)) + payload)
                out.extend(varint(1) + varint(len(blank)) + blank)
                inserted = True
            else:
                out.extend(varint(kind) + varint(len(payload)) + payload)
        assert inserted
        parts[name] = bytes(out)

    data = stable_package(legacy_encoder(grid, "XLSB", False), edit)
    return specimen(key, data, "BIFF12 styles an empty cell ahead of a distant populated column",
                    "SheetJS workbook with verified BIFF12 blank record", grid=grid.facts("XLSB"))


def ppt(key, probe, alternate, marker="Receipt Final", *, source_override=None, context=None):
    import olefile
    from doc_piece_track import replace_streams
    from markup_track_ppt import b64, encode
    from next_wave import specimen
    from ppt_persist_track import directory_entries, record, updated_directory

    stages = ["Receipt Alpha", "Receipt Bravo", marker]
    original = stages[0]
    other_text = context or "Context area " + str(probe)
    shape = lambda value: "\np\t" + b64(value)
    recipe = "slide" + shape(original) + shape(other_text)
    if probe == 1:
        recipe += shape("Receipt Alphi")
    elif probe == 2:
        recipe += shape(original)
    elif probe == 4:
        recipe += "\nslide" + shape("Following archive slide")
    elif probe == 5:
        recipe += "\nslide" + shape("Receipt Alpha archive")
    elif probe == 6:
        recipe = "slide" + "".join(shape(f"Storage register {i:02}") for i in range(1, 29)) + shape(original) + shape(other_text)
    elif probe == 7:
        recipe += "\nslide" + shape(original)
    data = encode(recipe) if source_override is None else source_override
    with olefile.OleFileIO(BytesIO(data)) as compound:
        stream = bytearray(compound.openstream("PowerPoint Document").read())
        user = bytearray(compound.openstream("Current User").read())
    edit_position = unpack_from("<I", user, 16)[0]
    edit = record(stream, edit_position)
    first = edit_position
    directory_position = unpack_from("<I", edit, 20)[0]
    directory = record(stream, directory_position)
    positions_by_id = directory_entries(directory)
    for former, current in itertools.pairwise(stages):
        replacements = {}
        for kind, encoding in ((4000, "utf-16-le"), (4008, "ascii")):
            before, after = former.encode(encoding), current.encode(encoding)
            tag = pack("<HHI", 0, kind, len(before))
            replacements[tag + before] = tag + after
        changed = {}
        for ident, position in positions_by_id.items():
            native = record(stream, position)
            updated = native
            for previous, replacement in replacements.items():
                updated = updated.replace(previous, replacement)
            if updated != native:
                changed[ident] = len(stream)
                stream.extend(updated)
        assert changed
        tail = updated_directory(directory, edit, changed, edit_position, len(stream), alternate)
        edit_position = len(stream) + len(record(tail, 0))
        stream.extend(tail)
        positions_by_id.update(changed)
    previous_edit = unpack_from("<I", record(stream, edit_position), 16)[0]
    assert previous_edit != first and unpack_from("<I", record(stream, previous_edit), 16)[0] == first
    pack_into("<I", user, 16, edit_position)
    facts = [fact(stages[-1], slide=1, count=2 if probe == 2 else 1), fact(other_text, slide=1)]
    if probe in {1, 4, 5, 7}:
        facts.append(fact({1:"Receipt Alphi", 4:"Following archive slide", 5:"Receipt Alpha archive", 7:stages[-1]}[probe],
                          slide=1 if probe == 1 else 2))
    absent = stages[:-1] if probe != 5 else stages[1:-1]
    return specimen(key, replace_streams(data, {"Current User": user, "PowerPoint Document": stream}),
                    "PPT retains two earlier native persist updates and the final printed label",
                    "Verified HSLF compound storage and multiple native persist updates",
                    facts=facts, shared=[stages[-1]], absent=absent)


def pptx(key, probe, alternate, marker="Approved route"):
    from lxml import etree
    from next_wave import specimen
    from pilot import stable_package
    from pptx import Presentation
    from pptx.util import Inches

    doc = Presentation()
    slide = doc.slides.add_slide(doc.slide_layouts[6])
    boxes = [marker, "Retired preview", "Ordinary panel " + str(probe)]
    for i, value in enumerate(boxes, 1):
        text = slide.shapes.add_textbox(Inches(1), Inches(i), Inches(5), Inches(0.6))
        text.text = value
    out = BytesIO()
    doc.save(out)

    def edit(parts):
        path = "ppt/slides/slide1.xml"
        root = etree.fromstring(parts[path])
        parent = root.find(".//{*}spTree")
        target, fallback, _ = parent.findall("{*}sp")
        ns = "http://schemas.openxmlformats.org/markup-compatibility/2006"
        alts = etree.Element(f"{{{ns}}}AlternateContent",
                             nsmap={"mc": ns, "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main"})
        choice = etree.SubElement(alts, f"{{{ns}}}Choice", Requires="p14")
        choice.append(target)
        etree.SubElement(alts, f"{{{ns}}}Fallback").append(fallback)
        parent.insert(2, alts)
        parts[path] = etree.tostring(root, encoding="UTF-8", pretty_print=alternate)

    return specimen(key, stable_package(out.getvalue(), edit), "PPTX markup compatibility choice with different fallback",
                    "Verified python-pptx native package and markup compatibility records",
                    facts=[fact(boxes[0], slide=1), fact(boxes[2], slide=1)], shared=[boxes[0]], absent=[boxes[1]])


SOURCES = {"MSG": msg, "ODS": ods, "ODP": odp, "ODT": odt, "PPT": ppt, "PPTX": pptx, "WPD": wpd, "XLS": xls, "XLSB": xlsb}
WORKFLOW_LABELS = {"MSG": ("Opening dispatch record", "Last intake record"), "ODS": ("12.5%", "7.25%"),
                   "ODP": ("Opening dispatch record", "Later dispatch record"),
                   "ODT": ("Issued regional permit", "Issued depot permit"), "PPTX": ("Approved route", "Published route"),
                   "WPD": ("Opening dispatch record", "Countersigned dispatch record"),
                   "XLS": ("filed 47", "filed 58"), "XLSB": ("Opening dispatch record", "Later intake record"),
                   "PPT": ("Receipt Final", "Receipt Ended")}


def build(key):
    fmt, number = key.split("-")
    if int(number) >= 301:
        from next_wave_workflows import execute

        return execute(key, int(number) - 301, lambda label: SOURCES[fmt](key, 0, False, label), *WORKFLOW_LABELS[fmt])
    probe = int(number) - 205
    make = SOURCES[fmt]
    first = make(key, probe, False)
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": make(key, probe, True)})
    return first


RECIPES = {f"{fmt}-{n}": build for fmt in SOURCES for n in range(205, 213)}
RECIPES.update({f"{fmt}-{n}": build for fmt in WORKFLOW_LABELS for n in range(301, 309)})
