"""Compound Office files with independently labelled values and source ownership."""

from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from fieldwork_track import fact
from pilot import stable_package, word_element
from wave_805_text import CLOSE, VALUES


def word(fmt, feature, variant):
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.oxml import parse_xml
    from doc_story_track import field, notes_package
    from next_wave_office import save_docx
    from office_track_export import desktop_export
    from office_track_word import W

    value = VALUES[variant]
    doc = Document()
    facts, stories, marks, excluded = [], [], [], []
    notes = {}
    if feature == 0:
        body = doc.add_paragraph("Decision: ")
        field(body, ' MERGEFIELD PrivateDraftCode ', value)
        body.add_run(" / 000087")
        facts.append(fact("Decision: "+value+" / 000087"))
        excluded.append("PrivateDraftCode")
    elif feature == 1:
        rows = [["Receiving", " ", "Lot"], [value, "", "000087"]]
        table = doc.add_table(rows=2, cols=3)
        for row, values in zip(table.rows, rows):
            for cell, text in zip(row.cells, values):
                cell.text = text
        if fmt == "DOC":
            rows[0][1] = ""
        facts.append(fact(rows=rows))
    elif feature == 2:
        doc.add_heading("Intake verification", level=2)
        doc.add_paragraph("Earlier route description")
        doc.add_heading(value, level=4)
        facts.extend([fact("Intake verification", level=2), fact("Earlier route description"), fact(value, level=4)])
    elif feature == 3:
        p = doc.add_paragraph("Shipment ")
        p.add_run(value).italic = True
        p.add_run(" / ")
        p.add_run("0087").font.strike = True
        facts.append(fact(f"Shipment {value} / 0087"))
        marks.extend([{"text": value, "marks": ["italic"]}, {"text": "0087", "marks": ["strikethrough"]}])
    elif feature == 4:
        doc.sections[0].footer.paragraphs[0].text = value + " receiving"
        doc.add_paragraph(value)
        second = doc.add_section(WD_SECTION.NEW_PAGE)
        second.footer.is_linked_to_previous = False
        second.footer.paragraphs[0].text = value + " approval"
        role = {"part": "footer"} if fmt == "DOC" else {"story_role": "footer"}
        stories.extend([fact(value+" receiving", **role), fact(value+" approval", **role)])
        facts.append(fact(value))
    elif feature == 5:
        p = doc.add_paragraph("Receipt "+value)
        if fmt == "DOCX":
            doc.add_comment(p.runs[0], "Checked arrival serial", author="QC desk", initials="QC")
            stories.append(fact("Checked arrival serial", part="word/comments.xml", author="QC desk"))
        else:
            p.add_run()._r.append(word_element("footnoteReference", id="8"))
            notes = {"footnote": [(8,"Checked arrival serial")]}
            stories.append(fact("Checked arrival serial", part="footnote"))
        facts.append(fact("Receipt "+value, contains=True))
    elif feature == 6:
        p = doc.add_paragraph(value)
        p.add_run("4").font.subscript = True
        p.add_run(" labelled")
        facts.append(fact(value+"4 labelled"))
        marks.append({"text": "4", "marks": ["subscript"]})
    elif feature == 7:
        p = doc.add_paragraph(value)
        p.add_run("\t0087\tSigned")
        facts.append(fact(value+"\t0087\tSigned"))
    elif feature == 8:
        p = doc.add_paragraph("Source approval")
        shape = parse_xml(f'<w:pict xmlns:w="{W}" xmlns:v="urn:schemas-microsoft-com:vml"><v:rect id="ApprovalPanel" '
                          'style="position:absolute;margin-left:90pt;margin-top:40pt;width:170pt;height:36pt">'
                          f'<v:textbox><w:txbxContent><w:p><w:r><w:t>{escape(value)}</w:t></w:r></w:p>'
                          '</w:txbxContent></v:textbox></v:rect></w:pict>')
        p.add_run()._r.append(shape)
        facts.extend([fact("Source approval", contains=True), fact(value, contains=True, same_element=True)])
    else:
        p = doc.add_paragraph(value)
        p.add_run().add_break()
        p.add_run("Revised manifest / 0087")
        facts.append(fact(value+"\nRevised manifest / 0087"))
    doc.add_paragraph(CLOSE)
    facts.append(fact(CLOSE))
    data = save_docx(doc)
    if notes:
        data = stable_package(data, lambda parts: notes_package(parts, notes))
    if fmt == "DOC":
        data = desktop_export(data, "docx", "doc")
    return data, ("Cached merge field and trailing source reference", "Blank worksheet-style cell",
        "Heading level after prose", "Italic and struck source runs separated by a plain delimiter",
        "Same footer anchor with different section text", "An annotated receiving paragraph",
        "Subscript within an ordinary source paragraph", "Literal tabs between related data",
        "Source approval and nearby text box", "Manual break followed by a version record"
    )[feature], "python-docx" + (" exported in Microsoft Word" if fmt == "DOC" else ""), {
        "facts": facts, "story_facts": stories, "marked_runs": marks, "absent": excluded}


