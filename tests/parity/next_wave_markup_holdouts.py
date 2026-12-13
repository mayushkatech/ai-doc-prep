"""Separate authoring sources for the markup and notebook holdouts."""

import json

from fieldwork_track import fact

HTML = [
    ('<article><p aria-hidden="true">Consolidation ticket</p><p>Consolidation ticket</p></article>',
     [fact('Consolidation ticket', count=2)], []),
    (('<table><caption>East depot records</caption><thead><tr><th>Dock</th><th>Serial</th></tr></thead>'
     '<tbody><tr><td>Dock A</td><td>T041</td></tr></tbody><tbody><tr><td>Dock B</td><td>T042</td></tr></tbody>'
     '<tfoot><tr><th>Review</th><td>029</td></tr></tfoot></table>'),
     [fact('East depot records', type='caption'), fact(rows=[['Dock','Serial'],['Dock A','T041'],['Dock B','T042'],['Review','029']])], []),
    ('<dl><dt>Intake</dt><dt>Intake desk</dt><dd>Open until dusk</dd><dt>Returns</dt><dd>Open until dusk</dd></dl>',
     [fact('Intake', type='definition_term'), fact('Intake desk: Open until dusk', label='Intake desk'),
      fact('Returns: Open until dusk', label='Returns')], []),
    ('<p>Leave before <time datetime="2030-01-04">noon</time> and sign <abbr title="transfer register">TR</abbr>.</p>',
     [fact('Leave before noon and sign TR.')], ['2030-01-04','transfer register']),
    ('<p dir="rtl">الطلب <bdi dir="ltr">Q-018A</bdi> جاهز</p><p>Final transfer 58</p>',
     [fact('الطلب Q-018A جاهز'), fact('Final transfer 58')], []),
    (('<article><p>North attendant</p><blockquote><p>Open from noon</p></blockquote>'
     '<p>South attendant</p><blockquote><p>Open from noon</p></blockquote></article>'),
     [fact('North attendant'), fact('Open from noon', count=2, quote_depth=1), fact('South attendant'),
      fact('Open from noon', count=2, quote_depth=1)], []),
    ('<p><textarea>  Review of pallet 087</textarea></p><pre>    Review of pallet 087\n    Countersigned</pre>',
     [fact('Review of pallet 087', type='paragraph'), fact('    Review of pallet 087\n    Countersigned', type='code')], []),
    (('<template><h2>Visit schedule</h2><p>Superseded draft</p></template><h2>Visit schedule</h2>'
     '<p>Label <code>&lt;exit&gt;</code> &amp; marker 016.</p>'),
     [fact('Visit schedule', type='heading', level=2), fact('Label <exit> & marker 016.')], ['Superseded draft']),
]

MD = [
    ('- [x] Call team 038\n- [ ] Call team 039\n\n\\[x] Printed work mark',
     [fact('[x] Call team 038', type='list_item'), fact('[ ] Call team 039', type='list_item'),
      fact('[x] Printed work mark', type='paragraph')], []),
    ('[Release handbook][handbook]\n\n[handbook]: https://example.invalid/handbook\n\nIndependent text appears here.\n\n[other]: https://example.invalid/old',
     [fact('Release handbook'), fact('Independent text appears here.')], ['https://example.invalid/old']),
    ('    - Note intake number\n    - Note intake number\n\n- Note intake number\n  for future use',
     [fact('- Note intake number\n- Note intake number', contains=True, type='code'),
      fact('Note intake number for future use', type='list_item')], []),
    ('| Station | Ledger | Type |\n| :--- | ---: | :---: |\n| East | Q041 |\n| West | Q042 | Printed | Retired |',
     [fact(rows=[['Station','Ledger','Type'],['East','Q041',''],['West','Q042','Printed']])], ['Retired']),
    ('\\--- Published on Tuesday\n\n---\n\n    --- Literal code\n\nClosing paragraph 026',
     [fact('--- Published on Tuesday'), fact('--- Literal code', contains=True, type='code'), fact('Closing paragraph 026')], []),
    ('Use permit [^a].\n\n[^earlier]: Independent note\n\n[^a]: Permit approved\n\n    Bring original signature\n\n    - Bring paper copy',
     [fact('Use permit [^a].'), fact('Permit approved', contains=True), fact('Bring original signature', contains=True),
      fact('Bring paper copy', contains=True, same_element=True)], []),
    ('`&#35;` stays spelled; &#35; appears in public text.',
     [fact('&#35; stays spelled; # appears in public text.')], []),
    ('---\ntitle: Packing note\nsecondary: Retired headline\n---\n\n# Packing note\n\n> ```text\n> Checked stock\n> `````\n\nNext packing line',
     [fact('title: Packing note\nsecondary: Retired headline', part='front_matter'), fact('Packing note', type='heading', level=1),
      fact('Checked stock', type='code', quote_depth=1, contains=True), fact('Next packing line')], []),
]

