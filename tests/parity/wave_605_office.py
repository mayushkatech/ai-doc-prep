"""Office receipts, audit workbooks and annotated handoff documents."""

from datetime import date
from io import BytesIO
from zipfile import ZipFile
from xml.sax.saxutils import escape

from fieldwork_track import fact
from pilot import stable_package
from wave_605_text import END, LABELS


def word(fmt, feature, variant):
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.oxml import parse_xml
    from doc_story_track import field, notes_package
    from next_wave_office import save_docx
    from office_track_export import desktop_export
    from office_track_word import W
    from pilot import word_element

    value = LABELS[variant]
    doc = Document()
    body, side, marks, notes = [], [], [], {}
    if feature == 0:
        cells = doc.add_table(rows=2, cols=3)
        rows = [["Receipt", "Location", "Approval"], [value, "", "000042"]]
        for row, values in zip(cells.rows, rows):
            for cell, text in zip(row.cells, values):
                cell.text = text
        body.append(fact(rows=rows))
    elif feature == 1:
        para = doc.add_paragraph("Received ")
        field(para, ' MERGEFIELD InternalRecipient ', value)
        para.add_run(" at dispatch.")
        body.append(fact(f"Received {value} at dispatch."))
    elif feature == 2:
        doc.add_heading("Shipping register", level=1)
        doc.add_heading(value, level=3)
        body.extend([fact("Shipping register", type="heading", level=1), fact(value, type="heading", level=3)])
    elif feature == 3:
        block = doc.add_paragraph(value + " units")
        block.add_run("2").font.superscript = True
        body.append(fact(value + " units2"))
        marks.append({"text": "2", "marks": ["superscript"]})
    elif feature == 4:
        block = doc.add_paragraph("Archive copy ")
        block.add_run(value).font.strike = True
        block.add_run(" superseded")
        body.append(fact("Archive copy " + value + " superseded"))
        marks.append({"text": value, "marks": ["strikethrough"]})
    elif feature == 5:
        doc.sections[0].footer.paragraphs[0].text = "Dispatch " + value
        doc.add_paragraph("First signed handoff")
        second = doc.add_section(WD_SECTION.NEW_PAGE)
        second.footer.is_linked_to_previous = False
        second.footer.paragraphs[0].text = "Archive " + value
        role = {"story_role": "footer"} if fmt == "DOCX" else {"part": "footer"}
        side.extend([fact("Dispatch " + value, **role), fact("Archive " + value, **role)])
        body.append(fact("First signed handoff"))
    elif feature == 6:
        block = doc.add_paragraph("Witness " + value)
        block.add_run()._r.append(word_element("footnoteReference", id="4"))
        notes = {"footnote": [(4, "Registry note " + value)]}
        body.append(fact("Witness " + value, contains=True))
        side.append(fact("Registry note " + value, part="word/footnotes.xml" if fmt == "DOCX" else "footnote"))
    elif feature == 7:
        block = doc.add_paragraph("In the register")
        shape = parse_xml(f'<w:pict xmlns:w="{W}" xmlns:v="urn:schemas-microsoft-com:vml"><v:rect id="Receipt" '
                          'style="position:absolute;margin-left:80pt;margin-top:60pt;width:200pt;height:40pt">'
                          f'<v:textbox><w:txbxContent><w:p><w:r><w:t>{escape(value)}</w:t></w:r></w:p>'
                          '</w:txbxContent></v:textbox></v:rect></w:pict>')
        block.add_run()._r.append(shape)
        body.extend([fact("In the register", contains=True), fact(value, contains=True, same_element=True)])
    elif feature == 8:
        doc.add_paragraph(value + "\t000042\tReleased")
        body.append(fact(value + "\t000042\tReleased"))
    else:
        block = doc.add_paragraph()
        block.add_run(value).italic = True
        block.add_run(" accepted and sealed")
        body.append(fact(value + " accepted and sealed"))
        marks.append({"text": value, "marks": ["italic"]})
    doc.add_paragraph(END)
    body.append(fact(END))
    data = save_docx(doc)
    if notes:
        data = stable_package(data, lambda parts: notes_package(parts, notes))
    if fmt == "DOC":
        data = desktop_export(data, "docx", "doc")
    return data, ("Blank interior approval cell", "Merge field cache and literal suffix", "Skipped heading depth",
                  "Receipt unit superscript", "Struck text with plain neighboring runs", "Section-specific footers",
                  "Footnote attached to a printed witness", "Body-owned text box", "Tabs between identifiers",
                  "Italic handoff and plain suffix")[feature], (
        "python-docx and Word 97 export" if fmt == "DOC" else "python-docx and labelled XML"), {
        "facts": body, "story_facts": side, "marked_runs": marks, "absent": ["InternalRecipient"]}