def odt(fmt, feature, variant):
    from odf_track import cell, grid, package, para

    value, token = VALUES[variant], escape(VALUES[variant])
    labels, marks, master = [], [], ""
    if feature == 0:
        source = grid(cell(token) + cell("", 'table:number-columns-repeated="2"') + cell("0087"), "Intake")
        labels.append(fact(rows=[[value, "", "", "0087"]]))
    elif feature == 1:
        source = para('Accepted <text:span text:style-name="Emphasis">'+token+'</text:span> at intake')
        labels.append(fact(f"Accepted {value} at intake"))
        marks.append({"text": value, "marks": ["bold"]})
    elif feature == 2:
        source = f'<text:h text:outline-level="4">{token}</text:h>{para("Ordinary worksheet comment")}'
        labels += [fact(value, level=4), fact("Ordinary worksheet comment")]
    elif feature == 3:
        source = para(f'<text:a xlink:href="#receiving">{token}</text:a> signed')
        labels.append(fact(value+" signed"))
        marks.append({"text": value, "href": "#receiving"})
    elif feature == 4:
        source = para(f'{token}<text:s text:c="2"/>00<text:tab/>87<text:line-break/>Confirmed')
        labels.append(fact(value+"  00\t87\nConfirmed"))
    elif feature == 5:
        source = para(token)
        labels.append(fact(value))
        master = f'<style:footer>{para("Closed "+token)}</style:footer>'
    elif feature == 6:
        source = para(f'{token}<text:note text:id="w8" text:note-class="footnote"><text:note-citation>8</text:note-citation>'
                      f'<text:note-body>{para("Authority record")}</text:note-body></text:note>')
        labels += [fact(value, footnote_ids=["w8"]), fact("Authority record", note_id="w8", citation="8")]
    elif feature == 7:
        source = (f'<text:list text:style-name="Ordinal" xml:id="first"><text:list-item text:start-value="{variant+3}">'
                  f'{para(token)}</text:list-item></text:list>{para("Manual review")}'
                  '<text:list text:style-name="Ordinal" text:continue-list="first">'
                  f'<text:list-item>{para("Approved in sequence")}</text:list-item></text:list>')
        labels += [fact(value,list_ordinal=variant+3), fact("Manual review"), fact("Approved in sequence",list_ordinal=variant+4)]
    elif feature == 8:
        source = grid(cell(token,'table:number-columns-repeated="3"')+cell("Approved"), " repeated ")
        labels.append(fact(rows=[[value,value,value,"Approved"]]))
    else:
        source = para(f'{token}<text:line-break/>verified') + para(token)
        labels += [fact(value+"\nverified"), fact(value)]
    labels.append(fact(CLOSE))
    if master:
        labels.append(fact("Closed "+value, part="footer"))
    return package(fmt,source+para(CLOSE),master,{}), ("Repeated blank cells within a row", "Named text style in a decision",
        "Deep authored outline", "Local link binds the source label", "Multiple explicit OpenDocument whitespace controls",
        "Repeated body/footer owner", "Footnote and native citation", "List continued after intervening review",
        "Repeated populated columns at one owner", "Soft break and repeated prose label"
    )[feature], "Authored OpenDocument text package", {"facts": labels, "marked_runs": marks}


