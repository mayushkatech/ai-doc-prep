"""Source-labelled office documents, worksheets, presentations, and MAPI mail."""

from io import BytesIO
from xml.sax.saxutils import escape

from fieldwork_track import fact
from wave_405_text import VALUES, CLOSING


def word(fmt, group, variant):
    from docx import Document

    from next_wave_office import save_docx
    from office_track_export import desktop_export
    from office_track_word import W

    value = VALUES[variant]
    doc = Document()
    facts, extra = [], {}
    if group == 0:
        doc.add_paragraph(value, "Heading 2")
        facts.append(fact(value, type="heading", level=2))
    elif group == 1:
        block = doc.add_paragraph("Filed ")
        block.add_run(value).bold = True
        block.add_run(" as received.")
        facts.append(fact(f"Filed {value} as received."))
        extra["marked_runs"] = [{"text": value, "marks": ["bold"]}]
    elif group == 2:
        table = doc.add_table(rows=2, cols=2)
        rows = [["Receipt", "Result"], ["00042", value]]
        for cells, labels in zip(table.rows, rows):
            for cell, text in zip(cells.cells, labels):
                cell.text = text
        facts.append(fact(rows=rows))
    elif group == 3:
        doc.sections[0].footer.paragraphs[0].text = value
        footer = {"story_role": "footer"} if fmt == "DOCX" else {"part": "footer"}
        extra["story_facts"] = [fact(value, **footer)]
    else:
        block = doc.add_paragraph()
        block.add_run(value).add_break()
        block.add_run("Refiled")
        facts.append(fact(value + "\nRefiled"))
    doc.add_paragraph(CLOSING)
    facts.append(fact(CLOSING))
    blob = save_docx(doc)
    producer = "python-docx"
    if fmt == "DOC":
        blob = desktop_export(blob, "docx", "doc")
        producer += " and Microsoft Word 97 export"
    assert doc.element.tag == f"{{{W}}}document"
    return blob, ("Level-two heading before prose", "Bold interior run", "Text-owned table coordinates",
                  "Footer story separate from body", "Manual break inside a body paragraph")[group], producer, {
        "facts": facts, **extra}


def odt(fmt, group, variant):
    from odf_track import cell, grid, package, para

    value = VALUES[variant]
    safe = escape(value)
    sections = [
        ('<text:h text:outline-level="3">' + safe + "</text:h>", fact(value, level=3), ""),
        (para(f'File <text:span text:style-name="Emphasis">{safe}</text:span> now'),
         fact(f"File {value} now"), ""),
        (grid(cell("00042") + cell(safe), "Intake"), fact(rows=[["00042", value]]), ""),
        ("", None, f"<style:footer>{para(safe)}</style:footer>"),
        (para(f"{safe}<text:line-break/>Refiled"), fact(value + "\nRefiled"), ""),
    ]
    body, expected, master = sections[group]
    facts = [expected] if expected else []
    facts.append(fact(CLOSING))
    if master:
        facts.append(fact(value, part="footer", page_style="Standard"))
    extra = {"marked_runs": [{"text": value, "marks": ["bold"]}]} if group == 1 else {}
    return package("ODT", body + para(CLOSING), master, {}), (
        "Explicit OpenDocument outline depth", "Named character style inside text", "OpenDocument table cell ownership",
        "Master footer ownership", "OpenDocument soft line break"
    )[group], "Authored OpenDocument text package", {"facts": facts, **extra}