def odt(fmt, feature, variant):
    from odf_track import cell, grid, package, para

    value = LABELS[variant]
    v = escape(value)
    marks, master = [], ""
    labels = [fact(value)]
    if feature == 0:
        source = grid(cell(v) + cell("") + cell("000042"), "Approval")
        labels = [fact(rows=[[value, "", "000042"]])]
    elif feature == 1:
        source = para(f'<text:span text:style-name="Emphasis">{v}</text:span> verified by dispatch')
        labels = [fact(value + " verified by dispatch")]
        marks = [{"text": value, "marks": ["bold"]}]
    elif feature == 2:
        source = f'<text:h text:outline-level="2">{v}</text:h><text:h text:outline-level="4">Receiving summary</text:h>'
        labels = [fact(value, level=2), fact("Receiving summary", level=4)]
    elif feature == 3:
        source = para(f'{v}<text:a xlink:href="#issue"> release record</text:a>')
        labels = [fact(value + " release record")]
        marks = [{"text": " release record", "href": "#issue"}]
    elif feature == 4:
        source = para(f'{v}<text:s text:c="3"/>checked<text:tab/>42')
        labels = [fact(value + "   checked\t42")]
    elif feature == 5:
        source = para("Received at registry")
        labels = [fact("Received at registry")]
        master = f'<style:header>{para(v)}</style:header><style:footer>{para("Completion notice")}</style:footer>'
    elif feature == 6:
        source = para(f'{v}<text:note text:id="witness" text:note-class="footnote">'
                      f'<text:note-citation>1</text:note-citation><text:note-body>{para("Verifier record")}</text:note-body>'
                      '</text:note>')
        labels = [fact(value, footnote_ids=["witness"]), fact("Verifier record", note_id="witness", citation="1")]
    elif feature == 7:
        source = (f'<text:list text:style-name="Ordinal"><text:list-item text:start-value="{variant + 3}">{para(v)}'
                  f'</text:list-item><text:list-item>{para("Confirmed at depot")}</text:list-item></text:list>')
        labels = [fact(value, list_ordinal=variant + 3), fact("Confirmed at depot", list_ordinal=variant + 4)]
    elif feature == 8:
        source = grid(cell(v, 'table:number-columns-repeated="2"') + cell("Signed"), "Approval")
        labels = [fact(rows=[[value, value, "Signed"]])]
    else:
        source = para(f'{v}<text:line-break/>reviewed after posting')
        labels = [fact(value + "\nreviewed after posting")]
    labels.append(fact(END))
    if master:
        labels.extend([fact(value, part="header"), fact("Completion notice", part="footer")])
    return package(fmt, source + para(END), master, {}), (
        "Blank middle table cell", "Named style followed by ordinary text", "Skipped outline depth",
        "Local link inside a paragraph", "Significant spaces and tabs", "Separate master-page stories",
        "Footnote citation and owner", "Restarted list ordinal", "Repeated table cell data", "Manual line break"
    )[feature], "Authored native OpenDocument text", {"facts": labels, "marked_runs": marks}