def sheet(fmt, feature, variant):
    from openpyxl.utils import get_column_letter
    from office_track_sheets import Grid, legacy_encoder, ods, xlsx

    value = VALUES[variant]
    title = ("Dispatch", "Dépôt", "納入", "Archive & issue", "Totals 0087")[variant]
    row, col = ((5,2),(8,8),(41,24),(126,53),(238,95))[variant]
    book = Grid()
    book.cell(title,1,1,"Regional parts register")
    book.cell(title,row,col,value)
    if feature == 0:
        book.cell(title,row,col+1,"000087")
        book.cell(title,row,col+4,"Accepted panel")
    elif feature == 1:
        book.cell(title,row,col+1,87+variant,display=f"Lot {87+variant:04d}",format='"Lot "0000')
        book.cell(title,row,col+2,f"Lot {87+variant:04d}")
    elif feature == 2:
        book.cell(title,row,col+1,0)
        book.cell(title,row+2,col,-18-variant)
    elif feature == 3:
        cols = get_column_letter(col), get_column_letter(col+2)
        book.merges[title] = [f"{cols[0]}{row}:{cols[1]}{row+1}"]
        book.cell(title,row,col+3,"After the merged band")
    elif feature == 4:
        book.cell(title,row+1,col,value)
        book.cell("Archive",row,col,value)
        book.cell("Archive",row+2,col+1,CLOSE)
    elif feature == 5:
        book.cell(title,row,col+1,value+"\nConfirmed later")
        book.cell(title,row,col+2,"Confirmed later")
    elif feature == 6:
        book.cell(title,row,col+1,date(2025,9,variant+2))
        book.cell(title,row,col+2,f"2025-09-0{variant+2}")
    elif feature == 7:
        book.cell(title,row,col+1," "+value+"\u00a0")
        book.cell(title,row,col+2,value)
    elif feature == 8:
        book.cell(title,row,col+1,10000.125+variant,format="#,##0.000")
        book.cell(title,row,col+2,f"{10000.125+variant:.3f}")
    else:
        book.cell(title,row+1,col+9,"Confirmed suffix")
        book.cell(title,row+2,col,"000089")
    if fmt == "XLSX":
        data, producer = xlsx(book,bool(variant%2)), ("XlsxWriter" if variant%2 else "openpyxl")
    elif fmt == "ODS":
        data, producer = ods(book,bool(variant%2)), "Authored ODS worksheet source"
    else:
        data, producer = legacy_encoder(book,fmt,fmt=="XLS" or bool(variant%2)), ("xlwt BIFF8" if fmt=="XLS" else "SheetJS BIFF12")
    return data, ("Physical gaps in sheet coordinate order", "Padded numeric number format beside a matching label",
        "Zero and negative quantities in sparse storage", "A merged area spanning rows and columns",
        "Repeated data on two worksheet owners", "Multiline and unbroken neighbors",
        "True calendar date beside a date-like string", "Significant whitespace in worksheet cells",
        "Unrounded numeric value and string representation", "Later populated sparse cell and further row"
    )[feature], producer, {"grid": book.facts(fmt)}


