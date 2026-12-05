"""Separately authored Word 97 and PowerPoint print/archive specimens."""

from io import BytesIO
from struct import pack, pack_into, unpack_from

from fieldwork_track import fact
from office_track_export import desktop_export


def doc(key, number):
    from next_wave import specimen

    notes = []
    absent = []
    if number==397:
        body = (r'\sectd\sbknone{\header Initial retention header\par}First permanent body\par'
                r'\sect\sectd\sbknone{\header Late retention header\par}Later protected body\par')
        facts = [fact('First permanent body'),fact('Later protected body')]
        notes = [fact('Initial retention header',part='header'),fact('Late retention header',part='header')]
    elif number==398:
        body = (r'{\stylesheet{\s0 Normal;}{\s7\i Cell registrar;}{\s8\b Body title;}}'
                r'\trowd\cellx2900\cellx6200\pard\intbl\s7 First dock label\cell'
                r'\pard\intbl Filing number 051\cell\row\pard\s8 Released body record')
        facts = [fact(rows=[['First dock label','Filing number 051']]),fact('Released body record')]
    elif number==399:
        body = (r'Ordinary text before {\field{\*\fldinst IF 1 = 1}{\fldrslt Note '
                r'{\field{\*\fldinst QUOTE hidden-note}{\fldrslt 038}} accepted}} and after.')
        facts = [fact('Ordinary text before Note 038 accepted and after.')]
        absent = ['hidden-note','IF 1 = 1']
    elif number==400:
        body = (r'{\shp{\*\shpinst\shpleft900\shptop1100\shpright3200\shpbottom1700'
                r'\shpbxpage\shpbypage{\sp{\sn shapeType}{\sv 202}}{\shptxt Approved floating label}}}'
                r'\par Caption: float record no 031\par Ordinary memo continuation')
        facts = [fact('Approved floating label'),fact('Caption: float record no 031'),fact('Ordinary memo continuation')]
    elif number==401:
        clauses = [f"Schedule parcel {index:02d}" for index in range(1, 28)]
        clauses += ["Authorised pickup corridor 041", "Custodian sign-off follows"]
        body = r"\par ".join(clauses)
        facts = [fact(text) for text in clauses]
    elif number==402:
        body = r'First closeout entry\par\par\sect\sectd\sbknone New section ending\par Final check follows'
        facts = [fact('First closeout entry'),fact('New section ending'),fact('Final check follows')]
    elif number==403:
        body = (r'{\*\bkmkstart T041}\b T-041\b0{\*\bkmkend T041} from heading\par '
                r'T-041 from ordinary stock note')
        facts = [fact('T-041 from heading'),fact('T-041 from ordinary stock note')]
    else:
        body = (r'\fet0\ftnbj Caf\u233? dispatch {\super\chftn}{\footnote \chftn Native witness \u26481?\u20140?}'
                r' apr\u232?s signature\par East cache {\field{\*\fldinst PAGEREF Registered}{\fldrslt 41}}'
                r'\par West cache {\field{\*\fldinst PAGEREF Registered}{\fldrslt 42}}')
        facts = [fact('Café dispatch',contains=True),fact('après signature',contains=True,same_element=True),
                 fact('East cache 41'),fact('West cache 42')]
        notes = [fact('Native witness 東京',part='footnote',contains=True)]
        absent = ['PAGEREF Registered']
    raw = (r'{\rtf1\ansi\ansicpg1252\uc1 '+body+'}').encode('ascii')
    data = desktop_export(raw,'rtf','doc')
    if number == 401:
        from doc_piece_track import read_text, replace_streams, streams

        main, table, name = streams(data)
        offset, size = unpack_from("<II", main, 0x1a2)
        source = read_text(main, table[offset:offset+size])
        first = source.index("corridor")
        proofing = pack("<IIIIHHH", 0, first + 2, first + 6, len(source), 7, 0x1c, 7)
        pack_into("<II", main, 0x9a + 55 * 8, len(table), len(proofing))
        table.extend(proofing)
        data = replace_streams(data, {"WordDocument": main, name: table})
    case = specimen(key,data,'Independent recovered Word memorandum','Microsoft Word export from hand-authored RTF',
                    facts=facts,story_facts=notes,absent=absent)
    if number==402:
        from next_wave_workflows import bundle

        return bundle(key,[('written.doc',case)],recover=True)
    return case