def sheet(fmt, group, variant):
    from datetime import date

    from openpyxl.utils import get_column_letter

    from office_track_sheets import Grid, legacy_encoder, ods, xlsx

    value = VALUES[variant]
    title = ["Intake", "Récépissé", "受付", "Storage & audit", "Plate 00042"][variant]
    row, col = [(2, 3), (5, 8), (19, 28), (59, 53), (97, 127)][variant]
    book = Grid()
    book.cell(title, 1, 1, "Receipt type")
    if group == 0:
        book.cell(title, row, col, value)
        book.cell(title, row + 1, 1, CLOSING)
    elif group == 1:
        book.cell(title, row, col, "00042")
        book.cell(title, row, col + 1, 42)
        book.cell(title, row + 1, col, value)
    elif group == 2:
        book.cell(title, row, col, value)
        book.cell("Following", row, col, value)
        book.cell("Following", row + 1, col, CLOSING)
    elif group == 3:
        book.cell(title, row, col, value)
        book.cell(title, row, col + 1, 0)
        book.cell(title, row, col + 3, -variant - 1)
    else:
        book.cell(title, row, col, value)
        if fmt in {"XLSX", "ODS"}:
            book.cell(title, row, col + 1, date(2024, 7, variant + 1))
            book.cell(title, row, col + 2, f"2024-07-0{variant + 1}")
        else:
            book.cell(title, row, col + 1, "0.00")
            book.cell(title, row, col + 2, 0)
    alternate = bool(variant % 2)
    if fmt == "XLSX":
        data = xlsx(book, alternate)
        producer = "XlsxWriter" if alternate else "openpyxl"
    elif fmt == "ODS":
        data = ods(book, alternate)
        producer = "Native ODS XML with odfpy round trip" if alternate else "Native ODS XML"
    else:
        data = legacy_encoder(book, fmt, alternate)
        producer = "xlwt" if fmt == "XLS" and alternate else "SheetJS"
    grid = book.facts(fmt)
    if group == 1:
        address = get_column_letter(col) + str(row)
        assert any(cell["cell"] == address and cell["value"] == "00042" for cell in grid["cells"])
    return data, ("Sparse leading and trailing columns", "Same digits as text and number",
                  "Repeated value on distinct sheets", "Sparse zero versus an absent cell",
                  "Typed and literal neighboring values")[group], producer, {"grid": grid}


def presentation(fmt, group, variant):
    from markup_track_ppt import b64, encode
    from odf_track import cell, frame, grid, package, para, textbox

    value = VALUES[variant]
    safe = escape(value)
    labels = {"slide": 1}
    facts = []
    title = "Posted inventory"
    if fmt == "PPT":
        rows = ["slide"]
        command = ["title", "group", "table", "bullet", "p"][group]
        payload = [value, value + "\nControl inside group", "00042\t" + value, value, value][group]
        rows.append(command + "\t" + b64(payload))
        if group == 4:
            rows.extend(["slide", "p\t" + b64(CLOSING), "reorder"])
        else:
            rows.extend(["slide", "p\t" + b64(CLOSING)])
        data, producer = encode("\n".join(rows)), "Apache POI HSLF"
    elif fmt == "ODP":
        labels["slide_name"] = title
        body = [
            frame(textbox(f'<text:h text:outline-level="2">{safe}</text:h>')),
            f"<draw:g>{frame(textbox(para(safe)))}{frame(textbox(para('Control inside group')))}</draw:g>",
            grid(cell("00042") + cell(safe), "Slide registry"),
            "<presentation:notes>" + frame(textbox(para(safe))) + "</presentation:notes>",
            frame(textbox(para(safe))),
        ][group]
        opening = f'<draw:page draw:name="{title}">{body}</draw:page>'
        ending = f'<draw:page draw:name="Following">{frame(textbox(para(CLOSING)))}</draw:page>'
        data = package("ODP", ending + opening if group == 4 else opening + ending, "", {})
        producer = "Authored OpenDocument presentation"
    else:
        from pptx import Presentation
        from pptx.util import Inches
        from pilot import stable_package

        deck = Presentation()
        blank = deck.slide_layouts[6]
        slide = deck.slides.add_slide(blank)
        following = deck.slides.add_slide(blank)

        def box(shapes, text, top=1):
            shape = shapes.add_textbox(Inches(1), Inches(top), Inches(7), Inches(1))
            shape.text = text
            return shape

        if group == 0:
            box(slide.shapes, value).text_frame.paragraphs[0].runs[0].font.bold = True
        elif group == 1:
            shapes = slide.shapes.add_group_shape().shapes
            box(shapes, value)
            box(shapes, "Control inside group", 2)
        elif group == 2:
            table = slide.shapes.add_table(1, 2, Inches(1), Inches(1), Inches(7), Inches(1)).table
            table.cell(0, 0).text, table.cell(0, 1).text = "00042", value
        elif group == 3:
            slide.notes_slide.notes_text_frame.text = value
        else:
            box(slide.shapes, value)
            slide_ids = deck.slides._sldIdLst
            slide_ids.insert(0, slide_ids[-1])
        box(following.shapes, CLOSING)
        buffer = BytesIO()
        deck.save(buffer)
        data, producer = stable_package(buffer.getvalue()), "python-pptx"
    if group == 4:
        labels["slide"] = 2
        facts.append(fact(CLOSING, slide=1))
    if group == 2:
        facts.append(fact(rows=[["00042", value]], **labels))
    else:
        fields = dict(labels)
        if group == 3 and fmt != "PPT":
            fields["type"] = "speaker_notes"
        facts.append(fact(value, **fields))
    if group == 1:
        facts.append(fact("Control inside group", **labels))
    if group != 4:
        facts.append(fact(CLOSING, slide=2))
    return data, ("First slide distinguishes its label from the following slide", "Grouped text boxes",
                  "Native slide table cells", "Dedicated slide text role", "Slide order differs from construction")[group], producer, {
        "facts": facts}


