"""Stand-alone slide packages serialized from independently labelled objects."""

from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from fieldwork_track import fact


P = 'http://schemas.openxmlformats.org/presentationml/2006/main'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
C = 'http://schemas.openxmlformats.org/drawingml/2006/chart'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
NS = f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}" xmlns:c="{C}"'


def rich(value, properties=''):
    return '<a:r>' + properties + '<a:t>' + escape(value) + '</a:t></a:r>'


def text_body(contents):
    return '<p:txBody><a:bodyPr/><a:lstStyle/><a:p>' + contents + '</a:p></p:txBody>'


def shape(identity, name, contents, placeholder=''):
    placeholder = f'<p:ph type="{placeholder}"/>' if placeholder else ''
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{identity}" name="{name}"/><p:cNvSpPr txBox="1"/>'
            f'<p:nvPr>{placeholder}</p:nvPr></p:nvSpPr><p:spPr/>{text_body(contents)}</p:sp>')


def graphic(identity, name, kind, contents):
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{identity}" name="{name}"/><p:cNvGraphicFramePr/>'
            '<p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="38100" y="38100"/><a:ext cx="3810000" cy="1810000"/>'
            f'</p:xfrm><a:graphic><a:graphicData uri="{kind}">{contents}</a:graphicData></a:graphic></p:graphicFrame>')


def group(contents):
    return ('<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name="Root"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr/>' + contents + '</p:spTree>')


def relationship(key, role, target, external=False):
    mode = ' TargetMode="External"' if external else ''
    return f'<Relationship Id="{key}" Type="{R}/{role}" Target="{target}"{mode}/>'


def relationships(contents):
    return f'<Relationships xmlns="{PKG}">' + contents + '</Relationships>'


def chart(name, variable=False):
    def indexed(values):
        return ''.join(f'<c:pt idx="{idx}"><c:v>{value}</c:v></c:pt>' for idx,value in enumerate(values))

    if variable:
        title = '<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p>' + rich('Shipping ') + rich('release.') + '</a:p></c:rich></c:tx></c:title>'
        categories = ('<c:multiLvlStrRef><c:f>Orders!$A$2:$B$3</c:f><c:multiLvlStrCache><c:ptCount val="2"/>'
                      '<c:lvl>'+indexed(['Same dock','Same dock'])+'</c:lvl><c:lvl>'+indexed(['East','West'])+'</c:lvl>'
                      '</c:multiLvlStrCache></c:multiLvlStrRef>')
    else:
        title = ''
        categories = '<c:strLit><c:ptCount val="2"/>' + indexed(['First report','Second report']) + '</c:strLit>'
    return (f'<c:chartSpace {NS}><c:chart>{title}<c:plotArea><c:barChart><c:barDir val="col"/><c:grouping val="clustered"/>'
            '<c:ser><c:idx val="0"/><c:order val="0"/><c:tx><c:v>'+escape(name)+'</c:v></c:tx><c:cat>'+categories+'</c:cat>'
            '<c:val><c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="2"/>'+indexed([47,58])+'</c:numLit></c:val>'
            '</c:ser><c:axId val="101"/><c:axId val="102"/></c:barChart></c:plotArea>'
            '<c:legend><c:legendPos val="r"/></c:legend></c:chart></c:chartSpace>')


