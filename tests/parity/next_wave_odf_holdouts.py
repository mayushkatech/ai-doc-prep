"""Hand-authored OpenDocument packages with fixed edge-case annotations."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from fieldwork_track import fact


NS = ' '.join(f'xmlns:{name}="urn:oasis:names:tc:opendocument:xmlns:{uri}:1.0"'
              for name,uri in [('office','office'),('text','text'),('table','table'),('style','style'),
                               ('draw','drawing'),('presentation','presentation'),('svg','svg-compatible'),
                               ('fo','xsl-fo-compatible')])
NS += ' xmlns:xlink="http://www.w3.org/1999/xlink"'
KINDS = {'ODT':'text','ODS':'spreadsheet','ODP':'presentation'}


def p(value):
    return '<text:p>'+value+'</text:p>'


def odb(fmt, body, *, auto='', master='', late_styles='', media=None):
    kind = KINDS[fmt]
    mime = 'application/vnd.oasis.opendocument.'+kind
    out = BytesIO()
    content = (f'<office:document-content {NS} office:version="1.3"><office:automatic-styles>{auto}</office:automatic-styles>'
               f'<office:body><office:{kind}>{body}</office:{kind}></office:body></office:document-content>')
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr('mimetype',mime,ZIP_STORED)
        z.writestr('content.xml',content)
        if master or late_styles:
            z.writestr('styles.xml', f'<office:document-styles {NS} office:version="1.3"><office:styles>{late_styles}</office:styles>'
                       f'<office:master-styles>{master}</office:master-styles></office:document-styles>')
        manifest = ('<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.3">'
                    f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}"/>'
                    '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>')
        if master or late_styles:
            manifest += '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
        for name,data in (media or {}).items():
            z.writestr(name,data)
            manifest += f'<manifest:file-entry manifest:full-path="{name}" manifest:media-type="image/png"/>'
        z.writestr('META-INF/manifest.xml',manifest+'</manifest:manifest>')
    return out.getvalue()


def odt(key, number):
    from next_wave import specimen

    master = auto = ''
    media = None
    facts, absent = [], []
    if number == 397:
        source_changes = ('<text:tracked-changes><text:changed-region text:id="prior"><text:deletion><office:change-info/>'
                          '<text:p>Title retired 033</text:p></text:deletion></text:changed-region>'
                          '<text:changed-region text:id="current"><text:insertion><office:change-info/>'
                          '</text:insertion></text:changed-region></text:tracked-changes>')
        body = source_changes+p('Start <text:change text:change-id="prior"/><text:change-start text:change-id="current"/>'
                                'Title published 033<text:change-end text:change-id="current"/> confirmed')
        facts.append(fact('Start Title published 033 confirmed'))
        absent.append('Title retired 033')
    elif number == 398:
        auto = ('<text:list-style style:name="N"><text:list-level-style-number text:level="1" style:num-format="1"/>'
                '<text:list-level-style-number text:level="2" style:num-format="1"/></text:list-style>')
        body = ('<text:list xml:id="leading" text:style-name="N"><text:list-item>'+p('Prior parent')+
                '<text:list><text:list-item>'+p('Before restart')+'</text:list-item></text:list></text:list-item></text:list>'
                '<text:list text:style-name="N" text:continue-list="leading"><text:list-item>'+p('Later parent')+
                '<text:list><text:list-item text:start-value="8">'+p('Local eighth')+'</text:list-item>'
                '<text:list-item>'+p('Local ninth')+'</text:list-item></text:list></text:list-item></text:list>')
        facts += [fact('Prior parent',list_level=0,list_ordinal=1),fact('Before restart',list_level=1,list_ordinal=1),
                  fact('Later parent',list_level=0,list_ordinal=2),fact('Local eighth',list_level=1,list_ordinal=8),
                  fact('Local ninth',list_level=1,list_ordinal=9)]
    elif number in {399,401}:
        auto = ('<style:style style:name="Intro" style:family="paragraph" style:master-page-name="Before"/>'
                '<style:style style:name="Late" style:family="paragraph" style:master-page-name="After"/>')
        master = ('<style:master-page style:name="Before"><style:header>'+p('Early register')+'</style:header>'
                  '<style:footer>'+p('Earlier foot line')+'</style:footer></style:master-page>'
                  '<style:master-page style:name="After"><style:header>'+p('Late register')+'</style:header>'
                  '<style:footer>'+p('Appendix report')+'</style:footer></style:master-page>')
        body = ('<text:p text:style-name="Intro">Opening proof</text:p>'
                '<text:h text:style-name="Late" text:outline-level="1">Appendix report</text:h>')
        if number == 401:
            body = ''.join(p(f'Earlier receipt {i:03}') for i in range(1,125))+body
            facts.append(fact('Earlier receipt 124'))
        facts.extend([fact('Opening proof',page_style='Before'),fact('Appendix report',type='heading',page_style='After')])
    elif number == 400:
        auto = '<style:style style:name="Emphasis" style:family="text"><style:text-properties fo:font-style="italic"/></style:style>'
        body = p('Record <text:bookmark-start text:name="checkpoint"/><text:span text:style-name="Emphasis">regis</text:span>'
                 'ter<text:bookmark-end text:name="checkpoint"/> signed')
        facts.append(fact('Record register signed'))
    elif number == 402:
        body = p('<text:bookmark text:name="source-location"/>Beginning of proof')+p('Release <text:bookmark-ref text:reference-format="text" '
                 'text:ref-name="source-location">approved copy 047</text:bookmark-ref> was retained')
        facts += [fact('Beginning of proof'),fact('Release approved copy 047 was retained')]
        absent.append('source-location')
    elif number == 403:
        body = p('Closed<text:hidden-text text:condition="ooow:1" text:is-hidden="true" text:string-value="Withdrawn register"/> record')
        facts.append(fact('Closed record'))
        absent.append('Withdrawn register')
    else:
        from PIL import Image

        png = BytesIO()
        Image.new('RGB',(96,65),(222,222,222)).save(png,'PNG')
        media = {'Pictures/anchor.png':png.getvalue()}
        body = p('Fixed line one<text:soft-page-break/>Fixed line two')+p('Hard paragraph following')
        body += p('<draw:frame text:anchor-type="paragraph"><svg:title>Source hardware drawing</svg:title>'
                  '<draw:image xlink:href="Pictures/anchor.png"/></draw:frame>')
        body += ('<table:table table:name="Rack"><table:table-row><table:table-cell>'+p('Delivered item 07')+
                 '</table:table-cell></table:table-row></table:table>'+p('Caption for delivered item'))
        facts += [fact('Fixed line one\nFixed line two'),fact('Hard paragraph following'),fact('Source hardware drawing'),fact(rows=[['Delivered item 07']]),
                  fact('Caption for delivered item')]
    raw = odb('ODT',body,auto=auto,master=master,media=media)
    return specimen(key,raw,'Held-out workroom document','Independent ODF document package',facts=facts,absent=absent)


def ods(key, number):
    from next_wave import specimen

    late = ''
    title = 'Final register'
    output, fields = [], []

    def cell(value='', **attrs):
        names = [name.split('_',1) for name in attrs]
        options = ' '.join(f'{prefix}:{local.replace("_", "-")}="{entry}"'
                           for (prefix,local),entry in zip(names,attrs.values()))
        return f'<table:table-cell {options}>'+p(value)+'</table:table-cell>'

    def add(contents, repeat=1):
        output.append(f'<table:table-row table:number-rows-repeated="{repeat}">'+''.join(contents)+'</table:table-row>')

    def expect(address,value,**attrs):
        fields.append(dict(sheet=title,cell=address,value=value,**attrs))

    rows_expected = []
    if number == 397:
        add([cell('8.75%',office_value_type='percentage',office_value='0.0875'),cell('8.75%',office_value_type='string')])
        expect('A1','8.75%',value_type='percentage',cached='0.0875')
        expect('B1','8.75%',value_type='string')
    elif number in {398,401}:
        add([cell('Merged registry',table_number_rows_spanned='3'),cell('Beginning row')])
        add(['<table:covered-table-cell/>',cell('')],repeat=2)
        add([cell(''),cell('Later real balance')])
        expect('A1','Merged registry')
        fields[-1]['number-rows-spanned'] = 3
        expect('B1','Beginning row')
        expect('B4','Later real balance')
    elif number == 399:
        add([cell('',office_value_type='string',table_formula='of:=&quot;&quot;'),cell(''),cell('Second report')])
        expect('A1','',value_type='string',cached='')
        expect('C1','Second report')
        rows_expected.append(fact(rows=[['','Second report']],sheet=title,row='1'))
    elif number == 400:
        add([cell('Visible area 026')])
        add([cell('')],repeat=31)
        add([cell('Outside print area 029')])
        expect('A33','Outside print area 029')
    elif number == 402:
        add([cell('<text:span text:style-name="LateBold">Late file countersign</text:span>')])
        late = ('<style:style style:name="LateBold" style:family="text">'
                '<style:text-properties fo:font-weight="bold"/></style:style>')
        expect('A1','Late file countersign')
    elif number == 403:
        add(['<table:table-cell table:number-columns-repeated="28"/>',
             '<table:table-cell office:value-type="date" office:date-value="2026-06-17T14:58:21+05:30"/>'])
        expect('AC1','2026-06-17T14:58:21+05:30',value_type='date')
    else:
        add([cell('Archive band',table_number_columns_spanned='2'),'<table:covered-table-cell/>'])
        add([cell('Archive band',table_number_columns_spanned='3'),'<table:covered-table-cell table:number-columns-repeated="2"/>'])
        add([cell('#DIV/0!',office_value_type='string',table_formula='of:=1/0'),cell('#DIV/0!',office_value_type='string')])
        expect('A1','Archive band'); fields[-1]['number-columns-spanned'] = 2
        expect('A2','Archive band'); fields[-1]['number-columns-spanned'] = 3
        expect('A3','#DIV/0!',formula='of:=1/0')
        expect('B3','#DIV/0!')
    range_attribute = ' table:print-ranges="\'Final register\'.A1:B15"' if number == 400 else ''
    contents = f'<table:table table:name="{title}"{range_attribute}>'+''.join(output)+'</table:table>'
    data = odb('ODS',contents,late_styles=late)
    return specimen(key,data,'Held-out ODF totals','Independently written table and cell markup',cells_include=fields,
                    facts=rows_expected)


def odp(key, number):
    from PIL import Image
    from next_wave import specimen

    slides, media, facts, auto = [], {}, [], ''

    def textbox(value):
        return '<draw:frame><draw:text-box>'+p(value)+'</draw:text-box></draw:frame>'

    def slide(name, body, notes='', hidden=False):
        placement = ' presentation:visibility="hidden"' if hidden else ''
        slides.append(f'<draw:page draw:name="{name}"{placement}>'+body+
                      ('<presentation:notes>'+notes+'</presentation:notes>' if notes else '')+'</draw:page>')

    if number == 397:
        for index,value in enumerate(['Opening','Reserved','Closing'],1):
            slide(value,textbox(value+' tag 043'),hidden=index==2)
            facts.append(fact(value+' tag 043',slide=index,slide_name=value))
    elif number == 398:
        slide('Checkpoints',textbox('Central note'),textbox('Central note')+textbox('Annex note'))
        facts += [fact('Central note',slide=1,type='paragraph'),fact('Central note',slide=1,type='speaker_notes'),
                  fact('Annex note',slide=1,type='speaker_notes')]
    elif number == 399:
        auto = ('<style:style style:name="SpanStrong" style:family="text"><style:text-properties fo:font-weight="bold"/></style:style>'
                '<style:style style:name="SpanLean" style:family="text"><style:text-properties fo:font-style="italic"/></style:style>')
        slide('Rule review',textbox('<text:span text:style-name="SpanStrong">Named record</text:span> and '
                                   '<text:span text:style-name="SpanLean">direct witness</text:span>'))
        facts += [fact('Named record and direct witness',slide=1,runs=[{'text':'Named record','marks':['bold']},
                   {'text':' and '},{'text':'direct witness','marks':['italic']}])]
    elif number == 400:
        for index,filename in enumerate(['sign-north.png','sign-south.png'],1):
            png = BytesIO()
            Image.new('RGB',(90,65),(210,220,230) if index==1 else (230,220,210)).save(png,'PNG')
            media['Pictures/'+filename] = png.getvalue()
            slide('Image owner '+str(index),'<draw:frame><svg:title>Unpublished image title</svg:title>'
                  f'<draw:image xlink:href="Pictures/{filename}"/></draw:frame>'+textbox('Approval plate'))
            facts.append(fact('Approval plate',slide=index))
    elif number == 401:
        slide('Early',textbox('Scope begins'))
        native = ('<table:table table:name="Tail"><table:table-row><table:table-cell>'+p('Appendix entry')+
                  '</table:table-cell><table:table-cell>'+p('058')+'</table:table-cell></table:table-row></table:table>')
        slide('Late table','<draw:frame>'+native+'</draw:frame>',textbox('Appendix entry'))
        facts += [fact('Scope begins',slide=1),fact(rows=[['Appendix entry','058']],slide=2),
                  fact('Appendix entry',slide=2,type='speaker_notes')]
    elif number == 402:
        slide('Released','<draw:frame presentation:class="title"><draw:text-box><text:p/></draw:text-box></draw:frame>'
              '<draw:frame draw:name="Filled body"><draw:text-box>'+p('Printed active proposal')+'</draw:text-box></draw:frame>')
        facts.append(fact('Printed active proposal',slide=1,type='paragraph'))
    elif number == 403:
        for index,value in enumerate(['Earlier funding note','Later sealed note'],1):
            slide('Same agenda',textbox('Owner body '+str(index)),textbox(value))
            facts.extend([fact('Owner body '+str(index),slide=index,slide_name='Same agenda'),
                          fact(value,slide=index,slide_name='Same agenda',type='speaker_notes')])
    else:
        first = '<draw:g draw:transform="translate(1cm 1cm)">'+textbox('First grouped box')+'</draw:g>'
        second = '<draw:g draw:transform="translate(5cm 3cm)">'+textbox('Second grouped box')+'</draw:g>'
        def mini(value):
            return ('<draw:frame><table:table><table:table-row><table:table-cell>'+p(value)+
                    '</table:table-cell></table:table-row></table:table></draw:frame>')
        slide('Paired frames',first+mini('Column chart 041')+second+mini('Column chart 042'))
        facts.extend([fact('First grouped box',slide=1),fact(rows=[['Column chart 041']],slide=1),
                      fact('Second grouped box',slide=1),fact(rows=[['Column chart 042']],slide=1)])
    return specimen(key,odb('ODP',''.join(slides),auto=auto,media=media),'Held-out regional deck',
                    'Independent OpenDocument page and drawing markup',facts=facts)


def build(key):
    fmt,number = key.split('-')
    return {'ODT':odt,'ODS':ods,'ODP':odp}[fmt](key,int(number))


RECIPES = {f'{fmt}-{number}':build for fmt in KINDS for number in range(397,405)}
