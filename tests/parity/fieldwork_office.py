"""Office fixtures built with native binary and XML producers."""

from io import BytesIO

from fieldwork_track import fact, specimen


def build_office(key, fmt, index):
    if fmt in {"ODS", "XLS", "XLSB", "XLSX"}:
        return spreadsheet(key, fmt, index)
    return {
        "DOC": legacy_word, "DOCX": word, "MSG": msg, "ODP": open_deck,
        "ODT": open_text, "PPT": binary_deck, "PPTX": deck, "WPD": wordperfect,
    }[fmt](key, index)


def spreadsheet(key, fmt, index):
    from office_track_sheets import Grid, legacy_encoder, ods, xlsx

    grid = Grid()
    if index == 0:
        subject = "Sparse inventory values on either side of a wide blank region"
        grid.cell("Inventory", 2, 2, "Backordered")
        grid.cell("Inventory", 2, 26, "Lot 0047")
        grid.cell("Inventory", 100, 7, "Resupply due")
        shared = ["Backordered", "Lot 0047", "Resupply due"]
    elif index == 1:
        subject = "Same account label in two independently named sheets"
        grid.cell("État Nord", 1, 1, "Account")
        grid.cell("État Nord", 1, 2, "Account 0047")
        grid.cell("Sud & Ouest", 1, 1, "Account")
        grid.cell("Sud & Ouest", 1, 2, "Account 0058")
        shared = ["Account 0047", "Account 0058"]
    elif index == 2:
        subject = "Merged dispatch heading above independently populated columns"
        grid.cell("Freight", 1, 1, "Freight register")
        grid.merges["Freight"].append("A1:C1")
        grid.cell("Freight", 2, 1, "West route")
        grid.cell("Freight", 2, 3, "East route")
        shared = ["Freight register", "West route", "East route"]
    else:
        subject = "Accounting export distinguishes negative and zero cells from text identifiers"
        grid.cell("Reconciliation", 1, 1, "Reconciliation total")
        grid.cell("Reconciliation", 2, 1, -1234, format='#,##0;(#,##0)', display="(1,234)")
        grid.cell("Reconciliation", 2, 2, 0)
        grid.cell("Reconciliation", 2, 3, "0000")
        shared = ["Reconciliation total"]
    producer = {"XLS": "xlwt BIFF8", "XLSB": "SheetJS 0.20.3", "ODS": "Native ODF package writer", "XLSX": "openpyxl"}[fmt]
    if fmt == "XLSX":
        data = xlsx(grid, False)
    elif fmt == "ODS":
        data = ods(grid, False)
    else:
        data = legacy_encoder(grid, fmt, fmt == "XLS")
    case = specimen(key, subject, data, [], producer=producer, shared=shared if fmt in {"XLS", "XLSX"} else ())
    case.gold["grid"] = grid.facts(fmt)
    return case


def legacy_word(key, index):
    from office_track_doc import authored

    recipes = (
        ("Manual line break followed by a new printed paragraph", ["Dispatch 47\x0bDock eight", "Gate closes at noon"], (),
         [fact("Dispatch 47\nDock eight"), fact("Gate closes at noon")], ["Dispatch 47", "Gate closes at noon"]),
        ("Table with trailing empty cells in a binary invoice", ["Invoice balance"],
         [["Area", "Amount", "Note"], ["West", "47", ""], ["East", "58", ""]],
         [fact("Invoice balance"), fact(rows=[["Area", "Amount", "Note"], ["West", "47", ""], ["East", "58", ""]])], ["Invoice balance", "West", "East"]),
        ("Repeated approval in separately authored binary paragraphs", ["Approved by Depot A", "Pending at Depot B", "Approved by Depot A"], (),
         [fact("Approved by Depot A", count=2), fact("Pending at Depot B"), fact("Approved by Depot A", count=2)],
         ["Approved by Depot A", "Pending at Depot B", "Approved by Depot A"]),
        ("Narrow-space French text next to an unambiguous identifier", ["Prix : 47\u202f€ – déjà validé", "Reference P0047"], (),
         [fact("Prix : 47\u202f€ – déjà validé"), fact("Reference P0047")], ["Reference P0047"]),
    )
    subject, lines, rows, facts, shared = recipes[index]
    if rows:
        from docx import Document
        from office_track_export import libreoffice_export
        from pilot import stable_package

        doc = Document()
        for line in lines:
            doc.add_paragraph(line)
        table = doc.add_table(rows=len(rows), cols=len(rows[0]))
        for row, values in zip(table.rows, rows):
            for cell, value in zip(row.cells, values):
                cell.text = value
        out = BytesIO()
        doc.save(out)
        data = libreoffice_export(stable_package(out.getvalue()), "docx", "doc")
        producer = "LibreOffice Writer MS Word 97 export"
    else:
        data, producer = authored(lines), "Apache POI HWPF"
    return specimen(key, subject, data, facts, producer=producer, shared=shared)