RST = [
    ('.. sidebar:: Loading tips\n\n   Side advice at noon.\n\nLoading tips\n------------\n\nBody advice at dusk.',
     [fact('Side advice at noon.'), fact('Loading tips', type='heading'), fact('Body advice at dusk.')], []),
    ('.. topic:: Approval checklist\n\n   - Check the original\n\n     - See the copy\n\nNext task\n---------\n\nFinish separately.',
     [fact('Check the original', type='list_item', list_level=0), fact('See the copy', type='list_item', list_level=1),
      fact('Next task', type='heading'), fact('Finish separately.')], []),
    ('| Reverse the record\n| Reverse the record\n\n- Reverse the record',
     [fact('Reverse the record\nReverse the record'), fact('Reverse the record', type='list_item')], []),
    ('.. csv-table:: Referral counts\n   :header: "Depot", "Date"\n\n   "Annex, East", "17 May"\n   "Annex, West", "23 May"',
     [fact('Referral counts', type='caption'), fact(rows=[['Depot','Date'],['Annex, East','17 May'],['Annex, West','23 May']])], []),
    (">>> print('Dock audit 018')\n- inert console marker\n\nFinal depot response.",
     [fact('Dock audit 018', contains=True), fact('inert console marker', contains=True, same_element=True),
      fact('Final depot response.')], []),
    ('.. admonition:: Holiday routing\n\n   First depot is closed.\n\n.. admonition:: Holiday routing\n\n   Second depot stays open.',
     [fact('Holiday routing', count=2), fact('First depot is closed.'), fact('Holiday routing', count=2),
      fact('Second depot stays open.')], []),
    ('Approvals__ are filed at Depot_.\n\n.. _Depot: https://example.invalid/depot\n\n__ https://example.invalid/approvals',
     [fact('Approvals are filed at Depot.')], []),
    ('.. Archived copy shows obsolete plate\n   Retired line\n\nCurrent checkpoint\n\nPole : article : material\n    Use the smaller case.\n    Keep its matching tag.',
     [fact('Current checkpoint'), fact('Pole', contains=True), fact('Keep its matching tag.', contains=True, same_element=True)],
     ['Archived copy shows obsolete plate','Retired line']),
]