def sheet(fmt, feature, variant):
    from openpyxl.utils import get_column_letter
    from office_track_sheets import Grid, legacy_encoder, ods, xlsx

    value = LABELS[variant]
    title = ["Receipts", "Échéance", "受付", "Warehouse & QA", "Closeout 42"][variant]
    row, col = [(4, 3), (7, 9), (31, 22), (107, 32), (211, 98)][variant]
    book = Grid()
    book.cell(title, 1, 1, "Dispatch audit ledger")
    book.cell(title, row, col, value)
    extra = {}
    if feature == 0:
        book.cell(title, row, col + 4, "0042")
        book.cell(title, row + 2, 2, "Moved to following shift")
    elif feature == 1:
        book.cell(title, row, col + 1, "001700")
        book.cell(title, row, col + 2, 1700)
    elif feature == 2:
        book.cell(title, row, col + 1, 0)
        book.cell(title, row, col + 4, -42 - variant)
    elif feature == 3:
        start, end = get_column_letter(col), get_column_letter(col + 2)
        book.merges[title] = [f"{start}{row}:{end}{row}"]
        book.cell(title, row, col + 4, "Separate source cell")
    elif feature == 4:
        book.cell("Previous period", row, col, value)
        book.cell("Prior quarter", row + 1, 1, END)
    elif feature == 5:
        book.cell(title, row, col + 1, f"{value}\nDelivery window")
        book.cell(title, row + 1, col + 1, f"{value} Delivery window")
    elif feature == 6:
        book.cell(title, row, col + 1, 47 + variant, display=f"Closed {47 + variant} cases", format='"Closed "0" cases"')
    elif feature == 7:
        book.cell(title, row, col + 1, date(2025, 11, variant + 7))
        book.cell(title, row, col + 2, f"2025-11-{variant + 7:02d}")
    elif feature == 8:
        book.cell(title, row, col + 1, value)
        book.cell(title, row + 1, col, "Rev 2")
    else:
        book.cell(title, row, col + 1, "  " + value + "  ")
        book.cell(title, row, col + 2, value + "\u00a0")
    if fmt == "ODS":
        data, producer = ods(book, bool(variant % 2)), "Native ODS cell and repeat markup"
    elif fmt == "XLSX":
        data, producer = xlsx(book, variant % 2 == 0), "XlsxWriter or openpyxl as specified by fixture variant"
    else:
        data = legacy_encoder(book, fmt, fmt == "XLS" or variant % 2 == 0)
        producer = "xlwt" if fmt == "XLS" else "SheetJS"
    gold = book.facts(fmt)
    if fmt == "XLSB" and feature == 7:
        from openpyxl.utils.datetime import to_excel
        serial = str(int(to_excel(date(2025, 11, variant + 7))))
        # The writer retains the date style in the native BIFF12 package.
        extra["cell_has"] = {"sheet": title, "cell": f"{get_column_letter(col + 1)}{row}", "raw_value": serial}
    return data, ("Sparse row and later shift", "Literal identifier beside a numeric value",
                  "Zero and negative amount separated by missing cells", "Merged inspection band",
                  "Same coordinate under different worksheet owners", "Line break inside one cell",
                  "Custom numeric style alongside its original value", "Calendar date versus string lookalike",
                  "Repeated strings tracked by coordinate", "Significant worksheet padding")[feature], producer, {
        "grid": gold, **extra}