def word(key, index):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from pilot import stable_package

    doc = Document()
    absent = []
    if index == 0:
        subject = "Cached simple field in the middle of a paragraph"
        para = doc.add_paragraph("Reference ")
        field = OxmlElement("w:fldSimple")
        field.set(qn("w:instr"), " REF DispatchCode ")
        field.append(para.add_run("0047")._r)
        para._p.append(field)
        para.add_run(" approved")
        facts = [fact("Reference 0047 approved")]
        shared = ["Reference 0047 approved"]
        absent = ["REF DispatchCode"]
    elif index == 1:
        subject = "Formatting turns off inside an inherited strong character style"
        para = doc.add_paragraph()
        para.add_run("Do not release", style="Strong")
        para.add_run(" without key", style="Strong").bold = False
        facts = [fact("Do not release without key", runs=[{"text": "Do not release", "marks": ["bold"]}, {"text": " without key"}])]
        shared = ["Do not release without key"]
    elif index == 2:
        subject = "Manual break with a non-breaking hyphen in a part number"
        para = doc.add_paragraph()
        run = para.add_run("Part AB")
        run._r.append(OxmlElement("w:noBreakHyphen"))
        run.add_text("47")
        run.add_break()
        run.add_text("Cold storage")
        facts = [fact("Part AB\u201147\nCold storage")]
        shared = ["Cold storage"]
    else:
        subject = "Table header role stays attached to a row with a merged label"
        grid = doc.add_table(rows=2, cols=3)
        grid.cell(0, 0).merge(grid.cell(0, 1)).text = "Dispatch summary"
        grid.cell(0, 2).text = "Count"
        grid.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for cell, value in zip(grid.rows[1].cells, ("West", "Late", "0047")):
            cell.text = value
        facts = [fact(type="table", rows=[["Dispatch summary", "Count"], ["West", "Late", "0047"]],
                      spans=[{"row": 1, "cell": 1, "kind": "gridSpan", "value": "2"}],
                      cell_structure=[{"row": 0, "column": col, "header": True} for col in range(2)])]
        shared = ["Dispatch summary", "West"]
    output = BytesIO()
    doc.save(output)
    return specimen(key, subject, stable_package(output.getvalue()), facts, producer="python-docx", shared=shared, absent=absent)


def msg(key, index):
    from office_track_msg import message

    if index == 0:
        subject = "Two attached Outlook messages bearing the same display name"
        data = message("Batch delivery", "Filed with dispatch.",
                       embedded=[("Receipt.msg", "North receipt", "North delivery confirmed"),
                                 ("Receipt.msg", "South receipt", "South delivery confirmed")], verify=True)
        facts = [fact("North delivery confirmed", source_path=["Receipt.msg"]),
                 fact("South delivery confirmed", source_path=["Receipt.msg"])]
        opts = {}
    elif index == 1:
        subject = "Rich-only note with a tabular status and an ordinary attachment"
        data = message("Import status", "", html="<html><body><table><tr><td>Dispatch</td><td>0047</td></tr></table></body></html>",
                       attachments=[("note.txt", b"Signed by customs")], verify=True)
        facts = [fact(rows=[["Dispatch", "0047"]]), fact("Signed by customs", source_path=["note.txt"])]
        opts = {}
    elif index == 2:
        subject = "ANSI MSG preserves Windows typography in a subject and body"
        data = message("Coût – livraison", "Invoice €47 – no surcharge", ansi=True, verify=True)
        facts = [fact("Coût – livraison", headers={"Subject": "Coût – livraison"}), fact("Invoice €47 – no surcharge")]
        opts = {"shared": ["Invoice €47 – no surcharge"]}
    else:
        subject = "Damaged attachment retains subsequent native MSG attachments"
        data = message("Quarterly archive", "Archive sent.", attachments=[("missing.txt", b""), ("signed.txt", b"Signed manifest retained")])
        facts = [fact("Archive sent."), fact("Signed manifest retained", source_path=["signed.txt"])]
        opts = {"status": "partial", "warning": "missing.txt (empty)"}
    return specimen(key, subject, data, facts, producer="Native MAPI properties and Windows structured storage", **opts)