ORG = [
    ('* Follow up with TODO Manual\n\n* TODO Hand off custody',
     [fact('Follow up with TODO Manual', type='heading'), fact('TODO Hand off custody', type='heading')], []),
    ('* Before dawn\n:PROPERTIES:\n:LOCATION: Side door\n:END:\n\n* After dark\n:PROPERTIES:\n:LOCATION: Rear door\n:END:',
     [fact('Before dawn', type='heading', properties={'location':'Side door'}),
      fact('After dark', type='heading', properties={'location':'Rear door'})], []),
    ('* Recovery note\n:LOGBOOK:\n- Audit thought 041\n:END:\n\nConfirmed transfer after noon.',
     [fact('Recovery note', type='heading'), fact('Confirmed transfer after noon.')], []),
    ('Return [fn:note] and [fn::Open in person].\n\n[fn:note] Return only one.\n  Match the original.',
     [fact('Return 1 and 2.'), fact('Return only one. Match the original.', contains=True), fact('Open in person')], []),
    ('- Starting receipt\n\n1. [@9] Manual intake\n2. Second printed item\n\nSeparate proof stamped.',
     [fact('Starting receipt', type='list_item', list_kind='ul'), fact('Manual intake', contains=True, list_kind='ol'),
      fact('Second printed item', type='list_item', list_kind='ol'), fact('Separate proof stamped.')], []),
    ('- Seal =PACK::A= :: Sign with both witnesses',
     [fact('Seal PACK::A: Sign with both witnesses', type='field')], []),
    ('#+BEGIN_QUOTE\nFirst archived copy.\n\n: FILE NOTE 047\n\nVerified after close.\n#+END_QUOTE',
     [fact('First archived copy.', quote_depth=1), fact('FILE NOTE 047\n', quote_depth=1, type='code'),
      fact('Verified after close.', quote_depth=1)], []),
    (('#+begin_src text\nPersistent label\n#+END_SRC\n\n#+RESULTS:\n: Filed at 072\n\n'
     '* Archived note\n#+begin_example\nFiled at 072\n#+END_EXAMPLE'),
     [fact('Persistent label\n', type='code'), fact('Filed at 072\n', type='code', count=2),
      fact('Archived note', type='heading'), fact('Filed at 072\n', type='code', count=2)], []),
]

RTF = [
    (r'Release \uc1\u-10179?\u-8698? complete', [fact('Release 😆 complete')], []),
    (r'\uc1 \u937?{\uc2 \u937!!}\u937? final stamp', [fact('ΩΩΩ final stamp')], []),
    (r"\uc1 \u937\'3f058 remains", [fact('Ω058 remains')], []),
    (r'{\b Stamped \plain Plain {\i Reviewed}} After', [fact('Stamped Plain Reviewed After')], []),
    (r'{\field{\*\fldinst OUTER PRIVATE}{\fldrslt Original {\field{\*\fldinst INNER INSTRUCTION}{\fldrslt 071}}}} signed',
     [fact('Original 071 signed')], ['OUTER PRIVATE','INNER INSTRUCTION']),
    (r'{\info{\title Intake log}{\subject Old book}}Intake log\par Separate catalogue heading',
     [fact('Intake log'), fact('Separate catalogue heading')], ['Old book']),
    None,  # 403 uses an independent Word export below.
    (r'{\upr{Earlier substitute}{\*\ud \uc1\u937? chosen}}\par 1. Advance\par Independent handoff\par 1. Advance',
     [fact('Ω chosen'), fact('1. Advance', count=2), fact('Independent handoff'), fact('1. Advance', count=2)],
     ['Earlier substitute']),
]