def deck(fmt, feature, variant):
    from markup_track_ppt import b64, encode
    from odf_track import cell, frame, grid, package, para, textbox

    value = LABELS[variant]
    v = escape(value)
    note = "Signed by the receiving clerk"
    adjacent = "Following dispatch slide"
    name = f"Receiving area {variant + 1}"
    text = value
    marks = []
    facts = []
    if fmt == "PPT":
        recipe = ["slide"]
        command, native = [
            ("title", value), ("group", value + "\n" + note), ("table", value + "\t\t0042"),
            ("p", value), ("bullet", value), ("p", value), ("p", value),
            ("table", "0042\t" + value), ("title", value), ("p", value),
        ][feature]
        if feature == 5:
            recipe.append("alternate")
        recipe.append(command + "\t" + b64(native))
        if feature == 4:
            recipe.append("bullet\t" + b64("Supervisor confirmation"))
        elif feature == 6:
            recipe.append("p\t" + b64(note))
        elif feature == 8:
            recipe.append("p\t" + b64("Published after review"))
        recipe.append("slide")
        if feature == 9:
            recipe.append("p\t" + b64(value))
        recipe.append("p\t" + b64(adjacent))
        if feature == 3:
            recipe.append("reorder")
        data, producer = encode("\n".join(recipe)), "Apache POI HSLF"
    elif fmt == "ODP":
        make_box = lambda text: frame(textbox(para(text)))
        contents = [
            frame(textbox(para(v)), extra='presentation:class="title"'),
            "<draw:g>" + make_box(v) + make_box(note) + "</draw:g>",
            grid(cell(v) + cell("") + cell("0042"), "Gate checks"),
            make_box(v),
            frame(textbox(f'<text:list text:style-name="Ordinal"><text:list-item>{para(v)}</text:list-item>'
                          f'<text:list-item>{para("Supervisor confirmation")}</text:list-item></text:list>')),
            make_box(f'<text:span text:style-name="Emphasis">{v}</text:span>'),
            make_box(v) + f"<presentation:notes>{make_box(note)}</presentation:notes>",
            grid(cell("0042") + cell(v), "Posting"),
            make_box(v),
            make_box(v),
        ][feature]
        flags = ' presentation:visibility="hidden"' if feature == 8 else ""
        opened = f'<draw:page draw:name="{name}"{flags}>{contents}</draw:page>'
        closed = f'<draw:page draw:name="Following">{make_box(adjacent)}</draw:page>'
        if feature == 9:
            closed = f'<draw:page draw:name="Following">{make_box(v)}{make_box(adjacent)}</draw:page>'
        data = package(fmt, closed + opened if feature == 3 else opened + closed, "", {})
        producer = "Authored native OpenDocument slides"
    else:
        from pptx import Presentation
        from pptx.oxml import parse_xml
        from pptx.util import Inches

        slides = Presentation()
        first = slides.slides.add_slide(slides.slide_layouts[5 if feature == 0 else 6])
        later = slides.slides.add_slide(slides.slide_layouts[6])

        def box(shapes, value, top):
            obj = shapes.add_textbox(Inches(1), Inches(top), Inches(6), Inches(.6))
            obj.text = value
            return obj.text_frame.paragraphs[0].runs[0]

        if feature == 0:
            first.shapes.title.text = value
        elif feature in {2, 7}:
            values = [value, "", "0042"] if feature == 2 else ["0042", value]
            table = first.shapes.add_table(1, len(values), Inches(1), Inches(1), Inches(6), Inches(.7)).table
            for i, val in enumerate(values):
                table.cell(0, i).text = val
        elif feature == 4:
            frame_text = first.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2)).text_frame
            for paragraph, item in zip((frame_text.paragraphs[0], frame_text.add_paragraph()),
                                       (value, "Supervisor confirmation")):
                paragraph.text = item
                bullet = parse_xml('<a:buChar xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" char="•"/>')
                paragraph._p.get_or_add_pPr().append(bullet)
        else:
            shapes = first.shapes.add_group_shape().shapes if feature == 1 else first.shapes
            run = box(shapes, value, 1)
            if feature == 1:
                box(shapes, note, 2)
            elif feature == 5:
                run.font.bold = True
            elif feature == 6:
                first.notes_slide.notes_text_frame.text = note
            elif feature == 8:
                first._element.set("show", "0")
        if feature == 9:
            box(later.shapes, value, 1)
        box(later.shapes, adjacent, 2)
        if feature == 3:
            ids = slides.slides._sldIdLst
            ids.insert(0, ids[-1])
        out = BytesIO()
        slides.save(out)
        data, producer = stable_package(out.getvalue()), "python-pptx"
    slide = 2 if feature == 3 else 1
    fields = {"slide": slide, **({"slide_name": name} if fmt == "ODP" else {})}
    if feature == 3:
        facts.append(fact(adjacent, slide=1))
    if feature in {2, 7}:
        rows = [[value, "", "0042"]] if feature == 2 else [["0042", value]]
        facts.append(fact(rows=rows, **fields))
    else:
        facts.append(fact(text, contains=feature == 4 and fmt == "PPTX", **fields))
    if feature == 1 or feature == 6:
        role = {"type": "speaker_notes"} if feature == 6 and fmt != "PPT" else {}
        facts.append(fact(note, **fields, **role))
    if feature == 5 and fmt != "PPT":
        marks.append({"text": value, "marks": ["bold"]})
    if feature == 4:
        facts.append(fact("Supervisor confirmation", contains=fmt == "PPTX", same_element=fmt == "PPTX", **fields))
    if feature == 8 and fmt == "PPT":
        facts.append(fact("Published after review", **fields))
    if feature == 9:
        facts.append(fact(value, slide=2))
    if feature != 3:
        facts.append(fact(adjacent, slide=2))
    return data, ("Opening slide and following context", "Two labels under a group owner", "Blank center slide cell",
                  "Slide sequence after reorder", "Separate approval text and following slide", "Marked emphasized text",
                  "Speaker notes or companion text", "Literal identifier in native table", "Authoring-hidden slide",
                  "Repeated recorded text on a distinct slide")[feature], producer, {"facts": facts, "marked_runs": marks}