def ppt(key, number):
    from pptx import Presentation
    from pptx.util import Inches
    from deck_native_track import bitmap, graph_object
    from next_wave import specimen

    deck = Presentation()
    blank = deck.slide_layouts[6]
    top = deck.slides.add_slide(blank)
    facts, absent = [], []

    def box(parent,text, y, x=1):
        shape = parent.shapes.add_textbox(Inches(x),Inches(y),Inches(5),Inches(.6))
        shape.text = text
        return shape

    if number==397:
        box(top,'Receipt Alpha',1)
        box(top,'Original storehouse background',3)
    elif number in {398,400}:
        data, cells = graph_object('Date046' if number==398 else 'Take058')
        preview = 'PRINT REVIEW 029' if number==400 else None
        top.shapes.add_ole_object(BytesIO(data),'MSGraph.Chart.8',Inches(2),Inches(2),Inches(5),Inches(3),
                                  icon_file=BytesIO(bitmap(preview)))
        if preview:
            facts.append(fact(preview,part='object_preview',slide=1,contains=True))
        facts.append(fact(rows=cells,part='chart_datasheet',slide=1))
        new = deck.slides.add_slide(deck.slide_layouts[5])
        new.shapes.title.text = cells[1][0]
        facts.append(fact(cells[1][0],slide=2))
    elif number==399:
        outer = top.shapes.add_group_shape()
        inner = outer.shapes.add_group_shape()
        box(inner,'Permit work 041',1,1)
        box(outer,'Permit work 042',2,1)
        box(top,'Permit work 041A',3,1)
        facts += [fact('Permit work 041',slide=1),fact('Permit work 042',slide=1),fact('Permit work 041A',slide=1)]
    elif number==401:
        box(top,'Initial office briefing',1)
        new = deck.slides.add_slide(blank)
        box(new,'Late body with absent automatic title',2)
        facts += [fact('Initial office briefing',slide=1),fact('Late body with absent automatic title',slide=2)]
    elif number==402:
        for index,(heading,note) in enumerate([('Body registered 041','First witness'),('Body registered 042','Second witness')],1):
            slide = top if index==1 else deck.slides.add_slide(blank)
            slide._element.cSld.set('name','Identical release designation')
            box(slide,heading,1)
            slide.notes_slide.notes_text_frame.text=note
            facts += [fact(heading,slide=index),fact(note,slide=index,type='speaker_notes')]
    elif number==403:
        first = box(top,'Open gate C041',1)
        box(top,'Open gate C041',3,4)
        secondary = deck.slides.add_slide(blank)
        first.click_action.target_slide=secondary
        box(secondary,'Closing coverage estimate',2)
        facts += [fact('Open gate C041',slide=1,count=2),fact('Closing coverage estimate',slide=2)]
    else:
        first = box(top,'First shape',1)
        paragraph = first.text_frame.paragraphs[0]
        paragraph.add_line_break()
        paragraph.add_run().text='RET 047'
        paragraph.add_line_break()
        paragraph.add_run().text='Final line'
        second = deck.slides.add_slide(deck.slide_layouts[1])
        second.shapes.title.text='Independent slide story'
        second.placeholders[1].text='RET 048'
        facts += [fact('First shape',slide=1,contains=True),fact('RET 047',slide=1,same_element=True,contains=True),
                  fact('Final line',slide=1,same_element=True,contains=True),fact('Independent slide story',slide=2),fact('RET 048',slide=2)]
    out = BytesIO()
    deck.save(out)
    data = desktop_export(out.getvalue(),'pptx','ppt')
    if number==397:
        from next_wave_legacy import ppt as persisted

        return persisted(key,0,False,'Held closeout',source_override=data,context='Original storehouse background')
    return specimen(key,data,'Separate printed presentation archive','Independent authored slide objects and Microsoft PowerPoint export',
                    facts=facts,absent=absent)


def build(key):
    fmt,number=key.split('-')
    return (doc if fmt=='DOC' else ppt)(key,int(number))


RECIPES = {f'{fmt}-{number}':build for fmt in ('DOC','PPT') for number in range(397,405)}