def deck(fmt,feature,variant):
    from markup_track_ppt import b64, encode
    from odf_track import cell, frame, grid, package, para, textbox

    value = VALUES[variant]
    safe = escape(value)
    host = f"Control zone {variant+1}"
    note = "Receiving witness is on record"
    second_label = "Final dispatch slide"
    visibility = {"slide": 2 if feature==7 else 1, **({"slide_name": host} if fmt=="ODP" else {})}
    marked = []
    rows = [["",value,"0087"]] if feature==2 else [[value,"12"],["Separate owner","19"]]
    if fmt == "PPT":
        cmd, text = [
            ("title",value), ("group",value+"\n"+note), ("table","\t"+value+"\t0087"), ("bullet",value),
            ("p",value), ("p",value), ("table",value+"\t12"), ("p",value), ("title","Signed "+value), ("p",value),
        ][feature]
        recipe = ["slide",cmd+"\t"+b64(text)]
        if feature == 4:
            recipe.append("p\t"+b64(note))
        if feature == 5:
            recipe.append("p\t"+b64("Confirmed "+value))
        if feature == 6:
            recipe.append("table\t"+b64("Separate owner\t19"))
        recipe.append("slide")
        if feature == 9:
            recipe.append("p\t"+b64(value))
        recipe.append("p\t"+b64(second_label))
        if feature == 7:
            recipe.append("reorder")
        data,producer = encode("\n".join(recipe)),"Apache POI HSLF"
    elif fmt == "ODP":
        def box(content):
            return frame(textbox(para(content)))
        contents = [
            frame(textbox(para(safe)),extra='presentation:class="title"'),
            f"<draw:g>{box(safe)}{box(note)}</draw:g>",
            grid(cell("")+cell(safe)+cell("0087"),"Dispatch"),
            frame(textbox(f'<text:list text:style-name="Ordinal"><text:list-item>{para(safe)}</text:list-item></text:list>')),
            box(safe)+f"<presentation:notes>{box(note)}</presentation:notes>",
            box(safe)+box(f'<text:span text:style-name="Emphasis">Confirmed {safe}</text:span>'),
            '<table:table table:name="Dispatch"><table:table-row>'+cell(safe)+cell("12")+"</table:table-row>"
            "<table:table-row>"+cell("Separate owner")+cell("19")+"</table:table-row></table:table>",
            box(safe), box("Signed "+safe), box(safe),
        ][feature]
        p1=f'<draw:page draw:name="{host}">{contents}</draw:page>'
        p2='<draw:page draw:name="Final">'+(box(safe) if feature==9 else "")+box(second_label)+"</draw:page>"
        data,producer=package(fmt,p2+p1 if feature==7 else p1+p2,"",{}),"Native ODP presentation source"
    else:
        from pptx import Presentation
        from pptx.util import Inches

        deck=Presentation()
        p1=deck.slides.add_slide(deck.slide_layouts[5 if feature==0 else 6])
        p2=deck.slides.add_slide(deck.slide_layouts[6])

        def box(shapes,content,top=1):
            obj=shapes.add_textbox(Inches(1),Inches(top),Inches(7),Inches(.7))
            obj.text=content
            return obj.text_frame.paragraphs[0].runs[0]
        if feature==0:
            p1.shapes.title.text=value
        elif feature==1:
            shapes=p1.shapes.add_group_shape().shapes
            box(shapes,value)
            box(shapes,note,2)
        elif feature in {2,6}:
            table=p1.shapes.add_table(len(rows),len(rows[0]),Inches(1),Inches(1),Inches(7),Inches(1)).table
            for r,line in enumerate(rows):
                for c,text in enumerate(line):
                    table.cell(r,c).text=text
        else:
            box(p1.shapes,"Signed "+value if feature==8 else value)
            if feature==3:
                box(p1.shapes,"Checklist item completed",2)
            elif feature==4:
                p1.notes_slide.notes_text_frame.text=note
            elif feature==5:
                box(p1.shapes,"Confirmed "+value,2).font.bold=True
        if feature==9:
            box(p2.shapes,value)
        box(p2.shapes,second_label,2)
        if feature==7:
            ids=deck.slides._sldIdLst
            ids.insert(0,ids[-1])
        out=BytesIO()
        deck.save(out)
        data,producer=stable_package(out.getvalue()),"python-pptx"
    labels=[]
    if feature==7:
        labels.append(fact(second_label,slide=1))
    if feature in {2,6}:
        for table in ([[row] for row in rows] if fmt=="PPT" and feature==6 else [rows]):
            labels.append(fact(rows=table,**visibility))
    else:
        labels.append(fact("Signed "+value if feature==8 else value,**visibility))
    if feature in {1,4}:
        labels.append(fact(note,**visibility,**({"type":"speaker_notes"} if feature==4 and fmt!="PPT" else {})))
    elif feature==3 and fmt=="PPTX":
        labels.append(fact("Checklist item completed",**visibility))
    elif feature==5:
        labels.append(fact("Confirmed "+value,**visibility))
        if fmt!="PPT":
            marked.append({"text":"Confirmed "+value,"marks":["bold"]})
    elif feature==9:
        labels.append(fact(value,slide=2))
    if feature!=7:
        labels.append(fact(second_label,slide=2))
    return data, ("Opening slide title", "Group members and their common slide", "An empty leading slide table cell",
        "Checklist label within slide context", "Native notes or companion content", "Repeated fragment with independent formatting",
        "Rows or successive native tables on their owning slide", "Explicit reordering", "A prefixed signature label",
        "Same clause retained under two slides")[feature],producer,{"facts":labels,"marked_runs":marked}


