"""Native Office fixtures for section, revision and workbook pilot cases."""

from datetime import date
from io import BytesIO
from zipfile import ZipFile

from fieldwork_track import fact
from fixtures import PairedCase
from pilot import stable_package, word_element


def save_docx(doc):
    output = BytesIO()
    doc.save(output)
    return stable_package(output.getvalue())


def doc_sections(key, probe, alternate, marker="Later body record 418"):
    from docx import Document
    from docx.enum.section import WD_SECTION

    from next_wave import specimen
    from office_track_export import desktop_export

    doc = Document()
    first = doc.sections[0]
    first.header.paragraphs[0].text = "Yard opening notice"
    if probe in {1, 6}:
        doc.add_paragraph("Earlier body record 418")
    if probe == 6:
        for n in range(29):
            doc.add_paragraph(f"Prior dispatch record {n:03}")
    doc.add_paragraph("Opening body record 417")
    second = doc.add_section(WD_SECTION.NEW_PAGE if alternate else WD_SECTION.CONTINUOUS)
    second.header.is_linked_to_previous = False
    second.header.paragraphs[0].text = "Yard final notice"
    doc.add_paragraph(marker)
    if probe in {2, 5}:
        doc.add_paragraph("Author's later control")
        doc.add_paragraph(marker)
    if probe in {4, 7}:
        third = doc.add_section(WD_SECTION.CONTINUOUS)
        third.header.is_linked_to_previous = False
        third.header.paragraphs[0].text = "Yard supplemental notice"
        doc.add_paragraph("Supplemental schedule")
    source = save_docx(doc)
    with ZipFile(BytesIO(source)) as inspect:
        expected_break = b'val="nextPage"' if alternate else b'val="continuous"'
        xml = inspect.read("word/document.xml")
        assert expected_break in xml or alternate and b"<w:type" not in xml
    data = desktop_export(source, "docx", "doc")
    facts = [fact("Yard opening notice", part="header"), fact("Yard final notice", part="header")]
    if probe in {4, 7}:
        facts.append(fact("Yard supplemental notice", part="header"))
    # The canonical legacy reader exposes body and story in its own sequence.
    # Check body and story groups independently so the labels do not imply a
    # page layout the binary reader does not export.
    body = [fact("Opening body record 417"), fact(marker, count=2 if probe in {2,5} else 1)]
    if probe in {4, 7}:
        body.append(fact("Supplemental schedule"))
    return specimen(key, data, "Word 97 continuous section with different header", "Microsoft Word DOC97",
                    facts=body, story_facts=facts, shared=["Opening body record 417", marker])


def docx_moves(key, probe, alternate, moved="Visible inventory movement"):
    from docx import Document

    from next_wave import specimen

    doc = Document()
    revision_author = "Review team" if not alternate else "Audit team"
    revisions = []

    def mark(role, id, value):
        owner = doc.add_paragraph()
        revision = word_element(role, id=str(id), author=revision_author)
        run = word_element("r")
        content = word_element("delText" if role == "moveFrom" else "t")
        content.text = value
        run.append(content)
        revision.append(run)
        owner._p.append(revision)
        revisions.append([value, value, {"type": role, "id": str(id), "author": revision_author}])

    if probe == 1:
        doc.add_paragraph("Visible inventory appointment")
    if probe == 6:
        doc.add_paragraph("Earlier displacement notice " * 192)
    mark("moveFrom", 11, moved)
    doc.add_paragraph("Retained original body")
    mark("moveTo", 12, moved)
    if probe == 2:
        doc.add_paragraph("Original accepted duplicate")
        doc.add_paragraph(moved)
    if probe == 4:
        doc.add_paragraph("After accepting the moved content")
    if probe == 5:
        mark("moveFrom", 13, "Obsolete inventory note")
    if probe == 7:
        mark("moveTo", 14, "Second inventory movement")
    data = save_docx(doc)
    with ZipFile(BytesIO(data)) as inspect:
        xml = inspect.read("word/document.xml")
        assert b"w:moveFrom" in xml and b"w:moveTo" in xml and revision_author.encode() in xml
    return specimen(key, data, "Word revision has both source and destination with ordinary body between",
                    "python-docx with checked native change annotations",
                    facts=[fact("Retained original body", part="body")], revisions=revisions,
                    shared=["Retained original body"])


