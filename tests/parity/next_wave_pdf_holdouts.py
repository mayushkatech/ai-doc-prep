"""Independently labelled archived PDF print conditions."""

from io import BytesIO
from pathlib import Path

from fieldwork_track import fact
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    BooleanObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


def values(**fields):
    return DictionaryObject({NameObject('/'+key):value for key,value in fields.items()})


def build(key):
    from next_wave import specimen

    number = int(key[-3:])
    raw = BytesIO()
    page = canvas.Canvas(raw,pagesize=(531,641), invariant=1)
    facts, absent = [], []

    def line(text, x=47, y=533, size=21, font='Helvetica'):
        page.setFont(font,size)
        page.drawString(x,y,text)

    def mark(text, page=1, **fields):
        facts.append(fact(text,page=page,**fields))

    if number==397:
        order = ['FIRST CIRCULAR','SECOND REGISTER','FINAL SIGNATURE']
        for identity in reversed(range(3)):
            page.addLiteral(f'/P <</MCID {identity}>> BDC')
            line(order[identity],y=565-75*identity)
            page.addLiteral('EMC')
        for item in order:
            mark(item)
    elif number==398:
        line('Signed and released invoice')
        page.rect(41,431,222,37,stroke=1,fill=0)
        line('Approved part 098',y=442)
        line('Courier signature recorded',y=372)
        mark('Signed and released invoice')
        mark('Approved part 098')
        mark('Courier signature recorded')
        absent = ['Prior part 097']
    elif number==399:
        line('Dispatch closed 048')
        line('Review status closed 048',y=430)
        mark('Dispatch closed 048')
        mark('Review status closed 048')
        absent = ['Unsaved private instructions','Print stamp duplicate 048']
    elif number==400:
        line('Ordinary archive heading',y=577)
        page.beginForm('local-mark',0,0,250,250)
        line('ROTATED STAMP 069',x=8,y=45)
        page.endForm()
        page.saveState()
        page.translate(401,247)
        page.rotate(90)
        page.doForm('local-mark')
        page.restoreState()
        line('Ordinary concluding row',y=178)
        mark('Ordinary archive heading')
        mark('ROTATED STAMP 069')
        mark('Ordinary concluding row')
    elif number==401:
        line('Closing schedule heading',y=590)
        proof = '0119'
        page.addLiteral('/Span <</ActualText <'+(b'\xfe\xff'+proof.encode('utf-16-be')).hex()+'>>> BDC')
        line(proof,y=282)
        page.addLiteral('EMC')
        line('APPENDIX COUNT 017',y=220)
        mark('Closing schedule heading')
        mark('0119')
        mark('APPENDIX COUNT 017')
    elif number==402:
        font = 'ParityIndependentVerdana'
        if font not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font,str(Path('C:/Windows/Fonts/verdana.ttf'))))
        line('O018',font=font)
        line('Ο019',font=font,y=460)
        mark('O018')
        mark('Ο019')
    elif number==403:
        line('Scaled cart register',x=69,y=568)
        line('Lower print position',x=87,y=126)
        mark('Scaled cart register')
        mark('Lower print position')
    else:
        line('Active release page')
        page.acroForm.textfield(name='receipt-state',value='PRINTED 032',x=47,y=438,width=202,height=32)
        mark('Active release page')
        page.showPage()
        line('Published replacement page')
        mark('Published replacement page',page=2)
        page.showPage()
        line('Retired document leaf')
        absent = ['Retired document leaf','SAVED 039']
    page.save()
    rawbytes = raw.getvalue()
    if number in {397,398,399,403,404}:
        pdf = PdfWriter(clone_from=BytesIO(rawbytes))
        page_ref = pdf.pages[0]
        if number==397:
            root = values(Type=NameObject('/StructTreeRoot'))
            tree = pdf._add_object(root)
            elements = ArrayObject([pdf._add_object(values(Type=NameObject('/StructElem'),S=NameObject('/P'),
                                      P=tree,Pg=page_ref.indirect_reference,K=NumberObject(i))) for i in range(3)])
            root[NameObject('/K')] = elements
            root[NameObject('/ParentTree')] = pdf._add_object(values(Nums=ArrayObject([NumberObject(0),elements])))
            pdf.root_object[NameObject('/StructTreeRoot')] = tree
            pdf.root_object[NameObject('/MarkInfo')] = values(Marked=BooleanObject(True))
            page_ref[NameObject('/StructParents')] = NumberObject(0)
        elif number==398:
            pdf.add_metadata({'/Subject':'Prior part 097','/Keywords':'Earlier replaced control'})
        elif number==399:
            bounds = ArrayObject([NumberObject(n) for n in (191,274,398,332)])
            appearance = DecodedStreamObject()
            appearance.set_data(b'q 0.85 0.95 0.85 rg 0 0 207 58 re f Q')
            appearance.update(values(Type=NameObject('/XObject'),Subtype=NameObject('/Form'),
                                     BBox=ArrayObject([NumberObject(n) for n in (0,0,207,58)])))
            stamp = values(Type=NameObject('/Annot'),Subtype=NameObject('/Stamp'),Rect=bounds,
                           Contents=TextStringObject('Print stamp duplicate 048'),F=NumberObject(4),
                           AP=values(N=pdf._add_object(appearance)))
            note = values(Type=NameObject('/Annot'),Subtype=NameObject('/Text'),
                          Rect=ArrayObject([NumberObject(n) for n in (421,530,451,559)]),
                          Contents=TextStringObject('Unsaved private instructions'),F=NumberObject(0))
            page_ref[NameObject('/Annots')] = ArrayObject([pdf._add_object(stamp),pdf._add_object(note)])
        elif number==403:
            page_ref[NameObject('/UserUnit')] = NumberObject(4)
        else:
            removed = pdf.pages[2].indirect_reference
            del pdf.pages[2]
            widget = page_ref['/Annots'][0].get_object()
            widget[NameObject('/V')] = TextStringObject('SAVED 039')
            assert removed.get_object() is not None and b'(PRINTED 032)' in widget['/AP']['/N'].get_data()
        output = BytesIO()
        pdf.write(output)
        rawbytes = output.getvalue()
    if number==402:
        native = PdfReader(BytesIO(rawbytes))
        maps = [font.get_object()['/ToUnicode'].get_data() for font in native.pages[0]['/Resources']['/Font'].values()
                if '/ToUnicode' in font.get_object()]
        assert any(b'<004F>' in mapping and b'<039F>' in mapping for mapping in maps)
    return specimen(key,rawbytes,'Held-out printed release archive','Independent page authoring and frozen PDF record data',
                    facts=facts,absent=absent)


RECIPES = {f'PDF-{number}':build for number in range(397,405)}