def msg(fmt, group, variant):
    from office_track_msg import message

    value = VALUES[variant]
    subject = f"Official receipt ledger {variant}"
    body = "Please file " + value
    options = {}
    facts = [fact(subject, type="heading", headers={"Subject": subject})]
    extra = {}
    if group == 0:
        options["recipients"] = [(value, "records@example.invalid"), ("Controlling office", "audit@example.invalid")]
        facts.append(fact(f"Recipients: {value} <records@example.invalid>; Controlling office <audit@example.invalid>", contains=True))
    elif group == 1:
        options["html"] = f"<p><b>{escape(value)}</b></p>"
        options["alternate"] = variant == 2
        body = "Plain fallback receipt"
        extra = {"marked_runs": [{"text": value, "marks": ["bold"]}], "absent": [body]}
    elif group == 2:
        options["attachments"] = [(f"Route {variant} é.txt", value.encode()), ("close.txt", CLOSING.encode())]
        options["reverse_storage"] = True
    elif group == 3:
        options["embedded"] = [("forward.msg", "Forwarded receipt ledger", CLOSING)]
    else:
        body += "\r\n\r\n> Earlier file review"
    facts.append(fact(value if group == 1 else "Please file " + value, contains=group == 4))
    if group == 2:
        facts.extend([fact(value, source_path=[f"Route {variant} é.txt"]), fact(CLOSING, source_path=["close.txt"])])
    elif group == 3:
        facts.append(fact(CLOSING, source_path=["forward.msg"]))
    elif group == 4:
        facts.append(fact("> Earlier file review", type="quoted_reply"))
    writer = "Apache POI MAPI writer" if options.get("alternate") else "Native MAPI writer"
    return message(subject, body, verify=True, **options), (
        "Ordered SMTP recipient ownership", "HTML body formatting preference", "Attachment order independent of storage",
        "Embedded MAPI message ownership", "Quoted content after the current message"
    )[group], f"{writer} verified with olefile", {"facts": facts, **extra}


def wpd(fmt, group, variant):
    from wp_structure_track import Document

    value = ("Signed release", "Café receipt", "Return ½ share", "Return & review", "Zone 00042")[variant]
    document = Document()
    if group == 0:
        document.heading(value, variant + 1)
    elif group == 1:
        document.table(["00042", value])
    elif group == 2:
        document.header(value)
    elif group == 3:
        document.note("Approved", " in writing", value)
    else:
        document.list_items(value)
    document.paragraph(CLOSING)
    ordered = sorted(document.gold, key=lambda entry: entry.get("part") in {"header", "footnote"})
    facts = [fact(entry["text"] or None, **{k: v for k, v in entry.items() if k != "text"})
             for entry in ordered]
    return document.finish(), ("WP6 native heading level", "WP6 native table values", "Packet-backed page header",
                                "Packet-backed note in a paragraph", "Numbered WP6 list objects")[group], (
        "Native WP6 fixture writer"), {"facts": facts}


BUILDERS = {"DOC": word, "DOCX": word, "ODT": odt, "ODS": sheet, "XLS": sheet, "XLSB": sheet, "XLSX": sheet,
            "ODP": presentation, "PPT": presentation, "PPTX": presentation, "MSG": msg, "WPD": wpd}