def msg(fmt, feature, variant):
    from office_track_msg import message

    value = LABELS[variant]
    subject = f"Registry handoff {variant + 1}"
    body = value
    labels = [fact(subject, headers={"Subject": subject}), fact(value)]
    options, extra = {}, {}
    if feature == 0:
        options["recipients"] = [(value, "registry@example.invalid"), ("Dispatch", "dispatch@example.invalid")]
        labels.insert(1, fact(f"Recipients: {value} <registry@example.invalid>; Dispatch <dispatch@example.invalid>", label="Recipients"))
    elif feature == 1:
        options["html"] = f"<p><i>{escape(value)}</i></p>"
        options["alternate"] = variant == 2
        body = "Superseded alternative"
        extra = {"absent": [body], "marked_runs": [{"text": value, "marks": ["italic"]}]}
    elif feature == 2:
        body = value + "\r\n\r\n> Prior sender: checked"
        labels.append(fact("> Prior sender: checked", type="quoted_reply"))
    elif feature == 3:
        filename = f"Journée d'audit {variant + 1}.txt"
        options["attachments"] = [(filename, END.encode())]
        labels.append(fact(END, source_path=[filename]))
    elif feature == 4:
        options["embedded"] = [("earlier.msg", "Previous registry", END)]
        labels.append(fact(END, source_path=["earlier.msg"]))
    elif feature == 5:
        options["attachments"] = [("withdrawn.txt", b""), ("signed.txt", END.encode())]
        labels.append(fact(END, source_path=["signed.txt"]))
        extra = {"status": "partial", "warning": "withdrawn.txt (empty)"}
    elif feature == 6:
        body = value + "\r\n\r\n" + END
        labels.append(fact(END))
    elif feature == 7:
        options["attachments"] = [("receipt.txt", END.encode()), ("audit.txt", value.encode())]
        options["reverse_storage"] = True
        labels += [fact(END, source_path=["receipt.txt"]), fact(value, source_path=["audit.txt"])]
        labels[1] = fact(value, part="body")
    elif feature == 8:
        options["attachments"] = [("summary.csv", b"Ref,Qty\r\n0042,2\r\n")]
        labels.append(fact(rows=[["Ref", "Qty"], ["0042", "2"]], source_path=["summary.csv"]))
    else:
        options["headers"] = "From: Old route <obsolete@example.invalid>\r\nSubject: Superseded dispatch\r\n"
        extra = {"absent": ["Superseded dispatch", "obsolete@example.invalid"]}
    return message(subject, body, verify=True, **options), (
        "Native recipient rows and their order", "Preferred HTML with direct markup", "Quoted reply after current message",
        "Unicode long attachment name", "Embedded Outlook message", "A missing attachment and a surviving receipt",
        "Paragraphs separated by Outlook line endings", "Storage directory differs from MAPI attachment order",
        "Nested delimited sheet", "Authoritative MAPI properties and neighboring transport header"
    )[feature], "Native MAPI files verified with olefile", {"facts": labels, **extra}


def wpd(fmt, feature, variant):
    from wp_structure_track import Document

    value = ("Lot 0042", "Café 0527", "Half ½ volume", "Stock & QA", "Prior 00042")[variant]
    file = Document()
    file.paragraph("Registered delivery")
    if feature == 0:
        file.heading(value, variant + 1)
    elif feature == 1:
        file.table([value, "0042", ""])
    elif feature == 2:
        file.header("Registry " + value)
    elif feature == 3:
        file.note(value, " accepted at depot", "Source witness")
    elif feature == 4:
        file.list_items(value)
    elif feature == 5:
        file.paragraph(value + " – signed on receipt")
    elif feature == 6:
        file.table([value + "\nconfirmed", "000042"])
    elif feature == 7:
        file.header("Closed " + value, sub=2)
    elif feature == 8:
        file.heading(value, 3)
        file.table(["Previous", value])
    else:
        file.paragraph(value)
        file.paragraph("Transferred " + value)
    file.paragraph(END)
    entries = sorted(file.gold, key=lambda entry: entry.get("part") in {"header", "footer", "footnote"})
    labels = [fact(entry["text"] or None, **{k: v for k, v in entry.items() if k != "text"}) for entry in entries]
    return file.finish(), ("Outline level after opening prose", "Empty last table cell", "Master header stored in a packet",
        "Packet-backed witness note", "Explicit numbered entries", "Native punctuation character set",
        "Multiple paragraphs in a table cell", "Footer stored in a packet", "Heading followed by a table with the same label",
        "Two related paragraphs around a stable boundary")[feature], "Native WordPerfect 6 source controls", {"facts": labels}


BUILDERS = {"DOC": word, "DOCX": word, "ODT": odt, "ODS": sheet, "XLS": sheet, "XLSB": sheet, "XLSX": sheet,
            "ODP": deck, "PPT": deck, "PPTX": deck, "MSG": msg, "WPD": wpd}
