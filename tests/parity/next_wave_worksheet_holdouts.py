"""Source-labelled worksheet packages serialized independently of workbook builders."""

from io import BytesIO
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

from fieldwork_track import fact

TRANSITIONAL = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
STRICT = "http://purl.oclc.org/ooxml/spreadsheetml/main"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"


def text(addr, value):
    return f'<c r="{addr}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'


def row(number, cells, hidden=False):
    visibility = ' hidden="1"' if hidden else ''
    return f'<row r="{number}"{visibility}>' + ''.join(cells) + '</row>'


def raw_book(sheets, *, ns=TRANSITIONAL, comments=None, external=False):
    base = 'http://purl.oclc.org/ooxml/officeDocument/relationships' if ns == STRICT else (
            'http://schemas.openxmlformats.org/officeDocument/2006/relationships')
    output = BytesIO()
    parts = {}
    worksheet_types = []
    for index, (name, state, contents, filters) in enumerate(sheets, 1):
        part = f'xl/worksheets/sheet{index}.xml'
        worksheet_types.append(f'<Override PartName="/{part}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        parts[part] = f'<worksheet xmlns="{ns}"><sheetData>{contents}</sheetData>{filters}</worksheet>'
    overrides = '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    if comments:
        overrides += '<Override PartName="/xl/comments1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml"/>'
        parts['xl/worksheets/_rels/sheet1.xml.rels'] = (f'<Relationships xmlns="{PKG}"><Relationship Id="comment" '
                                                      f'Type="{base}/comments" Target="../comments1.xml"/></Relationships>')
        parts['xl/comments1.xml'] = f'<comments xmlns="{ns}">{comments}</comments>'
    if external:
        overrides += '<Override PartName="/xl/externalLinks/externalLink1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.externalLink+xml"/>'
        parts['xl/externalLinks/externalLink1.xml'] = (f'<externalLink xmlns="{ns}" xmlns:r="{base}">'
            '<externalBook r:id="path"><sheetNames><sheetName val="Warehouse"/></sheetNames></externalBook></externalLink>')
        parts['xl/externalLinks/_rels/externalLink1.xml.rels'] = (f'<Relationships xmlns="{PKG}">'
            f'<Relationship Id="path" Type="{base}/externalLinkPath" Target="signed-earlier.xlsx" TargetMode="External"/></Relationships>')
    parts['[Content_Types].xml'] = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                   + overrides + ''.join(worksheet_types) + '</Types>')
    parts['_rels/.rels'] = (f'<Relationships xmlns="{PKG}"><Relationship Id="document" Type="{base}/officeDocument" '
                            'Target="xl/workbook.xml"/></Relationships>')
    book_links = [f'<Relationship Id="p{index}" Type="{base}/worksheet" Target="worksheets/sheet{index}.xml"/>'
                  for index in range(1,len(sheets)+1)]
    if external:
        book_links.append(f'<Relationship Id="external" Type="{base}/externalLink" Target="externalLinks/externalLink1.xml"/>')
    parts['xl/_rels/workbook.xml.rels'] = f'<Relationships xmlns="{PKG}">' + ''.join(book_links) + '</Relationships>'
    names = ''.join(f'<sheet name={quoteattr(name)} sheetId="{index}" state="{state}" r:id="p{index}"/>'
                    for index,(name,state,_,_) in enumerate(sheets,1))
    references = '<externalReferences><externalReference r:id="external"/></externalReferences>' if external else ''
    parts['xl/workbook.xml'] = f'<workbook xmlns="{ns}" xmlns:r="{base}"><sheets>{names}</sheets>{references}</workbook>'
    with ZipFile(output, 'w', ZIP_DEFLATED) as package:
        for name, xml in parts.items():
            package.writestr(name, xml)
    return output.getvalue()


