"""PDF source structures, visible page order and ordinary print artifacts."""

from dataclasses import replace
from io import BytesIO

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from fieldwork_track import fact
from fixtures import PairedCase


def dictionary(**fields):
    return DictionaryObject({NameObject("/" + key): value for key, value in fields.items()})


def scan(key, group, probe, alternate):
    from next_wave import specimen
    from next_wave_visual import labels, render

    owner = "FREIGHT TICKET"
    sequence = labels(probe)
    memory = BytesIO()
    document = Canvas(memory,pagesize=(540,640),invariant=1,pdfVersion=(1,7) if group == 21 else None)
    title = "Printed working record"
    expectations, excluded, edit = [], [], None
    page = 1

    def line(text, x=44, y=520, size=22):
        document.setFont("Helvetica",size)
        document.drawString(x,y,text)

    def mark(text, **attrs):
        expectations.append(fact(text, page=page, **attrs))

    def next_page():
        nonlocal page
        document.showPage()
        page += 1

    if probe in {1,6}:
        prefix = "Similar freight record" if probe==1 else "Printer proof generation"
        line(prefix,y=603)
        mark(prefix, contains=group in {3, 7, 23})
    if group == 1:
        line(title,y=570)
        document.setFillColorRGB(.12 if alternate else .04,.04,.04)
        document.rect(44,498,180,27,fill=1)
        document.setFillColorRGB(0,0,0)
        line(owner,y=465)
        mark(title)
        mark(owner)
        excluded=["WITHDRAWN ORIGINAL"]

        def edit(writer):
            writer.add_metadata({"/Subject":"WITHDRAWN ORIGINAL","/Keywords":"prior redacted proof"})
    elif group == 2:
        line("Released by clerk",y=547)
        document.rect(37,488,224,37,fill=0)
        line(owner,y=498)
        mark("Released by clerk")
        mark(owner)
        excluded=["Invisible draft note"]

        def edit(writer):
            annotation = dictionary(Type=NameObject("/Annot"),Subtype=NameObject("/Text"),
                                    Rect=ArrayObject(map(NumberObject,[330,490,345,505])),
                                    Contents=TextStringObject("Invisible draft note"), F=NumberObject(0))
            writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(annotation)])
    elif group == 3:
        line(owner,y=585)
        document.acroForm.textfield(name="displayed-number", value="PRINTED 47", x=45,y=420,
                                    width=220,height=31,borderWidth=1,forceBorder=True)
        line("Signed copy for filing",y=370)
        mark(owner, contains=probe in {1,6}, same_element=probe in {1,6})
        mark("Signed copy for filing")
        excluded=["SAVED 58" if not alternate else "SAVED 59"]

        def edit(writer):
            field = writer.pages[0]["/Annots"][0].get_object()
            field[NameObject("/V")] = TextStringObject(excluded[0])
            assert "/AP" in field
    elif group in {4,5}:
        document.beginForm("nameplate", 0, 0, 215, 72)
        line(owner,x=3,y=42)
        document.endForm()
        if group == 4:
            document.beginForm("stamped-record", 0, 0, 215, 72)
            document.doForm("nameplate")
            document.endForm()
        origins = [(50,485),(294,485)] if group==4 else [(90,308)]
        for index,(x,y) in enumerate(origins,1):
            document.saveState()
            document.translate(x,y)
            if group==5:
                document.rotate(90 if not alternate else 270)
            document.doForm("stamped-record" if group == 4 else "nameplate")
            document.restoreState()
        line("Ordinary summary",y=220)
        mark(owner,count=2 if group==4 else 1,contains=True)
        mark("Ordinary summary")
    elif group == 6:
        line(owner,y=520)
        document.saveState()
        region = document.beginPath()
        region.rect(25,320,245,122)
        document.clipPath(region,stroke=0,fill=0)
        line("VISIBLE INSPECTION",y=377)
        line("OUTSIDE CLIP",x=280,y=377)
        document.restoreState()
        mark(owner)
        mark("VISIBLE INSPECTION")
        excluded=["OUTSIDE CLIP"]
    elif group == 7:
        line(owner,y=585)
        document.saveState()
        document.translate(35,300)
        document.rotate(90)
        line("MARGIN COPY",x=0,y=0)
        document.restoreState()
        line("Ordinary horizontal copy",x=100,y=357)
        mark(owner, contains=probe in {1,6}, same_element=probe in {1,6})
        mark("Ordinary horizontal copy")
        mark("MARGIN COPY", contains=True)
    elif group == 8:
        text = "Verified dispatch 47" if not alternate else "Verified dispatch 51"
        utf16 = (b"\xfe\xff"+text.encode("utf-16-be")).hex()
        document.addLiteral(f"/Span <</ActualText <{utf16}>>> BDC")
        line(text)
        document.addLiteral("EMC")
        line("Printed continuation",y=470)
        mark(text)
        mark("Printed continuation")
    elif group == 9:
        from pathlib import Path
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        name = "ParityFixtureArial"
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(Path("C:/Windows/Fonts/arial.ttf"))))
        latin = "A-047"
        greek = "Α-058" if not alternate else "Α-062"
        document.setFont(name, 22)
        document.drawString(44, 520, latin)
        document.drawString(44, 455, greek)
        mark(latin)
        mark(greek)
    elif group == 10:
        line(owner)
        line("Lower note",y=424)
        mark(owner)
        mark("Lower note")

        def edit(writer):
            writer.pages[0][NameObject("/UserUnit")] = NumberObject(3 if alternate else 2)
    elif group == 11:
        line(owner)
        mark(owner)
        next_page()
        line("Unreferenced old revision")
        excluded=["Unreferenced old revision"]

        def edit(writer):
            hidden = writer.pages[1].indirect_reference
            del writer.pages[1]
            assert hidden.get_object() is not None and len(writer.pages)==1
    elif group == 12:
        art = ImageReader(render(["WAREHOUSE PLATE"],dimensions=(620,120)))
        for payment in ["Amount 47", "Amount 58"]:
            line(payment,y=550)
            document.drawImage(art,38,405,width=310,height=60)
            mark(payment)
            mark("WAREHOUSE PLATE",method="ocr")
            if page == 1:
                next_page()
    elif group in {13,20}:
        for table_index, values in enumerate((["Product", "Amount"], ["Pump", "47"], ["Pump", "58"])):
            y = 560 - 45*table_index
            line(values[0],x=46,y=y)
            line(values[1],x=310,y=y)
        if group == 20:
            for x in (42,280,490):
                document.line(x,448,x,586)
            for y in (448,490,535,586):
                document.line(42,y,490,y)
            mark(None, rows=[["Product","Amount"],["Pump","47"],["Pump","58"]])
        else:
            line("Separate amount 62", y=350, x=46)
            mark("47", contains=True)
            mark("58", contains=True)
            mark("Separate amount 62", contains=True)
    elif group == 14:
        from PIL import ImageFont

        grid = Image.new("RGB", (850, 790), "white")
        sheet = ImageDraw.Draw(grid)
        header = Image.new("RGB", (250, 62), "white")
        header_draw = ImageDraw.Draw(header)
        font = ImageFont.truetype("arial.ttf", 40)
        header_draw.text((12, 7), "BAY INDEX", fill="black", font=font)
        grid.paste(header.rotate(90 if not alternate else 270, expand=True), (88, 83))
        for x in (68, 210, 530, 776):
            sheet.line((x, 42, x, 635), fill="black", width=3)
        for y in (42, 349, 487, 635):
            sheet.line((68, y, 776, y), fill="black", width=3)
        values = ["CLEAR PANEL", "COUNT 047"]
        for index, text in enumerate(values):
            sheet.text((245, 372 + index * 139), text, fill="black", font=font)
        document.drawImage(ImageReader(grid), 21, 115, width=498, height=454)
        mark("BAY INDEX", contains=True, method="ocr")
        mark(values[0], contains=True, method="ocr", same_element=True)
        mark(values[1], contains=True, method="ocr", same_element=True)
    elif group == 15:
        image = render(["VISIBLE CODE 417"],dimensions=(740,390))
        brush = ImageDraw.Draw(image)
        for x in range(45,412,8):
            brush.line((x,130,x,200), fill="black", width=2 if x%3 else 3)
        brush.text((44,248),"VALIDATED",font_size=45,fill="black")
        document.drawImage(ImageReader(image),25,300,width=440,height=230)
        mark("VISIBLE CODE 417",contains=True,method="ocr")
        mark("VALIDATED",contains=True,method="ocr",same_element=True)
    elif group == 16:
        line("Separate marginal citation",y=555)
        line(owner,y=469)
        line("Printed supporting footnote",y=110)
        mark("Separate marginal citation")
        mark(owner)
        mark("Printed supporting footnote")
    elif group == 17:
        document.setPageSize((760,470))
        line(owner,x=38,y=374)
        line("RIGHT PANEL",x=434,y=374)
        mark(owner,contains=True)
        mark("RIGHT PANEL",contains=True,same_element=True)
        next_page()
        document.setPageSize((760,470))
        line("NEXT LEFT PANEL",x=38,y=374)
        line("NEXT RIGHT PANEL",x=434,y=374)
        mark("NEXT LEFT PANEL",contains=True)
        mark("NEXT RIGHT PANEL",contains=True,same_element=True)
    elif group == 18:
        line(owner, y=535)
        document.addLiteral("/OC /DraftLayer BDC")
        line("UNAPPROVED OVERLAY", y=480)
        document.addLiteral("EMC")
        line("Approved printed summary", y=426)
        mark(owner)
        mark("Approved printed summary")
        excluded = ["UNAPPROVED OVERLAY"]

        def edit(writer):
            hidden = writer._add_object(dictionary(Type=NameObject("/OCG"), Name=TextStringObject("Draft"),
                                                     Usage=dictionary(Print=dictionary(PrintState=NameObject("/OFF")))))
            groups = ArrayObject([hidden])
            writer.root_object[NameObject("/OCProperties")] = dictionary(OCGs=groups,
                D=dictionary(BaseState=NameObject("/ON"), OFF=groups, Order=groups))
            writer.pages[0]["/Resources"][NameObject("/Properties")] = dictionary(DraftLayer=hidden)
    elif group == 19:
        line(owner,y=560)
        image = render(["ORIGINAL SCAN REGION"],dimensions=(700,134))
        document.drawImage(ImageReader(image),70,435,width=350,height=67)
        line("Printed signoff",y=395)
        mark(owner)
        mark("ORIGINAL SCAN REGION",method="ocr")
        mark("Printed signoff")
    elif group == 21:
        from pathlib import Path
        from PIL import ImageCms
        from pypdf.generic import DecodedStreamObject
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        name = "ParityFixtureTahoma"
        if name not in pdfmetrics.getRegisteredFontNames():
            font = TTFont(name, str(Path("C:/Windows/Fonts/tahoma.ttf")))
            assert {0x2060, 0x2011, 0x2030} <= font.face.charToGlyph.keys()
            pdfmetrics.registerFont(font)
        code = "Référence A\u2060‑047‰" if not alternate else "Référence A\u2060‑058‰"
        document.setFont(name, 22)
        document.drawString(45, 540, code)
        document.drawString(45, 475, "Signed archival copy")
        mark(code)
        mark("Signed archival copy")

        def edit(writer):
            xml = ('<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
                   '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
                   '<rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/" '
                   'pdfaid:part="2" pdfaid:conformance="B"/></rdf:RDF></x:xmpmeta><?xpacket end="w"?>')
            xmp = DecodedStreamObject()
            xmp.update(dictionary(Type=NameObject("/Metadata"), Subtype=NameObject("/XML")))
            xmp.set_data(xml.encode())
            profile = DecodedStreamObject()
            profile.set_data(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
            profile[NameObject("/N")] = NumberObject(3)
            intent = dictionary(Type=NameObject("/OutputIntent"), S=NameObject("/GTS_PDFA1"),
                                OutputConditionIdentifier=TextStringObject("sRGB"), DestOutputProfile=writer._add_object(profile))
            writer.root_object.update(dictionary(Metadata=writer._add_object(xmp), Lang=TextStringObject("fr"),
                                                 OutputIntents=ArrayObject([writer._add_object(intent)])))
    elif group == 22:
        line(owner,y=540)
        line("Page iii",y=58)
        mark(owner)
        mark("Page iii")
        next_page()
        line("Printed schedule",y=540)
        line("Page iv",y=58)
        mark("Printed schedule")
        mark("Page iv")

        def edit(writer):
            tree = dictionary(Nums=ArrayObject([NumberObject(0),dictionary(S=NameObject("/r"),St=NumberObject(3))]))
            writer.root_object[NameObject("/PageLabels")] = writer._add_object(tree)
    else:
        line(owner,y=540)
        mark(owner, contains=probe in {1,6}, same_element=probe in {1,6})
        next_page()
        bleeds = Image.new("RGB",(720,940),(253,253,252))
        raster = ImageDraw.Draw(bleeds)
        raster.line((100,240,680,243),fill=(250,250,250),width=2)
        document.drawImage(ImageReader(bleeds),10,20,width=510,height=598)
        next_page()
        line("LEGIBLE NEXT LEAF",y=524)
        mark("LEGIBLE NEXT LEAF")
    if probe in {2,4,5,6,7} and group not in {11,20}:
        tail = f"Independent note {probe}"
        line(tail,x=45,y=120 if group in {4,5} else 236)
        if group in {7,16,22}:
            expectations.insert(len(expectations) - 1, fact(tail, page=page))
        else:
            mark(tail)
    document.save()
    data=memory.getvalue()
    if edit:
        writer=PdfWriter(clone_from=BytesIO(data))
        edit(writer)
        output=BytesIO()
        writer.write(output)
        data=output.getvalue()
    with BytesIO(data) as stream:
        inspected=PdfReader(stream)
        assert len(inspected.pages) >= 1
        assert all(len(p.get_contents().get_data()) for p in inspected.pages)
        if group == 9:
            maps = [f.get_object()["/ToUnicode"].get_data() for f in inspected.pages[0]["/Resources"]["/Font"].values()
                    if "/ToUnicode" in f.get_object()]
            assert any(b"<0041>" in mapping and b"<0391>" in mapping for mapping in maps)
        elif group == 18:
            assert inspected.root_object["/OCProperties"]["/D"]["/OFF"]
        elif group == 21:
            assert inspected.root_object["/OutputIntents"] and inspected.root_object["/Lang"] == "fr"
    if group == 23:
        next_leaf = next(i for i, item in enumerate(expectations) if item["fields"]["page"] == 3)
        expectations.insert(next_leaf, fact("", type="page", page=2, page_status="no_readable_text"))
    case = specimen(key,data,f"PDF native source feature group {group+1}","ReportLab and independently checked PDF structures",
                    facts=expectations,absent=excluded,shared=[text for text in [owner] if any(label["text"]==text for label in expectations)])
    return replace(case, status="partial", warning="No readable content on PDF page 2.") if group == 23 else case


GROUPS = tuple(range(1, 24))


def build(key):
    group,probe=divmod(int(key[-3:])-205,8)
    prior=scan(key,group,probe,False)
    if probe==3:
        return PairedCase(key,{"original":prior,"alternate":scan(key,group,probe,True)})
    return prior


RECIPES={f"PDF-{205+8*g+n}":build for g in GROUPS for n in range(8)}