def msg(fmt, feature, variant):
    from office_track_msg import message

    value=VALUES[variant]
    subject=f"Parts verification {variant+1}"
    body=value
    opts, extras={}, {}
    labels=[fact(subject,headers={"Subject":subject}),fact(value,part="body")]
    if feature==0:
        opts["recipients"]=[("Receiving","receiving@example.invalid"),(value,"archive@example.invalid")]
        labels.insert(1,fact(f"Recipients: Receiving <receiving@example.invalid>; {value} <archive@example.invalid>",label="Recipients"))
    elif feature==1:
        opts.update(html=f'<p><u>{escape(value)}</u></p><p>{CLOSE}</p>',alternate=variant==2)
        body="Earlier body"
        labels.append(fact(CLOSE,part="body"))
        extras.update(absent=[body],marked_runs=[{"text":value,"marks":["underline"]}])
    elif feature==2:
        body=value+"\r\n\r\n> Old release receipt\r\n\r\n"+CLOSE
        labels += [fact("> Old release receipt",type="quoted_reply"),fact(CLOSE)]
    elif feature==3:
        name=f"Validé réception {variant+1}.txt"
        opts["attachments"]=[(name,CLOSE.encode()),("region.txt",value.encode())]
        labels += [fact(CLOSE,source_path=[name]),fact(value,source_path=["region.txt"])]
    elif feature==4:
        opts["embedded"]=[("original.msg", "Previous approval", CLOSE)]
        labels.append(fact(CLOSE,source_path=["original.msg"]))
    elif feature==5:
        opts["attachments"]=[("first.txt",CLOSE.encode()),("missing.txt",b""),("later.txt",value.encode())]
        labels += [fact(CLOSE,source_path=["first.txt"]),fact(value,source_path=["later.txt"])]
        extras.update(status="partial", warning="missing.txt (empty)")
    elif feature==6:
        opts["attachments"]=[("stock.tsv",b"Owner\tNumber\r\nDispatch\t0087\r\n")]
        labels.append(fact(rows=[["Owner","Number"],["Dispatch","0087"]],source_path=["stock.tsv"]))
    elif feature==7:
        opts["attachments"]=[("stock.jsonl",b'{"stock":"0087"}\n')]
        labels.append(fact('{"stock":"0087"}',line=1,source_path=["stock.jsonl"]))
    elif feature==8:
        opts["headers"]="From: prior@example.invalid\r\nSubject: Superseded receipt\r\n"
        extras["absent"]=["Superseded receipt","prior@example.invalid"]
    else:
        body=value+"\r\n\r\n"+CLOSE
        labels.append(fact(CLOSE))
    return message(subject,body,verify=True,**opts), ("Native recipient properties", "Preferred marked HTML body",
        "Old reply filtered into its own block", "Multiple attachment labels and order", "Embedded Outlook item",
        "Empty attachment between valid records", "TSV through MAPI attachment data", "JSON Lines through MAPI attachment data",
        "Authoritative message properties beside preserved transport data", "Plain paragraph line endings"
    )[feature],"Native MAPI properties verified with olefile",{"facts":labels,**extras}


def wpd(fmt, feature, variant):
    from wp_structure_track import Document

    value=("Route 0087","Café 0517","Value ½ retained","Recheck & close","Write-off 00042")[variant]
    source=Document()
    source.paragraph("Opening stock reconciliation")
    if feature==0:
        source.table(["",value,"0087"])
    elif feature==1:
        source.heading(value,variant+1)
        source.paragraph("Written confirmation")
    elif feature==2:
        source.header("Printed header "+value)
        source.header("Printed footer "+value,sub=2)
    elif feature==3:
        source.note("Received "+value," at depot","Worksheet source "+value)
    elif feature==4:
        source.list_items("Signed "+value)
    elif feature==5:
        source.paragraph(value+" – 0087")
    elif feature==6:
        source.table(["Before\n"+value,"Separate account"])
    elif feature==7:
        source.paragraph(value)
        source.gold[-1]["type"] = "paragraph"
        source.heading(value,3)
    elif feature==8:
        source.header(value)
        source.paragraph(value+" on body stream")
    else:
        source.table([value,"Verified"])
        source.paragraph(CLOSE+" with confirmation")
    source.paragraph(CLOSE)
    entries=sorted(source.gold,key=lambda row: row.get("part") in {"header","footer","footnote"})
    facts=[fact(entry["text"] or None,**{k:v for k,v in entry.items() if k!="text"}) for entry in entries]
    return source.finish(),("Missing leading table cell","Heading before narrative confirmation","Two distinct page stories",
        "Native footnote between source text","Numbered receipt list","Extended punctuation after a label",
        "Two paragraphs within one table cell","Repeated label in body and heading","Packet header and related body value",
        "Table followed by a second confirmation")[feature],"Native WP6 file and source controls",{"facts":facts}


BUILDERS={"DOC":word,"DOCX":word,"ODT":odt,"ODS":sheet,"XLS":sheet,"XLSB":sheet,"XLSX":sheet,
          "PPT":deck,"PPTX":deck,"ODP":deck,"MSG":msg,"WPD":wpd}