def docx_feature(key, group, probe, alternate, marker="Accepted custody request 47"):
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.opc.constants import RELATIONSHIP_TYPE
    from lxml import etree

    from doc_story_track import field, notes_package
    from next_wave import specimen

    doc = Document()
    facts, stories, absent = [], [], []
    tail = {2: "Other body occurrence", 4: "Following normal text", 5: "Unrelated control text",
            6: "End boundary", 7: "Second ordinary story"}.get(probe)
    if probe in {1, 6}:
        prefix = "Accepted custody request 41" if probe == 1 else "P" * 4098
        doc.add_paragraph(prefix)
        facts.append(fact(prefix, part="body"))
    edits = None
    marked_runs = []
    if group == 1:
        wrapper = word_element("sdt")
        properties = word_element("sdtPr")
        properties.append(word_element("alias", val="Other template label" if alternate else "Legacy template label"))
        placeholder = word_element("placeholder")
        placeholder.append(word_element("docPart", val="Earlier stock default"))
        properties.append(placeholder)
        wrapper.append(properties)
        body = word_element("sdtContent")
        paragraph = doc.add_paragraph(marker)
        paragraph._p.addprevious(wrapper)
        body.append(paragraph._p)
        wrapper.append(body)
        facts.append(fact(marker, part="body"))
        absent = ["Earlier stock default"]
    elif group == 2:
        para = doc.add_paragraph("Intro: ")
        para.add_run()._r.append(word_element("fldChar", fldCharType="begin"))
        for instruction in [" DATE ", '\\@ "d MMM"']:
            run = word_element("instrText")
            run.text = instruction
            para.add_run()._r.append(run)
        para.add_run()._r.append(word_element("fldChar", fldCharType="separate"))
        para.add_run("Reviewed ")
        field(para, ' QUOTE "Internal heading" ', marker if not alternate else marker + " issued")
        para.add_run()._r.append(word_element("fldChar", fldCharType="end"))
        para.add_run(" here")
        accepted = marker if not alternate else marker + " issued"
        facts.append(fact("Intro: Reviewed " + accepted + " here", part="body"))
        absent = ["Internal heading"]
    elif group == 3:
        p = doc.add_paragraph()
        run = p.add_run(marker)
        doc.add_comment(run, text="Review comment " + marker, author="First reviewer", initials="FR")
        follow = doc.add_paragraph()
        second = follow.add_run("Following annotated sentence")
        doc.add_comment(second, text="Second review " + marker,
                        author="Clerk substitute" if alternate else "Second reviewer", initials="SR")
        facts.extend([fact(marker, part="body", comment_ids=["0"]),
                      fact("Following annotated sentence", part="body", comment_ids=["1"])])
        stories.extend([fact("Review comment " + marker, part="word/comments.xml", author="First reviewer", comment_id="0"),
                        fact("Second review " + marker, part="word/comments.xml", comment_id="1",
                             author="Clerk substitute" if alternate else "Second reviewer")])
    elif group == 4:
        first = doc.sections[0]
        first.different_first_page_header_footer = True
        first.first_page_header.paragraphs[0].text = marker
        doc.add_paragraph("Front cover body")
        next_section = doc.add_section(WD_SECTION.NEW_PAGE if alternate else WD_SECTION.CONTINUOUS)
        next_section.different_first_page_header_footer = True
        doc.add_paragraph("Section body following inheritance")
        facts.extend([fact("Front cover body"), fact("Section body following inheritance")])
        stories.append(fact(marker, story_role="header",
                            section_references=[{"section":1, "variant":"first", "different_first_page": True}]))
    elif group == 5:
        notes = {}
        for index, text in [(5, marker), (6, "Second note")]:
            p = doc.add_paragraph("Anchor " + str(index) + " ")
            p.add_run()._r.append(word_element("footnoteReference", id=str(index), customMarkFollows="1"))
            p.add_run("\u2020" if alternate else "*")
            facts.append(fact(contains=True, text="Anchor " + str(index), footnote_ids=[str(index)]))
            stories.append(fact(text, part="word/footnotes.xml", note_id=str(index)))
            notes.setdefault("footnote", []).append((index, text))
        edits = lambda parts: notes_package(parts, notes)
    elif group == 6:
        table = doc.add_table(rows=2, cols=3)
        first, last = table.rows
        remainder = ["Header 2", marker]
        for c, s in zip(first.cells[1:], remainder):
            c.text = s
        for c, s in zip(last.cells[:2], ("Data 1", "Data 2")):
            c.text = s
        first._tr.remove(first.cells[0]._tc)
        last._tr.remove(last.cells[-1]._tc)
        before = first._tr.get_or_add_trPr()
        before.append(word_element("gridBefore", val="1"))
        after = last._tr.get_or_add_trPr()
        after.append(word_element("gridAfter", val="1"))
        facts.append(fact(rows=[["", *remainder], ["Data 1", "Data 2", ""]], part="body"))
    elif group == 7:
        p = doc.add_paragraph()
        pp = p._p.get_or_add_pPr()
        numbered = word_element("numPr")
        numbered.append(word_element("ilvl", val="1" if alternate else "0"))
        numbered.append(word_element("numId", val="1"))
        pp.append(numbered)
        p.add_run("Reviewed ")
        bookmark = word_element("bookmarkStart", id="20")
        bookmark.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}name", "approval_marker")
        p._p.append(bookmark)
        inserted = word_element("ins", id="21", author="Intake")
        content = word_element("r")
        text = word_element("t")
        text.text = marker
        content.append(text)
        inserted.append(content)
        p._p.append(inserted)
        p._p.append(word_element("bookmarkEnd", id="20"))
        facts.append(fact("Reviewed " + marker, list_level=1 if alternate else 0, type="list_item"))
    elif group == 8:
        title = doc.add_heading(marker, level=2)
        title.style.name = "Título secundario" if not alternate else "Überschrift zwei"
        doc.add_paragraph("Scope established")
        facts.extend([fact(marker, type="heading", level=2), fact("Scope established", type="paragraph")])
    elif group == 9:
        p = doc.add_paragraph("Review ")
        url = "https://example.invalid/inspection"
        rid = p.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
        link = word_element("hyperlink", id=rid)
        ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        del link.attrib["{http://schemas.openxmlformats.org/wordprocessingml/2006/main}id"]
        link.set(f"{{{ns}}}id", rid)
        for value, mark in [(marker, "i" if alternate else "b"), ("7", "vertAlign")]:
            r = word_element("r")
            properties = word_element("rPr")
            properties.append(word_element(mark, val="superscript") if mark == "vertAlign" else word_element(mark))
            r.append(properties)
            t = word_element("t")
            t.text = value
            r.append(t)
            link.append(r)
        p._p.append(link)
        facts.append(fact("Review " + marker + "7"))
        marked_runs = [{"text": marker, "href": url, "marks": ["italic" if alternate else "bold"]},
                       {"text": "7", "href": url, "marks": ["superscript"]}]
    elif group == 10:
        table = doc.add_table(rows=1, cols=2)
        p = table.cell(0, 0).paragraphs[0]
        a = p.add_run(marker)
        if alternate:
            a.italic = True
        a.add_tab()
        b = p.add_run("Signed")
        b.add_break()
        p.add_run("Received")
        table.cell(0, 1).text = "Outside column"
        facts.append(fact(rows=[[marker + "\tSigned\nReceived", "Outside column"]]))
    else:
        root = doc.add_paragraph()
        ns = "http://schemas.openxmlformats.org/markup-compatibility/2006"
        namespaces = {"w14": "http://schemas.microsoft.com/office/word/2010/wordml"}
        wrap = etree.Element(f"{{{ns}}}AlternateContent", nsmap=namespaces)
        branches = [(etree.SubElement(wrap, f"{{{ns}}}Choice", Requires="w14"), marker),
                    (etree.SubElement(wrap, f"{{{ns}}}Fallback"), "Superseded fallback")]
        for branch, text in branches:
            run = word_element("r")
            item = word_element("t")
            item.text = text
            run.append(item)
            branch.append(run)
        root._p.append(wrap)
        facts.append(fact(marker))
        absent = ["Superseded fallback"]
    if tail:
        doc.add_paragraph(tail)
        facts.append(fact(tail, part="body"))
    raw = BytesIO()
    doc.save(raw)
    data = stable_package(raw.getvalue(), edits)
    return specimen(key, data, f"Native DOCX checklist group {group + 1}",
                    "Native WordprocessingML with independent source labels",
                    facts=facts, story_facts=stories, absent=absent, marked_runs=marked_runs, shared=[marker])


