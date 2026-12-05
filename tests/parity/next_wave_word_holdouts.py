"""WordprocessingML holdouts written as standalone native packages."""

from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from fieldwork_track import fact


WORD = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKG = 'http://schemas.openxmlformats.org/package/2006/relationships'
NS = f'xmlns:w="{WORD}" xmlns:r="{OFFICE}"'


def run(value, marks=''):
    properties = '<w:rPr>' + marks + '</w:rPr>' if marks else ''
    return '<w:r>' + properties + '<w:t xml:space="preserve">' + escape(value) + '</w:t></w:r>'


def paragraph(value):
    return '<w:p>' + run(value) + '</w:p>'


def field_control(action):
    return f'<w:r><w:fldChar w:fldCharType="{action}"/></w:r>'


def specimen_body(key):
    number = int(key[-3:])
    parts = {}
    rels, expected, absent = [], [], []
    extras = {}
    if number == 397:
        moved = 'Custodian moves to Bay Eight'
        old = ('<w:p><w:moveFrom w:id="71" w:author="S. Young"><w:r><w:delText>' + moved +
               '</w:delText></w:r></w:moveFrom></w:p>')
        new = '<w:p><w:moveTo w:id="72" w:author="S. Young">' + run(moved) + '</w:moveTo></w:p>'
        body = old + paragraph('Ordinary note remains between the locations') + new
        expected.append(fact('Ordinary note remains between the locations'))
        extras['revisions'] = [[moved,moved,{'type':'moveFrom','id':'71','author':'S. Young'}],
                               [moved,moved,{'type':'moveTo','id':'72','author':'S. Young'}]]
    elif number == 398:
        body = ('<w:sdt><w:sdtPr><w:alias w:val="Regional voice note"/>'
                '<w:placeholder><w:docPart w:val="Previous stock value"/></w:placeholder></w:sdtPr>'
                '<w:sdtContent>' + paragraph('Approved scope is Zone Four') + '</w:sdtContent></w:sdt>')
        expected.append(fact('Approved scope is Zone Four',part='body'))
        absent.append('Previous stock value')
    elif number == 399:
        instruction = lambda value: '<w:r><w:instrText xml:space="preserve">' + value + '</w:instrText></w:r>'
        inner = (field_control('begin') + instruction(' QUOTE proprietary ') + field_control('separate') + run('Received 017') + field_control('end'))
        outer = (field_control('begin') + instruction(' IF ') + instruction(' 1 = 1 ') + field_control('separate') +
                 run('Signed ') + inner + field_control('end'))
        body = '<w:p>' + run('Book: ') + outer + run(' and registered') + '</w:p>'
        expected.append(fact('Book: Signed Received 017 and registered'))
        absent.extend(['QUOTE proprietary','1 = 1'])
    elif number == 400:
        notes = {31:'Original warehouse record',32:'Ordinary stock certificate'}
        body = ''
        side = ''
        for identity, value in notes.items():
            label = 'Ticket ' + str(identity)
            body += ('<w:p>' + run(label + ' ') + f'<w:r><w:footnoteReference w:id="{identity}" w:customMarkFollows="1"/>'
                      '<w:t>*</w:t></w:r></w:p>')
            expected.append(fact(label,contains=True,footnote_ids=[str(identity)]))
            side += f'<w:footnote w:id="{identity}">' + paragraph(value) + '</w:footnote>'
        parts['footnotes'] = f'<w:footnotes {NS}>{side}</w:footnotes>'
        rels.append('<Relationship Id="note" Type="'+OFFICE+'/footnotes" Target="footnotes.xml"/>')
        expected += [fact(value,part='word/footnotes.xml',note_id=str(identity)) for identity,value in notes.items()]
    elif number == 401:
        body = ''.join(paragraph(f'Preliminary statement {index:03}') for index in range(1,126))
        body += '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr>' + run('Cláusula final') + '</w:p>' + paragraph('Adjunto a la hoja exacta')
        parts['styles'] = (f'<w:styles {NS}><w:style w:type="paragraph" w:styleId="Heading2">'
                           '<w:name w:val="Cláusula de cierre"/><w:link w:val="Heading2Char"/>'
                           '<w:pPr><w:outlineLvl w:val="1"/></w:pPr></w:style>'
                           '<w:style w:type="character" w:styleId="Heading2Char"><w:name w:val="Carácter de título"/>'
                           '<w:link w:val="Heading2"/></w:style></w:styles>')
        rels.append('<Relationship Id="styles" Type="'+OFFICE+'/styles" Target="styles.xml"/>')
        expected.extend([fact('Preliminary statement 125'), fact('Cláusula final',type='heading',level=2), fact('Adjunto a la hoja exacta')])
    elif number == 402:
        url = 'https://example.invalid/approved-manual'
        body = ('<w:p>' + run('See ') + '<w:hyperlink r:id="resource">' + run('manual entry', '<w:b/>') +
                run('9','<w:vertAlign w:val="superscript"/>') + '</w:hyperlink>' + run(' for the current record') + '</w:p>')
        rels.append(f'<Relationship Id="resource" Type="{OFFICE}/hyperlink" Target="{url}" TargetMode="External"/>')
        expected.append(fact('See manual entry9 for the current record'))
        extras['marked_runs'] = [{'text':'manual entry','marks':['bold'],'href':url},{'text':'9','marks':['superscript'],'href':url}]
    elif number == 403:
        cell = run('Open gate','<w:b/>') + '<w:r><w:tab/><w:t>Check wheel</w:t></w:r><w:r><w:br/><w:t>Extra key</w:t></w:r>'
        body = '<w:tbl><w:tr><w:tc><w:p>' + cell + '</w:p></w:tc><w:tc>' + paragraph('Ordinary other cell') + '</w:tc></w:tr></w:tbl>'
        expected.append(fact(rows=[['Open gate\tCheck wheel\nExtra key','Ordinary other cell']]))
    else:
        mc = 'http://schemas.openxmlformats.org/markup-compatibility/2006'
        body = (f'<w:p><mc:AlternateContent xmlns:mc="{mc}" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
                '<mc:Choice Requires="w14"><w:r><w:pict><w:txbxContent>' + paragraph('Accepted visible plate') +
                '</w:txbxContent></w:pict></w:r></mc:Choice><mc:Fallback>' + run('Archived fallback plate') + '</mc:Fallback>'
                '</mc:AlternateContent></w:p><w:p><w:commentRangeStart w:id="61"/>' + run('Issued record') +
                '<w:commentRangeEnd w:id="61"/><w:r><w:commentReference w:id="61"/></w:r></w:p>')
        w14 = 'http://schemas.microsoft.com/office/word/2010/wordml'
        parts['comments'] = (f'<w:comments {NS} xmlns:w14="{w14}">'
                             '<w:comment w:id="61" w:author="J. Miller"><w:p w14:paraId="13000061">'+run('Issued record')+'</w:p></w:comment>'
                             '<w:comment w:id="62" w:author="A. Idris"><w:p w14:paraId="13000062">'+run('Issued record')+'</w:p></w:comment></w:comments>')
        w15 = 'http://schemas.microsoft.com/office/word/2012/wordml'
        parts['commentsExtended'] = (f'<w15:commentsEx xmlns:w15="{w15}"><w15:commentEx w15:paraId="13000061" w15:done="0"/>'
                                     '<w15:commentEx w15:paraId="13000062" w15:paraIdParent="13000061" w15:done="0"/></w15:commentsEx>')
        rels.extend(['<Relationship Id="comments" Type="'+OFFICE+'/comments" Target="comments.xml"/>',
                     '<Relationship Id="expanded" Type="http://schemas.microsoft.com/office/2011/relationships/commentsExtended" Target="commentsExtended.xml"/>'])
        expected.extend([fact('Accepted visible plate',part='body'),fact('Issued record',part='body',comment_ids=['61']),
                         fact('Issued record',part='word/comments.xml',comment_id='61',author='J. Miller'),
                         fact('Issued record',part='word/comments.xml',comment_id='62',author='A. Idris')])
        absent.append('Archived fallback plate')
    return body, parts, rels, expected, absent, extras


