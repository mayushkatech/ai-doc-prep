"""Word 97 field, shape, note and section stories exported from labelled OOXML."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml import parse_xml
from docx.shared import Inches
from fixtures import Case
from interactions import build as interact
from lxml import etree as ET
from office_track_export import desktop_export, libreoffice_export
from office_track_word import W
from pilot import CTYPE, OFFICE, PKG, stable_package, word_element


def ids():
    return {f"DOC-{n:03}" for n in (*range(17,25), *range(33,57), *range(65,73), 179, 183, 184)}


def notes_package(parts, notes):
    types = ET.fromstring(parts["[Content_Types].xml"])
    refs = ET.fromstring(parts["word/_rels/document.xml.rels"])
    for kind, entries in notes.items():
        root = ET.Element(f"{{{W}}}{kind}s", nsmap={"w":W})
        for i, text in entries:
            n = ET.SubElement(root, f"{{{W}}}{kind}", {f"{{{W}}}id": str(i)})
            para = ET.SubElement(n, f"{{{W}}}p")
            run = ET.SubElement(para, f"{{{W}}}r")
            ET.SubElement(run, f"{{{W}}}t").text = text
        name = kind+"s.xml"
        parts["word/"+name] = ET.tostring(root)
        ET.SubElement(refs, f"{{{PKG}}}Relationship", Id="rNative"+kind, Type=OFFICE+"/"+kind+"s", Target=name)
        ET.SubElement(types, f"{{{CTYPE}}}Override", PartName="/word/"+name,
                      ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml."+kind+"s+xml")
    parts["word/_rels/document.xml.rels"] = ET.tostring(refs)
    parts["[Content_Types].xml"] = ET.tostring(types)


def field(p, instruction, result):
    p.add_run()._r.append(word_element("fldChar", fldCharType="begin"))
    r = p.add_run()
    code = word_element("instrText")
    code.text = instruction
    r._r.append(code)
    p.add_run()._r.append(word_element("fldChar", fldCharType="separate"))
    p.add_run(result)
    p.add_run()._r.append(word_element("fldChar", fldCharType="end"))


def build(key):
    num = int(key[-3:])
    group = (num-1)//8
    def writer(units, alternate=False):
        doc = Document()
        body, side, notes = [], [], {}
        for i,(target, val) in enumerate(units, 1):
            if not target:
                doc.add_paragraph(val)
                body.append(val)
            elif group == 2:
                for kind, label in (("footnote", "Foot "), ("endnote", "End ")):
                    text = "Anchor " + label + val
                    p = doc.add_paragraph(text)
                    p.add_run()._r.append(word_element(kind+"Reference", id=str(i)))
                    body.append(text)
                    side.append({"part": kind, "text": label+val, "owner": text})
                    notes.setdefault(kind, []).append((i,label+val))
            elif group == 4:
                p = doc.add_paragraph("Body "+val)
                shape = parse_xml(f'<w:pict xmlns:w="{W}" xmlns:v="urn:schemas-microsoft-com:vml"><v:rect id="Box{i}" style="position:absolute;margin-left:180pt;width:160pt;height:40pt"><v:textbox><w:txbxContent><w:p><w:r><w:t>Box {val}</w:t></w:r></w:p></w:txbxContent></v:textbox></v:rect></w:pict>')
                p.add_run()._r.append(shape)
                body.extend(["Body "+val, "Box "+val])
            elif group == 5:
                field(doc.add_paragraph(), f' QUOTE "Result {val}" ', "Result "+val)
                body.append("Result "+val)
            elif group == 6:
                for place in ("West", "East"):
                    section = doc.add_section(WD_SECTION.NEW_PAGE) if side else doc.sections[0]
                    section.footer.is_linked_to_previous = False
                    text = place+" "+val
                    section.footer.paragraphs[0].text = "Footer "+text
                    doc.add_paragraph(text)
                    body.append(text)
                    side.append({"part": "footer", "text": "Footer "+text, "section": len(side)+1})
            elif group == 8:
                p = doc.add_paragraph("Start "+val)
                p.add_run()._r.append(word_element("sym",font="Symbol",char="F061"))
                p.add_run("End")
                body.append("Start "+val+"αEnd")
            elif num == 179:
                section = doc.sections[0]
                section.different_first_page_header_footer = True
                section.header.paragraphs[0].text = "Running "+val
                doc.add_paragraph("Opening "+val)
                doc.add_page_break()
                doc.add_paragraph("Next "+val)
                body.extend(["Opening "+val,"Next "+val])
                side.append({"part": "header", "text": "Running "+val, "page": 2})
            elif num == 183:
                doc.add_paragraph("Body number 47")
                field(doc.sections[0].footer.paragraphs[0], " PAGE ", "1")
                body.append("Body number 47")
                side.append({"part": "footer","text": "1"})
            else:
                section=doc.sections[0]
                section.page_height = Inches(5)
                h=doc.add_heading("Final "+val,1)
                h.paragraph_format.space_before = Inches(2)
                h.paragraph_format.keep_with_next = False
                p=doc.add_paragraph("Following "+val)
                p.paragraph_format.page_break_before=True
                body.extend(["Final "+val,"Following "+val])
        out=BytesIO()
        doc.save(out)
        source=stable_package(out.getvalue(), (lambda parts: notes_package(parts, notes)) if notes else None)
        data=(libreoffice_export if alternate else desktop_export)(source,"docx","doc")
        if group in (2,4,5,6,8) or num == 183:
            verify(data, group, body, side)
        return Case(key,data,"doc-story",{"body": body,"side": side,"heading": num==184})
    return interact(key,writer) if num<=160 else writer([(True,"North47")])


def verify(data, group, body, side):
    from aidocprep.parsers.legacy_word import read_stories
    with TemporaryDirectory() as folder:
        path = Path(folder)/"source.doc"
        path.write_bytes(data)
        facts = read_stories(path)
    raw = "".join(p["text"] for p in facts["paragraphs"])
    if group == 2:
        ok = all(any(s["text"] in n["text"] for n in facts[s["part"]]) for s in side)
    elif group == 4:
        ok = all(s in facts["textbox"] for s in body if s.startswith("Box "))
    elif group == 5:
        ok = "QUOTE" in raw and "\x14" in raw
    elif group == 8:
        ok = any(c in raw for c in ("\u0028","\uf061","α")) and "Symbol" in facts["fonts"]
    else:
        ok = all(s["text"] in facts["header_story"] for s in side)
    if not ok:
        raise ValueError("The exported Word 97 story lacks the named source feature")


def check(case, elements, reference):
    body, side = [], []
    for el in elements:
        part = el.get("part", "body")
        if reference:
            part = {"Header":"header","Footer":"footer"}.get(el["type"], part)
        if part in {"header","footer","footnote","endnote"}:
            side.append((part, el))
        elif el.get("text") and el["type"]!="PageBreak":
            body.append(el)
    gold=case.gold
    checks={"exact visible body order": [el["text"] for el in body]==gold["body"]}
    owner_occurrences = {}
    used_notes = set()
    for i, s in enumerate(gold["side"]):
        hits=[el for part,el in side if part==s["part"] and el["text"]==s["text"]]
        if "owner" in s:
            key = (s["part"], s["owner"])
            index = owner_occurrences.get(key, 0)
            owner_occurrences[key] = index + 1
            owners = [el for el in body if el["text"] == s["owner"]]
            ids = owners[index].get(s["part"]+"_ids", []) if index < len(owners) else []
            hits = [el for el in hits if el.get("note_id") in ids]
            identity = (s["part"], hits[0]["note_id"]) if len(hits)==1 else None
            ok = identity is not None and identity not in used_notes
            used_notes.add(identity)
        else:
            hits = [el for el in hits if ("section" not in s or el.get("section") == s["section"])
                    and ("page" not in s or el.get("page",el.get("first_applicable_page")) == s["page"])]
            ok = True
        checks[f"{s['part']} {i+1} owner and content"]=len(hits)==1 and ok
    if gold["side"]:
        checks["exact side story multiplicity"] = len(side) == len(gold["side"])
    if gold["heading"]:
        checks["final heading followed by its paragraph"] = bool(body) and body[0]["type"] in {"heading","Title"}
    return checks