def build(key):
    from next_wave import specimen

    number = int(key[-3:])
    parts, overrides = {}, []
    labels, absent, slide_parts = [], [], []

    def store(path, contents, kind):
        parts[path] = contents
        overrides.append(f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-officedocument.{kind}+xml"/>')

    def slide(contents, *, hidden=False, links=''):
        physical = len(slide_parts) + 1
        path = f'ppt/slides/slide{physical}.xml'
        slide_parts.append(path)
        hidden_prop = ' show="0"' if hidden else ''
        store(path, f'<p:sld {NS} showMasterSp="0"{hidden_prop}><p:cSld>{group(contents)}</p:cSld></p:sld>', 'presentationml.slide')
        if links:
            parts[f'ppt/slides/_rels/slide{physical}.xml.rels'] = relationships(links)

    if number == 397:
        mc = 'http://schemas.openxmlformats.org/markup-compatibility/2006'
        split = (f'<mc:AlternateContent xmlns:mc="{mc}" xmlns:deck="http://schemas.microsoft.com/office/powerpoint/2010/main">'
                 '<mc:Choice Requires="deck">'+shape(7,'Accepted plate',rich('Approved sign 063'))+'</mc:Choice>'
                 '<mc:Fallback>'+shape(8,'Old plate',rich('Retired sign 061'))+'</mc:Fallback></mc:AlternateContent>')
        slide(split)
        labels.append(fact('Approved sign 063',slide=1,shape='Accepted plate'))
        absent.append('Retired sign 061')
    elif number == 398:
        slide(shape(2,'Ordinary body',rich('Independent slide reminder')), links=relationship('notes','notesSlide','../notesSlides/notesSlide1.xml'))
        parts['ppt/notesSlides/_rels/notesSlide1.xml.rels'] = relationships(relationship('page','slide','../slides/slide1.xml'))
        notes = shape(2,'Notes body',rich('Independent slide reminder'),'body') + shape(3,'Layout marker',rich('Notes placeholder earlier'))
        store('ppt/notesSlides/notesSlide1.xml', f'<p:notes {NS}><p:cSld>{group(notes)}</p:cSld></p:notes>', 'presentationml.notesSlide')
        labels.extend([fact('Independent slide reminder',slide=1,shape='Ordinary body'),
                       fact('Independent slide reminder',slide=1,type='speaker_notes')])
        absent.append('Notes placeholder earlier')
    elif number == 399:
        for index, owner in enumerate(['Private sequence','Released sequence'],1):
            slide(shape(2,owner,rich('Shipment panel 081')), hidden=index==1)
            labels.append(fact('Shipment panel 081',slide=index,shape=owner))
    elif number == 400:
        table = '<a:tbl><a:tblPr/><a:tblGrid><a:gridCol w="1500000"/><a:gridCol w="1600000"/></a:tblGrid>'
        values = [['Raised platform','Plan 047'],['','Plan 049'],['End permit','Plan 050']]
        for row, entries in enumerate(values):
            table += '<a:tr h="600000">'
            for col, value in enumerate(entries):
                attr = (' rowSpan="2"' if row==0 else ' vMerge="1"') if col==0 and row<2 else ''
                cell = text_body(rich(value)).replace('p:txBody','a:txBody')
                table += f'<a:tc{attr}>{cell}<a:tcPr/></a:tc>'
            table += '</a:tr>'
        slide(graphic(2,'Native handoff matrix',A.rsplit('/',1)[0]+'/table',table+'</a:tbl>'))
        labels.append(fact(rows=values,slide=1,shape='Native handoff matrix'))
    elif number in {401,404}:
        variable = number == 404
        name = 'Disposition' if variable else 'Admitted tickets'
        printed = 'Shipping release!' if variable else name
        slide(shape(2,'Independent caption',rich(printed)) + graphic(3,'Native chart',C,'<c:chart r:id="series"/>'),
              links=relationship('series','chart','../charts/chart1.xml'))
        store('ppt/charts/chart1.xml', chart(name,variable), 'drawingml.chart')
        labels.append(fact(printed,shape='Independent caption',slide=1))
        if variable:
            labels.append(fact('Shipping release.',part='chart_title',shape='Native chart',slide=1))
        values = [['Category','Category',name],['East','Same dock','47'],['West','Same dock','58']] if variable else (
                  [['Category',name],['First report','47'],['Second report','58']])
        labels.append(fact(rows=values,part='chart_series',shape='Native chart',slide=1))
    elif number == 402:
        text = rich('Permit Q031 ') + rich('القطعة','<a:rPr lang="ar-SA"/>') + rich(' filed')
        slide(shape(2,'Recorded script',text))
        labels.append(fact('Permit Q031 القطعة filed',slide=1,shape='Recorded script'))
    else:
        targets = [('East owner','https://example.invalid/east'),('West owner','https://example.invalid/west')]
        shapes, links = [], []
        for index,(owner,address) in enumerate(targets,1):
            identity = f'reference{index}'
            shapes.append(shape(index+1,owner,rich('Read the guide',f'<a:rPr><a:hlinkClick r:id="{identity}"/></a:rPr>')))
            links.append(relationship(identity,'hyperlink',address,True))
            labels.append(fact('Read the guide',slide=1,shape=owner,runs=[{'text':'Read the guide','href':address}]))
        slide(''.join(shapes),links=''.join(links))
    refs = ''.join(f'<p:sldId id="{255+index}" r:id="slide{index}"/>' for index in range(1,len(slide_parts)+1))
    store('ppt/presentation.xml',f'<p:presentation {NS}><p:sldIdLst>{refs}</p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/>'
          '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>','presentationml.presentation.main')
    parts['ppt/_rels/presentation.xml.rels'] = relationships(''.join(relationship(f'slide{index}','slide',path.removeprefix('ppt/'))
                                                                     for index,path in enumerate(slide_parts,1)))
    parts['_rels/.rels'] = relationships(relationship('main','officeDocument','ppt/presentation.xml'))
    parts['[Content_Types].xml'] = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                    + ''.join(overrides) + '</Types>')
    buffer = BytesIO()
    with ZipFile(buffer,'w',ZIP_DEFLATED) as deck:
        for path, markup in parts.items():
            deck.writestr(path,markup)
    return specimen(key,buffer.getvalue(),'Independent slide release','Hand-authored DrawingML and OPC',facts=labels,absent=absent)


RECIPES = {f'PPTX-{number}':build for number in range(397,405)}
