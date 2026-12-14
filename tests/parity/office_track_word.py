"""WordprocessingML and OpenDocument text fixtures with ordered, source-owned facts."""

from copy import deepcopy
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZipFile

from bs4 import BeautifulSoup
from docx import Document
from docx.enum.text import WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn
from fixtures import Case, archive
from interactions import build as interact
from lxml import etree as ET
from pilot import CTYPE, OFFICE, PKG, stable_package, word_element

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def scheme(group, units):
    events=[]
    notes=[]
    def e(kind,text,**kw):
        events.append(dict(kind=kind,text=text,**kw))
    for seq,(target,s) in enumerate(units,1):
        if not target:
            e("p",s)
        elif group==0: e("revision","Old "+s+"New "+s,old="Old "+s,new="New "+s)
        elif group==1: e("nested",s)
        elif group==2:
            e("first_header","Opening "+s);e("header","Running "+s);e("p","Body "+s)
        elif group==3: e("comment",s,comment="Check "+s,id=str(seq))
        elif group==4: e("reset","Bold "+s+"Plain "+s,first="Bold "+s,last="Plain "+s)
        elif group==6: e("import","Imported "+s)
        elif group==8:e("header_table","",rows=[["Upper "+s],["Lower "+s],["Body "+s]])
        elif group==9:e("merge_table","",rows=[[s,"West"],["","East"]])
        elif group==10:
            for level,v in [(1,"Ledger "+s),(2,"North "+s),(3,"Summary"),(2,"South "+s),(3,"Summary")]: e("h",v,level=level)
        elif group in {5,11}:
            for place in ("West","East"):
                e("h",place+" "+s,level=1)
                for i in (1,2):e("li",s+" item "+str(i),start=i==1)
        elif group==12:
            e("note","Before "+s+" after",left="Before "+s,right=" after",note_id=str(seq))
            notes.append({"id":str(seq),"text":"Source note "+s})
        elif group==13:e("table","",rows=[["Left "+s,"","Right "+s]])
        elif group==14:e("styled",s,segments=[s[:2],s[2:4],s[4:]])
        elif group==15:
            e("p",s)
            e("header",s)
        elif group in {7,16}:e("link","Visible "+s,href="https://example.org/ledger/"+s,segments=["Visible ",s])
        elif group==17:
            e("table","",rows=[["West",s]])
            e("p","Caption "+s)
            e("table","",rows=[["East",s]])
        elif group==18:e("break","Left "+s+"\nRight "+s,segments=["Left "+s,"Right "+s])
        elif group==19:
            e("h","Empty "+s,level=1);e("h","Filled "+s,level=1);e("p","Body "+s)
    return events,notes


