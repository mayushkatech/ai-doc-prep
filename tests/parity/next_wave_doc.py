"""Independently checked Word 97 documents from labelled editable sources."""

from pathlib import Path
from tempfile import TemporaryDirectory

from fieldwork_track import fact
from fixtures import PairedCase
from next_wave_office import save_docx
from office_track_export import desktop_export


def native(key, group, probe, marker, alternate=False):
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.oxml import parse_xml
    from doc_story_track import field
    from next_wave import specimen
    from office_track_word import W
    from parsers.legacy_word import read_stories
    from pilot import word_element

    document = Document()
    body, side, excluded = [], [], []

    def para(text, style=None):
        owner = document.add_paragraph(text, style)
        body.append(fact(text))
        return owner

    if probe == 1:
        para("Archived receipt 46")
    elif probe == 6:
        for index in range(1, 38):
            para(f"Earlier checkpoint {index:02}")
    hidden = "Native private field instruction"
    if group == 1:
        row = document.add_table(rows=1, cols=2).rows[0]
        first = row.cells[0].paragraphs[0]
        first.style = "Heading 2" if alternate else "Subtitle"
        first.add_run(marker)
        row.cells[1].text = "Separate table value"
        body.append(fact(rows=[[marker, "Separate table value"]]))
        para("Official body heading", "Heading 3")
    elif group == 2:
        owner = document.add_paragraph()
        owner.add_run()._r.append(word_element("fldChar", fldCharType="begin"))
        code = word_element("instrText")
        code.text = ' IF 1 = 1 "accepted" "' + hidden + '" '
        owner.add_run()._r.append(code)
        owner.add_run()._r.append(word_element("fldChar", fldCharType="separate"))
        owner.add_run("Selected ")
        field(owner, ' QUOTE "released" ', marker)
        owner.add_run(" approved")
        owner.add_run()._r.append(word_element("fldChar", fldCharType="end"))
        body.append(fact("Selected " + marker + " approved"))
        excluded = [hidden]
        para("Following approved paragraph")
    elif group == 4:
        p = para("Published container")
        for index, label in enumerate([marker, "Independent shape 51"], 1):
            graphic = parse_xml(f'<w:pict xmlns:w="{W}" xmlns:v="urn:schemas-microsoft-com:vml">'
                                f'<v:rect id="ReleaseBox{index}" style="position:absolute;margin-left:80pt;'
                                f'margin-top:{60 * index}pt;width:160pt;height:39pt">'
                                '<v:textbox><w:txbxContent><w:p><w:pPr><w:pStyle w:val="BodyText"/></w:pPr>'
                                f'<w:r><w:t>{label}</w:t></w:r></w:p></w:txbxContent></v:textbox></v:rect></w:pict>')
            p.add_run()._r.append(graphic)
            body.append(fact(label, contains=True))
        para("Published body ends")
    elif group == 7:
        outer = document.add_table(rows=1, cols=1).cell(0, 0)
        outer.paragraphs[0].text = "Before inner table"
        outer.add_table(rows=1, cols=2).rows[0].cells[0].text = marker
        outer.paragraphs[-1].text = "After inner table"
        body += [fact("Before inner table", contains=True), fact(marker, contains=True, same_element=True),
                 fact("After inner table", contains=True, same_element=True)]
        para("Following document flow")
    elif group == 9:
        para("Visible section opening")
        document.add_paragraph()
        section = document.add_section(WD_SECTION.NEW_PAGE if alternate else WD_SECTION.CONTINUOUS)
        section.header.is_linked_to_previous = False
        section.header.paragraphs[0].text = "Later section header"
        para(marker, "Heading 2")
        side.append(fact("Later section header", part="header"))
    elif group == 10:
        owner = document.add_paragraph()
        bookmark = word_element("bookmarkStart", id="201")
        bookmark.set(f"{{{W}}}name", "ReleasePoint")
        owner._p.append(bookmark)
        owner.add_run("Registered " + marker)
        owner._p.append(word_element("bookmarkEnd", id="201"))
        body.append(fact("Registered " + marker))
        para("Plain copy of " + marker)
    else:
        for label, page in [("East reference", "27"), ("West reference", "37" if not alternate else "39")]:
            owner = document.add_paragraph(label + " " + marker + " ")
            field(owner, ' PAGEREF ReleasePoint \\h ', page)
            body.append(fact(label + " " + marker + " " + page))
        para("Independent page index")
    if probe in {2,4,5,7}:
        para(f"Supplementary dispatch {probe:02}")

    source = save_docx(document)
    data = desktop_export(source, "docx", "doc")
    if group in {2, 4, 11}:
        with TemporaryDirectory() as folder:
            path = Path(folder) / "verified.doc"
            path.write_bytes(data)
            structure = read_stories(path)
        raw = "".join(p["text"] for p in structure["paragraphs"])
        if group == 2:
            assert raw.count("\x13") >= 2 and raw.count("\x14") >= 2 and marker in raw
        elif group == 4:
            assert marker in structure["textbox"] and "Independent shape 51" in structure["textbox"]
        else:
            assert raw.count("PAGEREF") == 2 and "27" in raw and ("39" if alternate else "37") in raw
    return specimen(key, data, f"Word 97 native story group {group+1}", "Microsoft Word DOC97 export",
                    facts=body, story_facts=side, absent=excluded, shared=[marker])


def build(key):
    group, probe = divmod(int(key[-3:]) - 205, 8)
    if group >= 12:
        from next_wave_workflows import execute

        return execute(key, probe, lambda marker: native(key, group - 12, 0, marker), "Permit 047", "Permit 058")
    original = native(key, group, probe, "Permit 047")
    if probe == 3:
        return PairedCase(key, {"original": original, "alternate": native(key, group, probe, "Permit 047", True)})
    return original


GROUPS = (1, 2, 4, 7, 9, 10, 11)
RECIPES = {f"DOC-{205 + 8 * (group + offset) + probe}": build
           for offset in (0, 12) for group in GROUPS for probe in range(8)}