def notebook(key):
    number = int(key[-3:])
    cells, facts = [], []

    def add(kind, source, label, **meta):
        item = dict(id=meta.pop('identity', f'cell-{len(cells)+1}'), cell_type=kind, source=source, metadata=meta.pop('metadata', {}), **meta)
        cells.append(item)
        facts.append(fact(label, notebook_cell=len(cells), part='cell_source', cell_id=item['id']))
        return item

    def output(item, kind, expected, **props):
        saved = {'output_type':kind, **props}
        item.setdefault('outputs', []).append(saved)
        facts.append(fact(expected, notebook_cell=len(cells), part='cell_output', output_index=len(item['outputs'])))
        return saved

    if number == 397:
        first = add('code','first_capture','first_capture',execution_count=1)
        output(first,'display_data','Primary stored judgement', data={'text/plain':'Primary stored judgement'},
               metadata={'display_id':'released-route'})
        second = add('code','second_capture','second_capture',execution_count=2)
        output(second,'display_data','Later stored judgement', data={'text/plain':'Later stored judgement'},
               metadata={'display_id':'released-route'})
    elif number == 398:
        for text, value in [('First pallet','Plate 281'),('Later pallet','Plate 282')]:
            item = add('markdown',text,text,attachments={'plate.txt':{'text/plain':value}})
            facts.append(fact(value, part='cell_attachment', attachment='plate.txt', notebook_cell=len(cells)))
    elif number == 399:
        add('code','','',execution_count=11,outputs=[])
        second = add('code','stored_task','stored_task',execution_count=None)
        output(second,'stream','Late owner output', name='stdout', text='Late owner output')
    elif number == 400:
        result = add('code','saved_diagnosis','saved_diagnosis',execution_count=4)
        output(result,'error','ReceiptError: owner missing', ename='ReceiptError', evalue='owner missing', traceback=[])
        output(result,'display_data','Recovered independent result', data={'text/html':'<p>Recovered independent result</p>'}, metadata={})
    elif number == 401:
        add('markdown','Working inputs','Working inputs')
        add('raw','Close the parcel after review','Close the parcel after review',metadata={'tags':['unsafe-looking-note']})
    elif number == 402:
        result = add('code','archival_print','archival_print',execution_count=2)
        output(result,'stream','Dispatch 😊 closed', name='stdout', text=['Dispatch \ud83d', '\ude0a closed'])
    elif number == 403:
        result = add('code','stored_table','stored_table',execution_count=14)
        table = '<table><tr><td>Published total</td><td>47<table><tr><td>Earlier 46</td></tr></table></td></tr></table>'
        result['outputs']=[{'output_type':'display_data','data':{'text/html':table},'metadata':{}}]
        facts.append(fact(rows=[['Published total','47 Earlier 46']], notebook_cell=1, part='cell_output', output_index=1,
                          nested_tables=[{'row':0,'column':1,'rows':[['Earlier 46']]}]))
    else:
        for source, saved in [('capture_A','Default owner 018'),('capture_B','New kernel owner 019')]:
            item = add('code',source,source,identity='old-collision',execution_count=1)
            output(item,'stream',saved,name='stdout',text=saved)
    return json.dumps({'nbformat': 4, 'nbformat_minor': 5, 'metadata': {}, 'cells': cells}, ensure_ascii=True), facts, []


SOURCES = {'HTML': HTML, 'MD': MD, 'ORG': ORG, 'RST': RST, 'RTF': RTF}


def nested_rtf(key):
    from docx import Document
    from next_wave import specimen
    from next_wave_office import save_docx
    from office_track_export import desktop_export

    document = Document()
    row = document.add_table(rows=1, cols=2).rows[0]
    owner = row.cells[0]
    owner.paragraphs[0].text = 'Outer register 061'
    owner.add_table(rows=1, cols=1).rows[0].cells[0].text = 'Confirmed preflight 062'
    owner.paragraphs[-1].text = 'End owner 063'
    row.cells[1].text = 'Separate counter 064'
    data = desktop_export(save_docx(document), 'docx', 'rtf')
    rows = [['Outer register 061\nConfirmed preflight 062 End owner 063', 'Separate counter 064']]
    return specimen(key, data, 'Independent nested dispatch register', 'Microsoft Word native RTF export',
                    facts=[fact(rows=rows, part='body')])


def build(key):
    from next_wave import specimen

    fmt, number = key.split('-')
    if key == 'RTF-403':
        return nested_rtf(key)
    if fmt == 'IPYNB':
        markup, expected, absent = notebook(key)
    else:
        markup, expected, absent = SOURCES[fmt][int(number)-397]
        if fmt == 'HTML':
            markup = '<!doctype html><html><body>' + markup + '</body></html>'
        if fmt == 'RTF':
            markup = r'{\rtf1\ansi ' + markup + '}'
    return specimen(key, markup.encode(), 'Independent document-room source', f'Separately authored {fmt} specimen',
                    facts=expected, absent=absent)


RECIPES = {f'{fmt}-{number}': build for fmt in [*SOURCES,'IPYNB'] for number in range(397,405)}