def build(key):
    from next_wave import specimen

    body, sidecars, rels, expected, absent, extras = specimen_body(key)
    output = BytesIO()
    with ZipFile(output,'w',ZIP_DEFLATED) as archive:
        archive.writestr('word/document.xml', f'<w:document {NS}><w:body>{body}<w:sectPr/></w:body></w:document>')
        archive.writestr('_rels/.rels', f'<Relationships xmlns="{PKG}"><Relationship Id="main" Type="{OFFICE}/officeDocument" '
                         'Target="word/document.xml"/></Relationships>')
        archive.writestr('word/_rels/document.xml.rels', f'<Relationships xmlns="{PKG}">'+''.join(rels)+'</Relationships>')
        types = ['<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>']
        for name, markup in sidecars.items():
            archive.writestr(f'word/{name}.xml',markup)
            content_type = (f'application/vnd.openxmlformats-officedocument.wordprocessingml.{name}+xml' if name != 'commentsExtended'
                            else 'application/vnd.ms-word.commentsExtended+xml')
            types.append(f'<Override PartName="/word/{name}.xml" ContentType="{content_type}"/>')
        archive.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'+
                         ''.join(types)+'</Types>')
    return specimen(key, output.getvalue(), 'Independent office manual', 'Hand-authored WordprocessingML and OPC',
                    facts=expected, absent=absent, **extras)


RECIPES = {f'DOCX-{number}':build for number in range(397,405)}