def strict_parts(parts):
    remap = (
        (b"http://schemas.openxmlformats.org/spreadsheetml/2006/main",
         b"http://purl.oclc.org/ooxml/spreadsheetml/main"),
        (b"http://schemas.openxmlformats.org/officeDocument/2006/relationships",
         b"http://purl.oclc.org/ooxml/officeDocument/relationships"),
    )
    for name, data in parts.items():
        if name.endswith((".xml", ".rels")):
            for old, new in remap:
                data = data.replace(old, new)
            parts[name] = data


def workbook(key, group, probe, alternate, marker="Outlet 91"):
    from xml.etree import ElementTree as ET

    from next_wave import specimen
    from office_track_sheets import Grid, xlsx

    sheet = "Survey results"
    grid = Grid()
    grid.cell(sheet, 2, 2, marker)
    grid.cell(sheet, 2, 6, 47)
    if probe == 1:
        grid.cell(sheet, 3, 2, "Outlet 19")
        grid.cell(sheet, 3, 6, 74)
    elif probe == 2:
        grid.cell(sheet, 4, 2, marker)
        grid.cell(sheet, 4, 6, 54)
    elif probe == 4:
        grid.cell("Next worksheet", 6, 1, "Subsequent owner")
    elif probe == 5:
        grid.cell(sheet, 2, 5, "47")
    elif probe == 6:
        grid.cell(sheet, 401, 75, "Remote margin")
    elif probe == 7:
        grid.cell("Exported after review", 2, 2, marker)
        grid.cell("Exported after review", 2, 6, 49)
    if group == 1:
        grid.cell(sheet, 2, 8, "#DIV/0!", typed={"XLSX": "error"})
        grid.cell(sheet, 2, 9, "#DIV/0!", typed={"XLSX": "string"})
    elif group == 2:
        grid.cell(sheet, 2, 8, "Kanji 本")
    elif group == 3:
        grid.cell("Redacted views", 1, 3, "Hidden column")
        grid.cell("Very hidden views", 1, 3, "Archival content")
        grid.cell("Published end", 1, 3, "Last visible sheet")
    elif group == 4:
        grid.cell(sheet, 2, 8, date(2024, 5, 7), typed={"XLSX": "date"})
        grid.cell(sheet, 2, 9, date(2024, 5, 7), typed={"XLSX": "number"})
    elif group == 5:
        grid.cell(sheet, 3, 3, "Filtered row text")
        grid.cell(sheet, 4, 3, "Manually hidden row")
        grid.cell(sheet, 27, 3, "Published totals")
    elif group == 6:
        format = '[>=100]"Approved "0;[<0]"Reversed "0;0'
        grid.cell(sheet, 2, 8, 127, format=format)
        grid.cell(sheet, 2, 9, -7, format=format)
    elif group == 7:
        grid.cell(sheet, 2, 8, "Rule target")
    elif group == 8:
        grid.cell(sheet, 2, 8, "  Prior status 47")
    elif group == 9:
        grid.cell(sheet, 2, 8, 47)
        grid.cell(sheet, 3, 8, 18)
        grid.cell(sheet, 2, 9, "47")
    elif group == 10:
        grid.cell(sheet, 2, 8, 93)
        grid.cell(sheet, 2, 9, "Local complete")
    elif group == 11:
        grid.cell(sheet, 2, 8, "Prior note owner", note="Check this amount.")
        grid.cell(sheet, 7, 6, "Later note owner", note="Check this amount.")

    def edit(parts):
        if group == 0:
            if not alternate:
                strict_parts(parts)
            return
        path = "xl/worksheets/sheet1.xml"
        root = ET.fromstring(parts[path])
        ns = root.tag.rsplit("}", 1)[0] + "}"
        cell = root.find(".//{*}c[@r='H2']")
        if group == 1:
            cell.find("{*}v").text = "#DIV/0!"
            formula = ET.Element(ns + "f")
            formula.text = "3/0" if not alternate else "5/0"
            cell.insert(0, formula)
            root.find(".//{*}c[@r='I2']").set("t", "str")
        elif group == 2:
            inline = cell.find("{*}is")
            note = ET.SubElement(inline, ns + "rPh", {"sb": "0", "eb": "5"})
            ET.SubElement(note, ns + "t").text = "yomi" if not alternate else "sound"
        elif group == 3:
            work = ET.fromstring(parts["xl/workbook.xml"])
            for tab in work.findall("./{*}sheets/{*}sheet"):
                if tab.get("name") in {"Redacted views", "Very hidden views"}:
                    state = "veryHidden" if tab.get("name") == "Very hidden views" and not alternate else "hidden"
                    tab.set("state", state)
            parts["xl/workbook.xml"] = ET.tostring(work)
        elif group == 4:
            cell.set("t", "d")
            cell.find("{*}v").text = "2024-05-07"
        elif group == 5:
            root.find(".//{*}row[@r='3']").set("hidden", "1")
            root.find(".//{*}row[@r='4']").set("hidden", "1")
            auto_filter = ET.SubElement(root, ns + "autoFilter", {"ref": "C1:C4"})
            filter_column = ET.SubElement(auto_filter, ns + "filterColumn", {"colId": "0"})
            filters = ET.SubElement(filter_column, ns + "filters")
            ET.SubElement(filters, ns + "filter", {"val": "Manually hidden row" if alternate else "Published"})
        elif group == 6 and alternate:
            styles = ET.fromstring(parts["xl/styles.xml"])
            for item in styles.findall("./{*}numFmts/{*}numFmt"):
                item.set("formatCode", item.get("formatCode").replace("Approved", "Certified"))
            parts["xl/styles.xml"] = ET.tostring(styles)
        elif group == 7:
            rules = ET.SubElement(root, ns + "conditionalFormatting", {"sqref": "H2"})
            rule = ET.SubElement(rules, ns + "cfRule", {"type": "expression", "priority": "1"})
            ET.SubElement(rule, ns + "formula").text = 'H2="Rule target"' if not alternate else 'H2="Other value"'
        elif group == 8:
            inline = cell.find("{*}is")
            inline.clear()
            for value, prop in [("  Prior ", "i" if alternate else "b"), ("status 47", "strike")]:
                run = ET.SubElement(inline, ns + "r")
                props = ET.SubElement(run, ns + "rPr")
                ET.SubElement(props, ns + prop)
                ET.SubElement(run, ns + "t", {"{http://www.w3.org/XML/1998/namespace}space": "preserve"}).text = value
        elif group == 9:
            formula = ET.Element(ns + "f", {"t":"array", "ref":"H2:H3"})
            formula.text = "TRANSPOSE({47,18})" if not alternate else "TRANSPOSE({47,19})"
            cell.insert(0, formula)
        elif group == 10:
            formula = ET.Element(ns + "f")
            formula.text = "'[1]Archive'!A1" if not alternate else "'[1]Archive'!B1"
            cell.insert(0, formula)
        elif group == 11:
            name = next(name for name in parts if name.startswith("xl/comments/") and name.endswith(".xml"))
            comments = ET.fromstring(parts[name])
            cns = comments.tag.rsplit("}", 1)[0] + "}"
            ET.SubElement(comments.find("{*}authors"), cns + "author").text = "Independent clerk"
            comments.find("./{*}commentList/{*}comment[@ref='F7']").set("authorId", "1")
            parts[name] = ET.tostring(comments)
        parts[path] = ET.tostring(root)

    data = stable_package(xlsx(grid, False), edit)
    with ZipFile(BytesIO(data)) as inspect:
        root = ET.fromstring(inspect.read("xl/workbook.xml"))
        if group == 0 and not alternate:
            assert root.tag == "{http://purl.oclc.org/ooxml/spreadsheetml/main}workbook"
    case = specimen(key, data, f"Native XLSX checklist group {group + 1}",
                    "Verified native OOXML workbook", shared=[marker], grid=grid.facts("XLSX"))
    cells = {c["cell"]: c for c in case.gold["grid"]["cells"] if c["sheet"] == sheet}
    if group == 1:
        case.gold["cell_has"] = {"sheet": sheet, "cell": "H2", "formula": "3/0" if not alternate else "5/0",
                                 "cached": "#DIV/0!", "error": "#DIV/0!"}
    elif group == 3:
        case.gold["grid"]["states"] = {name: ("hidden" if name == "Redacted views" or
            (name == "Very hidden views" and alternate) else "veryHidden" if name == "Very hidden views" else "visible")
            for name in grid.sheets}
    elif group == 4:
        cells["H2"]["value"] = "2024-05-07"
    elif group == 6:
        fmt = format.replace("Approved", "Certified") if alternate else format
        cells["H2"]["number_format"] = cells["I2"]["number_format"] = fmt
    elif group == 8:
        case.gold["grid"]["styles"] = [[sheet, "H2", [["  Prior ", ["italic" if alternate else "bold"]],
                                                     ["status 47", ["strikethrough"]]]]]
    elif group == 9:
        case.gold["cell_has"] = {"sheet": sheet, "cell": "H2", "cached": "47",
                                 "formula_attributes": {"t":"array", "ref":"H2:H3"}}
    elif group == 10:
        case.gold["cell_has"] = {"sheet": sheet, "cell": "H2", "cached": "93",
                                 "formula": "'[1]Archive'!B1" if alternate else "'[1]Archive'!A1"}
    elif group == 11:
        case.gold["grid"]["notes"][-1][2] = "Independent clerk"
    return case