def build(key):
    from next_wave import specimen

    number = int(key[-3:])
    name, state = "Receipt register", "visible"
    body, expected, extra = [], [], {}
    sheets = []
    worksheet_filters = ''
    comments = None

    def sheet_row(ordinal, records, values, hidden=False):
        body.append(row(ordinal, records, hidden))
        expected.append(fact(rows=[values], sheet=name, row=str(ordinal), sheet_state=state))

    if number == 397:
        sheet_row(3, [text('B3','Rack opening 041'), '<c r="F3"><v>72</v></c>'], ['Rack opening 041','72'])
        extra['cells_include'] = [{'sheet':name,'cell':'B3','value':'Rack opening 041'}, {'sheet':name,'cell':'F3','value':'72'}]
    elif number == 398:
        sheet_row(5, ['<c r="C5" t="e"><f>1/0</f><v>#DIV/0!</v></c>', text('D5','#DIV/0!')], ['#DIV/0!','#DIV/0!'])
        extra['cells_include'] = [{'sheet':name,'cell':'C5','value_type':'error','cached':'#DIV/0!'},
                                  {'sheet':name,'cell':'D5','value_type':'string','value':'#DIV/0!'}]
    elif number == 399:
        sheet_row(8, ['<c r="G8" t="inlineStr"><is><t>東京</t><rPh sb="0" eb="2"><t>とうきょう</t></rPh></is></c>',
                      text('H8','東京')], ['東京','東京'])
        extra['cells_include'] = [{'sheet':name,'cell':'G8','value':'東京'}, {'sheet':name,'cell':'H8','value':'東京'}]
    elif number == 400:
        sheet_row(1, [text('A1','Region'),text('B1','Count')], ['Region','Count'])
        sheet_row(2, [text('A2','Filtered outlet'),text('B2','018')], ['Filtered outlet','018'], True)
        sheet_row(3, [text('A3','Manually hidden'),text('B3','019')], ['Manually hidden','019'], True)
        sheet_row(9, [text('D9','Late report 020')], ['Late report 020'])
        worksheet_filters = '<autoFilter ref="A1:B2"><filterColumn colId="0"><filters><filter val="Other outlet"/></filters></filterColumn></autoFilter>'
    elif number == 401:
        sheet_row(82, [('<c r="J82" t="inlineStr"><is><r><rPr><b/></rPr><t xml:space="preserve">  Final </t></r>'
                       '<r><rPr><i/></rPr><t xml:space="preserve"> receipt </t></r></is></c>')], ['  Final  receipt '])
        expected[-1]['fields']['formatted_cells'] = [{'row':0,'column':0,'runs':[
            {'text':'  Final ','marks':['bold']},{'text':' receipt ','marks':['italic']}]}]
    elif number == 402:
        sheet_row(2, ['<c r="F2"><f t="array" ref="F2:F3">SEQUENCE(2,1,18)</f><v>18</v></c>',text('G2','18')], ['18','18'])
        sheet_row(3, ['<c r="F3"><v>19</v></c>'], ['19'])
        extra['cells_include'] = [{'sheet':name,'cell':'F2','formula_attributes':{'t':'array','ref':'F2:F3'},'cached':'18'},
                                  {'sheet':name,'cell':'G2','value_type':'string','value':'18'}]
    elif number == 403:
        sheet_row(2, ['<c r="B2" t="str"><f>\'[1]Warehouse\'!C2</f><v>Saved release 043</v></c>',
                      text('G2','Selected local row')], ['Saved release 043','Selected local row'])
        extra['cells_include'] = [{'sheet':name,'cell':'B2','formula':"'[1]Warehouse'!C2", 'cached':'Saved release 043'}]
    else:
        sheet_row(2, [text('C2','First approval')], ['First approval'])
        sheet_row(9, [text('H9','Later approval')], ['Later approval'])
        expected += [fact('Sign separately', type='comment', author='R. Ibrahim', cell='C2', sheet=name),
                     fact('Sign separately', type='comment', author='M. Ruiz', cell='H9', sheet=name)]
        comments = ('<authors><author>R. Ibrahim</author><author>M. Ruiz</author></authors><commentList>'
                    '<comment ref="C2" authorId="0"><text><t>Sign separately</t></text></comment>'
                    '<comment ref="H9" authorId="1"><text><t>Sign separately</t></text></comment></commentList>')
        for owner, status, label in [('History shelf','hidden','Stored reference 017'),('Sealed shelf','veryHidden','Stored reference 018')]:
            sheets.append((owner,status,row(1,[text('A1',label)]),''))
            expected.append(fact(label,sheet=owner,sheet_state=status,row='1'))
    all_sheets = [(name,state,''.join(body),worksheet_filters), *sheets]
    payload = raw_book(all_sheets, ns=STRICT if number==397 else TRANSITIONAL, comments=comments, external=number==403)
    return specimen(key, payload, 'Independent worksheet register', 'Hand-authored worksheet and OPC relationships',
                    facts=expected, **extra)


RECIPES = {f'XLSX-{number}':build for number in range(397,405)}