def _word(events, notes, alternate, *, distinct_numbering=False):
    doc=Document()
    num=None
    imports={}
    for item in events:
        kind,s=item["kind"],item["text"]
        if kind in {"header","footer","first_header"}:
            if kind=="first_header":doc.sections[0].different_first_page_header_footer=True
            item_part=getattr(doc.sections[0],"first_page_header" if kind=="first_header" else kind)
            p=item_part.paragraphs[0] if len(item_part.paragraphs)==1 and not item_part.paragraphs[0].text else item_part.add_paragraph()
            p.add_run(s)
        elif kind=="h":
            doc.add_heading(s,item["level"])
        elif kind=="li":
            if item["start"]:
                numbering = doc.part.numbering_part.element
                if distinct_numbering:
                    abstract = deepcopy(numbering.find("{*}abstractNum"))
                    identifier = max(int(n.get(qn("w:abstractNumId"))) for n in numbering.findall("{*}abstractNum"))+1
                    abstract.set(qn("w:abstractNumId"),str(identifier))
                    abstract.find("{*}nsid").set(qn("w:val"),f"{identifier:08X}")
                    abstract.find("./{*}lvl/{*}start").set(qn("w:val"),str(item.get("ordinal",1)))
                    numbering.find("{*}num").addprevious(abstract)
                    num = numbering.add_num(identifier)
                else:
                    num=numbering.add_num(7)
                    num.add_lvlOverride(0).add_startOverride(item.get("ordinal", 1))
            p=doc.add_paragraph(s);props=p._p.get_or_add_pPr().get_or_add_numPr()
            props.get_or_add_numId().val=num.numId;props.get_or_add_ilvl().val=0
        elif kind in {"table","header_table","merge_table"}:
            matrix=item["rows"];tab=doc.add_table(rows=len(matrix),cols=max(map(len,matrix)))
            for r,row in enumerate(matrix):
                for c,val in enumerate(row):tab.cell(r,c).text=val
            if kind=="header_table":
                for row in tab.rows[:2]: row._tr.get_or_add_trPr().append(word_element("tblHeader"))
            if kind=="merge_table":
                # Only anchor and continuation need the merge property; keep adjacent cells intact.
                for r in (0,1):
                    tab.cell(r,0)._tc.get_or_add_tcPr().append(word_element("vMerge",val="restart" if r==0 else "continue"))
        elif kind=="nested":
            cell=doc.add_table(1,1).cell(0,0);cell.text="Start "+s
            table=cell.add_table(1,1);table.cell(0,0).text=s
            ctrl,body=word_element("sdt"),word_element("sdtContent")
            table._tbl.addprevious(ctrl);ctrl.append(body);body.append(table._tbl);cell.paragraphs[-1].text="End "+s
        elif kind=="revision":
            p=doc.add_paragraph()
            for t,label in [("del",item["old"]),("ins",item["new"])]:
                rev=word_element(t,id=str(len(p._p)),author="Reviewer")
                r=word_element("r");leaf=word_element("delText" if t=="del" else "t");leaf.text=label
                r.append(leaf);rev.append(r);p._p.append(rev)
        elif kind=="comment":
            a=doc.add_paragraph("Start "+s).add_run(" here")
            b=doc.add_paragraph().add_run("End "+s)
            comment=doc.add_comment([a,b],text=item["comment"],author="Ledger editor")
            comment._element.set(qn("w:date"),"2020-01-01T00:00:00Z")
        elif kind=="reset":
            name="Accent Bold"
            if name not in doc.styles:
                from docx.enum.style import WD_STYLE_TYPE
                doc.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH).font.bold=True
            p=doc.add_paragraph(style=name);p.add_run(item["first"]);p.add_run(item["last"]).bold=False
        elif kind=="import":
            idx=len(imports)+1;rid=f"rImport{idx}";path=f"import{idx}.html"
            imports[rid]=(path,f"<html><body><p>{escape(s)}</p></body></html>".encode())
            imp=word_element("altChunk");imp.set(qn("r:id"),rid);doc._element.body.insert_element_before(imp,"w:sectPr")
        elif kind=="link":
            p=doc.add_paragraph();link=word_element("hyperlink")
            link.set(qn("r:id"),doc.part.relate_to(item["href"],RT.HYPERLINK,is_external=True))
            for i, word in enumerate(item["segments"]):
                r=word_element("r")
                if alternate and i:
                    props=word_element("rPr");props.append(word_element("i"));r.append(props)
                t=word_element("t");t.set(qn("xml:space"),"preserve"); t.text=word;r.append(t);link.append(r)
            p._p.append(link)
        elif kind=="styled":
            p=doc.add_paragraph()
            a,b,c=item["segments"];p.add_run(a).italic=True;p.add_run(b).bold=True;p.add_run(c).underline=True
        elif kind=="break":
            p=doc.add_paragraph(item["segments"][0]);p.add_run().add_break(WD_BREAK.PAGE);p.add_run(item["segments"][1])
        elif kind=="note":
            p=doc.add_paragraph(item["left"])
            p.add_run()._r.append(word_element("footnoteReference",id=item["note_id"]))
            p.add_run(item["right"])
        else:
            p=doc.add_paragraph()
            if alternate:
                p.add_run(s[:1]);p.add_run(s[1:])
            else:p.add_run(s)
    out=BytesIO();doc.save(out)
    def package(parts):
        if imports:
            refs=ET.fromstring(parts["word/_rels/document.xml.rels"])
            ct=ET.fromstring(parts["[Content_Types].xml"])
            for rid,(path,html) in imports.items():
                ET.SubElement(refs,f"{{{PKG}}}Relationship",Id=rid,Type=OFFICE+"/aFChunk",Target=path)
                ET.SubElement(ct,f"{{{CTYPE}}}Override",PartName="/word/"+path,ContentType="text/html")
                parts["word/"+path]=html
            parts["word/_rels/document.xml.rels"]=ET.tostring(refs);parts["[Content_Types].xml"]=ET.tostring(ct)
        if not notes:return
        refs=ET.fromstring(parts["word/_rels/document.xml.rels"])
        ET.SubElement(refs,f"{{{PKG}}}Relationship",Id="rIdFootnote",Type=OFFICE+"/footnotes",Target="footnotes.xml")
        parts["word/_rels/document.xml.rels"]=ET.tostring(refs)
        ct=ET.fromstring(parts["[Content_Types].xml"])
        ET.SubElement(ct,f"{{{CTYPE}}}Override",PartName="/word/footnotes.xml",ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml")
        parts["[Content_Types].xml"]=ET.tostring(ct)
        blocks="".join(f'<w:footnote w:id="{n["id"]}"><w:p><w:r><w:t>{escape(n["text"])}</w:t></w:r></w:p></w:footnote>' for n in notes)
        parts["word/footnotes.xml"]=f'<w:footnotes xmlns:w="{W}">{blocks}</w:footnotes>'.encode()
    return stable_package(out.getvalue(),package)


def _odt(events,notes,alternate):
    from odf import opendocument, style, table, text
    doc=opendocument.OpenDocumentText()
    marks={}
    for name,attr in [("Bold",{"fontweight":"bold"}),("Italic",{"fontstyle":"italic"}),("Underline",{"textunderlinestyle":"solid"})]:
        st=style.Style(name=name,family="text");st.addElement(style.TextProperties(**attr));doc.styles.addElement(st);marks[name]=st
    enum=text.ListStyle(name="Numbering")
    enum.addElement(text.ListLevelStyleNumber(level="1",numformat="1",numsuffix="."))
    doc.styles.addElement(enum)
    master=style.MasterPage(name="Default",pagelayoutname="Geometry")
    layout=style.PageLayout(name="Geometry");layout.addElement(style.PageLayoutProperties(pagewidth="21cm",pageheight="29.7cm"))
    doc.automaticstyles.addElement(layout);doc.masterstyles.addElement(master)
    side={}
    mapping={n["id"]:n["text"] for n in notes}
    listing=None
    for item in events:
        kind,s=item["kind"],item["text"]
        if kind=="h":doc.text.addElement(text.H(outlinelevel=item["level"],text=s))
        elif kind=="li":
            if item["start"] or listing is None:listing=text.List(stylename=enum);doc.text.addElement(listing)
            li=text.ListItem();li.addElement(text.P(text=s));listing.addElement(li)
        elif kind in {"header","footer"}:
            if kind not in side:
                side[kind]=style.Header() if kind=="header" else style.Footer();master.addElement(side[kind])
            side[kind].addElement(text.P(text=s))
        elif kind=="table":
            tab=table.Table(name="Table"+str(len(doc.text.childNodes)))
            tab.addElement(table.TableColumn(numbercolumnsrepeated=max(map(len, item["rows"]))))
            for row in item["rows"]:
                tr=table.TableRow()
                for val in row:
                    cell=table.TableCell(valuetype="string");cell.addElement(text.P(text=val));tr.addElement(cell)
                tab.addElement(tr)
            doc.text.addElement(tab)
        else:
            p=text.P();doc.text.addElement(p)
            if kind=="link":
                a=text.A(href=item["href"]);p.addElement(a)
                for segment in item["segments"]:a.addElement(text.Span(text=segment))
            elif kind=="styled":
                for seg,mark in zip(item["segments"],("Italic","Bold","Underline")):
                    p.addElement(text.Span(stylename=marks[mark],text=seg))
            elif kind=="break":
                p.addText(item["segments"][0]);p.addElement(text.SoftPageBreak());p.addText(item["segments"][1])
            elif kind=="note":
                nid=item["note_id"];p.addText(item["left"])
                note=text.Note(id="ftn"+nid,noteclass="footnote");note.addElement(text.NoteCitation(text=nid))
                body=text.NoteBody();body.addElement(text.P(text=mapping[nid]));note.addElement(body);p.addElement(note);p.addText(item["right"])
            else:p.addText(s)
    out=BytesIO();doc.save(out)
    with ZipFile(BytesIO(out.getvalue())) as z:
        data=archive([(n,z.read(n),z.getinfo(n).compress_type) for n in z.namelist()])
    return data


def ids():
    return {f"{fmt}-{n:03}" for fmt in ("DOCX","ODT") for n in range(81,161)
            if not (fmt=="DOCX" and n in {81,89})} | {f"DOCX-{n:03}" for n in range(1,81) if n not in {1,9,17,25,33}} | {
                f"DOCX-{n}" for n in range(178,185)}


def build(key):
    fmt,num=key.split("-")
    if fmt == "DOCX" and int(num) >= 178:
        return word_boundary(key, int(num))
    def writer(units,alternate=False):
        events,notes=scheme((int(num)-1)//8,units)
        if alternate:
            from office_track_export import desktop_export, libreoffice_export
            if key in {"DOCX-016", "DOCX-056"}:
                data = independent_word_package(events)
            elif fmt == "DOCX" and (int(num) <= 80 or int(num) in {128, 152}):
                data = desktop_export(_word(events, notes, key == "DOCX-064"), "docx", "docx")
            elif fmt == "ODT":
                data = libreoffice_export(_word(events, notes, False), "docx", "odt")
            else:
                data = libreoffice_export(_odt(events, notes, False), "odt", "docx")
        else:
            data=(_word if fmt=="DOCX" else _odt)(events,notes,False)
        if int(num) % 8 == 0:
            verify_word_structure(fmt, (int(num)-1)//8, data)
        if alternate and key == "DOCX-104":
            # Writer inserts a literal tab between the note marker and its prose.
            with ZipFile(BytesIO(data)) as package:
                source = ET.fromstring(package.read("word/footnotes.xml"))
                for note in notes:
                    texts = source.xpath("//w:footnote[w:p//w:footnoteRef]/w:p/w:r/*", namespaces={"w":W})
                    tokens = [ET.QName(t).localname for t in texts if ET.QName(t).localname in {"tab", "t", "footnoteRef"}]
                    if tokens != ["footnoteRef", "tab", "t"] or texts[-1].text != note["text"]:
                        raise ValueError("Unexpected Writer footnote representation")
                    note["text"] = "\t" + note["text"]
        gold = {"events":events,"notes":notes}
        if fmt == "DOCX" and int(num) <= 80 and int(num) % 8 == 0:
            gold["producer"] = ("Independent OPC writer" if key in {"DOCX-016", "DOCX-056"} else "Microsoft Word") if alternate else "python-docx"
        return Case(key,data,"office-word",gold)
    return interact(key,writer)


def independent_word_package(events):
    """Construct structures which Word resolves or moves when saving an imported package."""
    from zipfile import ZIP_DEFLATED
    target = "content/imports/ledger.html"
    def paragraph(value):
        return '<w:p><w:r><w:t>'+escape(value)+'</w:t></w:r></w:p>'
    def table(contents):
        return ('<w:tbl><w:tblPr/><w:tblGrid><w:gridCol w:w="3600"/></w:tblGrid><w:tr><w:tc>'
                + contents + '</w:tc></w:tr></w:tbl>')
    blocks, html = [], None
    for event in events:
        value = event["text"]
        if event["kind"] == "import":
            blocks.append('<w:altChunk r:id="html"/>')
            html = value
        elif event["kind"] == "nested":
            control = ('<w:sdt><w:sdtPr><w:tag w:val="Summary"/><w:richText/></w:sdtPr><w:sdtContent>'
                       + table(paragraph(value)) + '</w:sdtContent></w:sdt>')
            blocks.append(table(paragraph("Start "+value) + control + paragraph("End "+value)))
        else:
            blocks.append(paragraph(value))
    def rel(kind, ident, path):
        return (f'<Relationships xmlns="{PKG}"><Relationship Id="{ident}" '
                f'Type="{OFFICE}/{kind}" Target="{path}"/></Relationships>')
    parts = {
        "[Content_Types].xml": f'<Types xmlns="{CTYPE}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="html" ContentType="text/html"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": rel("officeDocument", "main", "word/document.xml"),
        "word/document.xml": f'<w:document xmlns:w="{W}" xmlns:r="{OFFICE}"><w:body>{"".join(blocks)}<w:sectPr/></w:body></w:document>',
    }
    if html is not None:
        parts["word/_rels/document.xml.rels"] = rel("aFChunk", "html", "/" + target)
        parts[target] = "<html><body><section><p>" + escape(html) + "</p></section></body></html>"
    return archive([(name, value.encode(), ZIP_DEFLATED) for name, value in parts.items()])


def word_boundary(key, n):
    from docx.shared import Inches
    events, notes = [], []
    doc = Document()
    if n == 180:
        events = [{"kind": "note", "text": "Closing entry 047", "left": "Closing entry 047", "right": "", "note_id": "17"}]
        notes = [{"id": "17", "text": "Final balance confirmed"}]
    elif n == 182:
        events = [{"kind": "table", "text": "", "rows": [["Amount", "47"]]},
                  {"kind": "li", "text": "Pay by Friday", "start": True}]
    elif n == 179:
        section = doc.sections[0]
        section.different_first_page_header_footer = True
        section.header.paragraphs[0].text = "Quarterly ledger"
        doc.add_paragraph("Opening page")
        doc.add_paragraph("Second page").paragraph_format.page_break_before = True
        events = [{"kind": "p", "text": "Opening page"}, {"kind": "p", "text": "Second page"},
                  {"kind": "header", "text": "Quarterly ledger", "section": 1, "variant": "default", "different_first_page": True}]
    elif n == 181:
        p = doc.add_paragraph()
        p._p.get_or_add_pPr().append(word_element("bidi"))
        r = p.add_run("رصيد الحساب ")
        r.font.rtl = True
        p.add_run("AC-0047").font.rtl = False
        events = [{"kind": "p", "text": "رصيد الحساب AC-0047"}]
    elif n == 183:
        from doc_story_track import field
        doc.add_paragraph("Ledger entry 47")
        field(doc.sections[0].footer.paragraphs[0], " PAGE ", "1")
        events = [{"kind": "p", "text": "Ledger entry 47"}, {"kind": "footer", "text": "1"}]
    elif n == 184:
        doc.sections[0].page_height = Inches(7)
        doc.add_paragraph("Closing entries")
        heading = doc.add_heading("Settlement", 2)
        heading.paragraph_format.space_before = Inches(4)
        heading.paragraph_format.keep_with_next = False
        doc.add_paragraph("Due on Friday").paragraph_format.page_break_before = True
        events = [{"kind": "p", "text": "Closing entries"}, {"kind": "h", "text": "Settlement", "level": 2},
                  {"kind": "p", "text": "Due on Friday"}]
    if n in (180,182):
        data = _word(events, notes, False)
    else:
        out = BytesIO()
        doc.save(out)
        data = stable_package(out.getvalue(), (lambda parts: parts.pop("word/document.xml")) if n == 178 else None)
    if n == 178:
        return Case(key, data, "error", [422, "damaged"], "failed")
    return Case(key, data, "office-word", {"events": events, "notes": notes})


def verify_word_structure(fmt, group, data):
    """Reject exports that flattened the target feature into ordinary text."""
    from lxml import etree
    with ZipFile(BytesIO(data)) as package:
        if fmt == "DOCX" and group < 10:
            doc = etree.fromstring(package.read("word/document.xml"))
            tests = [
                "//w:p[w:del/following-sibling::w:ins]",
                "//w:tc/w:sdt/w:sdtContent/w:tbl",
                "//w:sectPr[w:titlePg and w:headerReference[@w:type='first'] and w:headerReference[@w:type='default']]",
                "//w:p[w:commentRangeStart]/following-sibling::w:p[w:commentRangeEnd]",
                "//w:p[w:pPr/w:pStyle]/w:r/w:rPr/w:b[@w:val='0' or @w:val='false']",
                "//w:p/w:pPr/w:numPr/w:numId",
                "//w:body/w:altChunk[preceding-sibling::w:p and following-sibling::w:p]",
                "//w:hyperlink[count(w:r) >= 2]",
                "//w:tbl[count(w:tr/w:trPr/w:tblHeader) = 2]",
                "//w:tc/w:tcPr/w:vMerge[@w:val='restart']/ancestor::w:tr/following-sibling::w:tr/w:tc/w:tcPr/w:vMerge",
            ]
            if not doc.xpath(tests[group], namespaces={"w": W}):
                raise ValueError(f"DOCX producer lost native feature for group {group}")
            if group == 5 and b"startOverride" not in package.read("word/numbering.xml"):
                raise ValueError("Numbering override missing from DOCX")
            if group == 6:
                import posixpath
                rels = etree.fromstring(package.read("word/_rels/document.xml.rels"))
                rel, = [r for r in rels if r.get("Type", "").endswith("/aFChunk")]
                name = posixpath.normpath(posixpath.join("word",rel.get("Target"))).lstrip("/")
                if "Imported North47" not in BeautifulSoup(package.read(name), "html.parser").get_text():
                    raise ValueError("HTML import lost its source content")
            return
        members = [n for n in package.namelist() if n.endswith(".xml") and
                   (n in {"styles.xml", "content.xml"} if fmt == "ODT" else n.startswith("word/"))]
        nodes = [node for name in members for node in etree.fromstring(package.read(name)).iter()
                 if isinstance(node.tag, str)]
    names = {etree.QName(n).localname for n in nodes}
    values = {etree.QName(k).localname: set() for n in nodes for k in n.attrib}
    for node in nodes:
        for k, v in node.attrib.items():
            values[etree.QName(k).localname].add(v)
    if fmt == "ODT":
        structures = {10: {"h"}, 11: {"list", "list-item"}, 12: {"note", "note-body"},
                      13: {"table-cell"}, 14: {"span"}, 15: {"header"}, 16: {"a"},
                      17: {"table"}, 18: set(), 19: {"h"}}
        page_break = "soft-page-break" in names or "page" in values.get("break-before", set()) | values.get("break-after", set())
    else:
        structures = {10: {"pStyle"}, 11: {"numPr"}, 12: {"footnoteReference", "footnote"},
                      13: {"tc"}, 14: {"rPr"}, 15: {"hdr"}, 16: {"hyperlink"},
                      17: {"tbl"}, 18: set(), 19: {"pStyle"}}
        page_break = "pageBreakBefore" in names or "page" in values.get("type", set())
    if not structures[group] <= names or (group == 18 and not page_break):
        raise ValueError(f"The {fmt} producer omitted the structure for group {group}")


def check(case,elements,reference):
    events=case.gold["events"]; notes=case.gold["notes"]
    body=[]; extras=[]; recovered_notes=[]; endnotes=[]; comments=[]
    for e in elements:
        typ,part=e.get("type",""),e.get("part","")
        if "comment_id" in e:
            comments.append(e);continue
        if typ in {"Header","Footer"} or "header" in part or "footer" in part:
            side="header" if typ=="Header" or "header" in part else "footer"; extras.append([side,e["text"]]);continue
        if part=="footnote" or part.endswith("footnotes.xml"):
            recovered_notes.append(e["text"]);endnotes.append(str(e.get("note_id")));continue
        if typ=="PageBreak":continue
        if e.get("text") or "rows" in e:body.append(e)
    needed=[]
    for item in events:
        k,s=item["kind"],item["text"]
        if k in {"header","footer","first_header"}:continue
        if k=="nested":
            needed.extend({"kind": "table","text": "","rows": [[text_]],"depth": d} for text_,d in [("Start "+s,0),(s,1),("End "+s,0)])
        elif k=="comment":
            needed.extend([{"kind": "comment_start","text": "Start "+s+" here","comment": item["comment"]},{"kind": "comment_end","text": "End "+s,"comment": item["comment"]}])
        else:needed.append(item)
    # LibreOffice can store the second fragment in a paragraph with a native page-break-before style.
    for index,item in enumerate(needed):
        if item["kind"]=="break" and index+1<len(body):
            left,right=body[index:index+2]
            if right.get("page_break_before") and [left["text"],right["text"]]==item["segments"]:
                body[index:index+2]=[dict(left,text=left["text"]+"\n"+right["text"])]
    result={"header/footer role and text": sorted(extras)==sorted([("header" if e["kind"]=="first_header" else e["kind"]),e["text"]] for e in events if e["kind"] in {"header","footer","first_header"}),
            "ordered visible blocks":len(body)==len(needed)}
    if any(e["kind"]=="first_header" for e in events):
        first={e["text"] for e in events if e["kind"]=="first_header"}
        if reference: found={e["text"] for e in elements if e.get("metadata",{}).get("header_footer_type") in {"first_page","first"}}
        else:
            found={e["text"] for e in elements if e.get("story_role")=="header" and
                   any(ref["variant"]=="first" and ref["different_first_page"] for ref in e.get("section_references",[]))}
        result["first-page header identity"]=first==found
    for event in events:
        if "variant" in event:
            fields = {k: event[k] for k in ("section", "variant", "different_first_page")}
            result["header section and first-page policy"] = any(
                e["text"] == event["text"] and fields in e.get("section_references", []) for e in elements)
    if any(e["kind"]=="comment" for e in events):
        result["comment bodies"]= [e["text"] for e in comments]==[e["comment"] for e in events if e["kind"]=="comment"]
    note_ids = {}
    if notes:
        result["note text and ownership"] = (recovered_notes == [n["text"] for n in notes]
                                             and len(set(endnotes)) == len(notes)
                                             and all(v not in {"", "None"} for v in endnotes))
        # Binary writers and independent Office exporters may renumber internal IDs.
        # Check the callout against its own recovered note at the labelled position.
        note_ids = {n["id"]: identifier for n, identifier in zip(notes, endnotes)}
    for i,(e,expected) in enumerate(zip(body,needed)):
        k=expected["kind"]; text_=e["text"];meta=e.get("metadata",{})
        match=text_==expected["text"]
        if k in {"table","header_table","merge_table"}:
            rows=e.get("rows")
            if reference:
                dom=BeautifulSoup(meta.get("text_as_html",""),"html.parser")
                rows=[[c.get_text() for c in r.find_all(["td","th"],recursive=False)] for r in dom.find_all("tr")]
            match = rows==expected["rows"]
            if "depth" in expected:match &= e.get("table_depth",0)==expected["depth"]
            if k=="header_table":
                if reference:match &= len(dom.select("tr > th"))==2
                else:match &= [(s["row"],s["column"]) for s in e.get("cell_structure",[]) if s.get("header")]==[(0,0),(1,0)]
            if k=="merge_table":
                if reference:match &= bool(dom.select('[rowspan="2"]'))
                else: match &= [sp["value"] for sp in e.get("spans",[]) if sp["kind"]=="vMerge"]==["restart","continue"]
        elif k=="h":
            level=meta.get("category_depth",-1)+1 if reference else e.get("level")
            match &= e["type"] in {"heading","Title"} and level==expected["level"]
        elif k=="li":
            ordinal=expected.get("ordinal", 1 if expected["start"] else 2)
            match=e["type"] in {"ListItem","list_item"} and text_ in {expected["text"],f"{ordinal}. "+expected["text"]}
            if e.get("list_ordinal") is not None:match &= e["list_ordinal"]==ordinal
            if "ordinal" in expected:
                match &= (e.get("list_ordinal") == ordinal or text_.startswith(f"{ordinal}. "))
        elif k=="link":
            if reference:
                urls=meta.get("link_urls") or []
                match &= set(urls)=={expected["href"]}
            else:match &= "".join(r["text"] for r in e.get("runs",[]) if r.get("href")==expected["href"])==expected["text"]
        elif k=="note":
            if not reference:match &= e.get("footnote_ids", []) == [note_ids.get(expected["note_id"])]
        elif k=="revision":
            runs = e.get("runs", [])
            if not reference:
                # The frozen source text excludes generated revision separators.
                match = (text_ == expected["old"] + " → " + expected["new"]
                         and len(runs) == 3 and runs[1] == {"role": "revision_boundary", "text": " → "})
                runs = runs[::2]
                match &= "".join(r["text"] for r in runs) == expected["text"]
            match &= [[r["text"],r.get("marks",[])] for r in runs]==[[expected["old"],["deletion"]],[expected["new"],["insertion"]]]
        elif k=="reset":
            if reference:
                match &= meta.get("emphasized_text_contents",[])==[expected["first"]]
            else:match &= [r["text"] for r in e.get("runs",[]) if "bold" in r.get("marks",[])]==[expected["first"]]
        elif k in {"comment_start","comment_end"}:
            annotated=[c.get("comment_id") for c in comments if c["text"]==expected["comment"]]
            match &= bool(annotated) and any(c in annotated for r in e.get("runs",[]) for c in r.get("comment_ids",[]))
        result[f"block {i+1}: {k}"] = match
    return result