def open_text(key, index):
    from odf_track import cell, frame, grid, package, para, textbox

    recipes = (
        ("Explicit significant whitespace and tab in a fixed-column paragraph",
         para('West<text:s text:c="3"/>47<text:tab/>Hold'), "", [fact("West   47\tHold")], []),
        ("A table cell contains two distinct printed paragraphs", grid(cell("First</text:p><text:p>Second") + cell("0047"), "Load"),
         "", [fact(rows=[["First\nSecond", "0047"]])], ["First", "Second", "0047"]),
        ("A labelled text frame intervenes between flowing paragraphs",
         para("Read instructions") + frame(textbox(para("Equipment side note"))) + para("Finish checklist"),
         "", [fact("Read instructions"), fact("Equipment side note"), fact("Finish checklist")], ["Read instructions", "Finish checklist"]),
        ("Body and master-page footer repeat the same text with separate ownership", para("Depot circulation"),
         '<style:footer>' + para("Depot circulation") + '</style:footer>',
         [fact("Depot circulation", count=2), fact("Depot circulation", part="footer", page_style="Standard")], ["Depot circulation"]),
    )
    subject, body, master, facts, shared = recipes[index]
    return specimen(key, subject, package("ODT", body, master, {}), facts, producer="Native ODF package writer", shared=shared)


def open_deck(key, index):
    from odf_track import cell, frame, grid, package, para, textbox

    def page(name, *contents):
        return f'<draw:page draw:name="{name}" draw:master-page-name="Standard">' + "".join(contents) + '</draw:page>'

    def box(text):
        return frame(textbox(para(text)))

    recipes = (
        ("Empty ODP slide retains numbering of later slide", page("Start", box("Dock overview")) + page("Blank") + page("End", box("Final instructions")),
         [fact("Dock overview", slide=1), fact("Final instructions", slide=3, slide_name="End")]),
        ("Named ODP slide retains its notes as a separate story", page("Dispatch", box("Public release"),
         "<presentation:notes>" + box("Audience discussion prompt") + "</presentation:notes>"),
         [fact("Public release", slide=1), fact("Audience discussion prompt", slide=1, part="speaker_notes")]),
        ("Presentation table keeps an empty trailing field", page("Manifest", frame(grid(cell("Depot") + cell("0047") + cell(""), "Counts"))),
         [fact(rows=[["Depot", "0047", ""]], slide=1, slide_name="Manifest")]),
        ("Repeated ODP slide names keep independent text ownership", page("Dispatch", box("West shipment")) + page("Dispatch", box("East shipment")),
         [fact("West shipment", slide=1, slide_name="Dispatch"), fact("East shipment", slide=2, slide_name="Dispatch")]),
    )
    subject, body, facts = recipes[index]
    return specimen(key, subject, package("ODP", body, "", {}), facts, producer="Native ODF package writer")


def binary_deck(key, index):
    from markup_track_ppt import b64, encode

    recipes = (
        ("Empty binary slide between two titled slides", [("slide", ""), ("title", "Route overview"), ("slide", ""), ("slide", ""), ("title", "Departure schedule")],
         [fact("Route overview", slide=1, slide_role="title"), fact("Departure schedule", slide=3, slide_role="title")],
         ["Route overview", "Departure schedule"]),
        ("Binary table with an interior and trailing blank cell", [("slide", ""), ("title", "Freight status"), ("table", "Depot\t\t0047\t")],
         [fact("Freight status", slide=1), fact(rows=[["Depot", "", "0047", ""]], slide=1)], ["Freight status", "Depot", "0047"]),
        ("Repeated master footer on separate slides", [("footer", "Internal briefing"), ("slide", ""), ("p", "West plan"), ("slide", ""), ("p", "East plan")],
         [fact("West plan", slide=1), fact("East plan", slide=2), fact("Internal briefing", count=2, contains=True)], ["West plan", "East plan"]),
        ("Two native text boxes in an editable group", [("slide", ""), ("group", "Open the gate\nClose the manifest"), ("p", "End of instructions")],
         [fact("Open the gate", slide=1), fact("Close the manifest", slide=1), fact("End of instructions", slide=1)],
         ["Open the gate", "Close the manifest", "End of instructions"]),
    )
    subject, commands, facts, shared = recipes[index]
    recipe = "\n".join(cmd + ("\t" + b64(value) if value else "") for cmd, value in commands)
    return specimen(key, subject, encode(recipe), facts, producer="Apache POI HSLF", shared=shared)