def build(key):
    fmt, number = key.split("-")
    group, probe = divmod(int(number) - 205, 8)
    if group >= 12:
        from next_wave_workflows import execute

        if fmt == "DOC":
            return execute(key, probe, lambda marker: doc_sections(key, 0, False, marker),
                           "Later body record 418", "Approved body record 419")
        if fmt == "DOCX":
            if group == 12:
                make = lambda marker: docx_moves(key, 0, False, marker)
            else:
                make = lambda marker: docx_feature(key, group - 12, 0, False, marker)
            return execute(key, probe, make, "Accepted custody request 47", "Accepted custody request 58")
        return execute(key, probe, lambda marker: workbook(key, group - 12, 0, False, marker), "Outlet 91", "Outlet 92")

    def make(alternate=False):
        if fmt == "DOC":
            return doc_sections(key, probe, alternate)
        if fmt == "DOCX":
            return docx_feature(key, group, probe, alternate) if group else docx_moves(key, probe, alternate)
        return workbook(key, group, probe, alternate)

    first = make()
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": make(True)})
    return first


RECIPES = {
    f"{fmt}-{number}": build for fmt, numbers in {
        "DOC": [*range(205, 213), *range(301, 309)], "DOCX": range(205, 397), "XLSX": range(205, 397)
    }.items() for number in numbers
}