def deck(key, index):
    from pptx import Presentation
    from pptx.util import Inches
    from pilot import stable_package

    def box(slide, value):
        shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
        shape.text = value
        return shape

    ppt = Presentation()
    first = ppt.slides.add_slide(ppt.slide_layouts[6])
    absent = []
    if index == 0:
        subject = "Slide contains a hidden draft text box alongside the final instruction"
        hidden = box(first, "Draft: unload tonight")
        hidden._element.xpath("./*/p:cNvPr")[0].set("hidden", "1")
        box(first, "Unload tomorrow morning.")
        facts, shared, absent = [fact("Unload tomorrow morning.", slide=1)], ["Unload tomorrow morning."], ["Draft: unload tonight"]
    elif index == 1:
        subject = "Reordered slides keep speaker notes on their original slide"
        box(first, "Final destination")
        first.notes_slide.notes_text_frame.text = "Recipient verified"
        second = ppt.slides.add_slide(ppt.slide_layouts[6])
        box(second, "Starting point")
        order = ppt.slides._sldIdLst
        order.insert(0, order[-1])
        facts = [fact("Starting point", slide=1), fact("Final destination", slide=2), fact("Recipient verified", slide=2, type="speaker_notes")]
        shared = ["Starting point", "Final destination"]
    elif index == 2:
        subject = "PowerPoint table keeps successive cells after a merged band"
        grid = first.shapes.add_table(2, 3, Inches(1), Inches(1), Inches(5), Inches(1)).table
        grid.cell(0, 0).merge(grid.cell(0, 1))
        grid.cell(0, 0).text = "Departure totals"
        grid.cell(0, 2).text = "Amount"
        for col, value in enumerate(("West", "Pending", "0047")):
            grid.cell(1, col).text = value
        facts, shared = [fact(rows=[["Departure totals", "", "Amount"], ["West", "Pending", "0047"]], slide=1)], ["Departure totals", "Pending"]
    else:
        subject = "Manual line break in a labelled text shape"
        item = box(first, "Depot instructions\vLoad behind the fence")
        item.name = "Instructions panel"
        facts = [fact("Depot instructions\nLoad behind the fence", shape="Instructions panel", slide=1)]
        shared = ["Depot instructions", "Load behind the fence"]
    out = BytesIO()
    ppt.save(out)
    return specimen(key, subject, stable_package(out.getvalue()), facts, producer="python-pptx", shared=shared, absent=absent)


def wordperfect(key, index):
    from wp_structure_track import Document

    doc = Document()
    if index == 0:
        subject = "A native WP6 note separates two halves of a body sentence"
        doc.note("Depot", " is closed", "Call the dispatcher")
        doc.paragraph("Use the side gate")
        facts = [fact("Depot is closed", part="body"), fact("Use the side gate", part="body"),
                 fact("Call the dispatcher", part="footnote")]
    elif index == 1:
        subject = "WordPerfect table with an empty middle column and a paragraph break in the last cell"
        doc.table(["Depot", "", "AM\nPM"])
        facts = [fact(rows=[["Depot", "", "AM\nPM"]])]
    elif index == 2:
        subject = "Adjacent headings at different native outline levels"
        doc.heading("Dispatch plan", 1)
        doc.heading("North route", 2)
        doc.paragraph("Leave at noon")
        facts = [fact("Dispatch plan", level=1), fact("North route", level=2), fact("Leave at noon")]
    else:
        subject = "WordPerfect character sets mix a fraction and an en dash"
        doc.paragraph("Mix ½ cup – then café")
        doc.paragraph("Batch 0047")
        facts = [fact("Mix ½ cup – then café"), fact("Batch 0047")]
    return specimen(key, subject, doc.finish(), facts, producer="WPFF document and packet writer with digest-pinned native prefix")
