"""Native OpenDocument structures with explicit document, sheet and slide ownership."""

from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from fieldwork_track import fact
from fixtures import PairedCase, archive
from odf_track import NS, cell, frame, grid, package, para, textbox


def writer(key, group, marker, probe, alternate):
    from next_wave import specimen

    markup, facts, stories, styles, masters, expected_stories = "", [], "", "", "", []
    if group == 1:
        markup = ('<text:list text:style-name="Ordinal" xml:id="series"><text:list-item>' + para("First entry")
                  + '<text:list><text:list-item text:start-value="3">' + para(marker)
                  + '</text:list-item></text:list></text:list-item></text:list>'
                  '<text:list text:continue-list="series"><text:list-item>' + para("Following outer item")
                  + '</text:list-item></text:list>')
        facts = [fact("First entry", type="list_item"), fact(marker, type="list_item"),
                 fact("Following outer item", type="list_item")]
    elif group == 2:
        styles = '<style:style style:name="Revised" style:family="paragraph" style:master-page-name="NewMaster"/>'
        stories = "<style:header>" + para("Previous head") + "</style:header>"
        masters = ('<style:master-page style:name="NewMaster" style:page-layout-name="Layout"><style:header>'
                   + para(marker) + '</style:header><style:footer>' + para("New footer")
                   + '</style:footer></style:master-page>')
        markup = '<text:p text:style-name="Revised">Body for new master</text:p>'
        facts = [fact("Body for new master")]
        expected_stories = [fact(marker, part="header", page_style="NewMaster"),
                            fact("New footer", part="footer", page_style="NewMaster")]
    elif group == 3:
        markup = (frame("<svg:desc>Float description</svg:desc>" + textbox(para(marker)))
                  + grid(cell("Depot") + cell("47"), "Account") + para("Table caption"))
        facts = [fact(marker), fact(rows=[["Depot","47"]]), fact("Table caption")]
    elif group == 4:
        attached = ('<text:note text:id="n1" text:note-class="footnote"><text:note-citation>1</text:note-citation>'
                    '<text:note-body>' + para(marker) + grid(cell("Saved note matrix"), "Note table")
                    + '</text:note-body></text:note>')
        markup = para("Open" + attached + " result")
        facts, expected_stories = [fact("Open result")], [fact(marker, part="footnote")]
    elif group == 5:
        markup = para('<text:bookmark-start text:name="record"/><text:span text:style-name="Emphasis">'
                      + marker[:8] + '</text:span><text:span text:style-name="Plain">' + marker[8:]
                      + '</text:span><text:bookmark-end text:name="record"/>')
        facts = [fact(marker)]
    elif group == 6:
        markup = ('<table:table table:name="Outer"><table:table-row><table:table-cell office:value-type="string">'
                  + para("Before nested table") + grid(cell(marker) + cell("Inner value"), "Inner")
                  + para("Outer ending") + '</table:table-cell></table:table-row></table:table>')
        facts = [fact("Before nested table", contains=True), fact(rows=[[marker,"Inner value"]]),
                 fact("Outer ending", contains=True)]
    elif group == 7:
        styles = ('<style:style style:name="Break" style:family="paragraph"><style:paragraph-properties '
                  'fo:break-before="page"/></style:style>')
        markup = para("Earlier body") + f'<text:p text:style-name="Break">{marker}</text:p>'
        facts = [fact("Earlier body"), fact(marker)]
    elif group == 8:
        markup = f'<text:h text:outline-level="1">{marker}</text:h>' + para("Appendix content")
        stories = "<style:footer>" + para(marker) + "</style:footer>"
        facts, expected_stories = [fact(marker,type="heading"), fact("Appendix content")], [fact(marker,part="footer")]
    elif group == 9:
        markup = para('<text:bookmark-start text:name="internal-anchor"/><text:bookmark-end text:name="internal-anchor"/>'
                      f'<text:bookmark-ref text:reference-format="text" text:ref-name="internal-anchor">{marker}</text:bookmark-ref>')
        facts = [fact(marker)]
    elif group == 10:
        markup = para(marker[:8] + '<text:hidden-text text:condition="ooow:true" text:is-hidden="true" '
                      'text:string-value="Earlier hidden proof"/>' + marker[8:])
        facts = [fact(marker)]
    else:
        markup = para("Prior " + '<text:soft-page-break/>' + marker) + para("Hard paragraph boundary")
        facts = [fact("Prior \n" + marker), fact("Hard paragraph boundary")]
    if probe == 1:
        markup = para("Comparable report 41") + markup
        facts.insert(0, fact("Comparable report 41"))
    elif probe > 3 or probe == 2:
        tail = f"Licensed ordinary neighbour {probe}"
        markup += para(tail)
        facts.append(fact(tail))
    if alternate:
        markup = "<!-- Alternate ODF writer metadata -->" + markup
    blob = package("ODT", markup, stories, {}, styles, masters)
    return specimen(key, blob, f"Native ODT structured case group {group+1}", "Inspected OpenDocument XML",
                    facts=facts, story_facts=expected_stories, shared=[marker])


def slides(key, group, marker, probe, alternate):
    from next_wave import specimen

    blocks, facts = [], []
    box = lambda text: frame(textbox(para(text)))

    def sheet(name, xml, *labels):
        blocks.append(f'<draw:page draw:name="{name}" draw:master-page-name="Standard">{xml}</draw:page>')
        facts.extend(fact(text, slide=len(blocks), slide_name=name, **other) for text, other in labels)

    if probe in {1,6}:
        label = f"Introductory source {probe}"
        sheet("Intro", box(label), (label, {}))
    if group == 1:
        sheet("Notes", box(marker) + "<presentation:notes>" + box("First note") + box(marker) + "</presentation:notes>",
              (marker, {"part":None}), ("First note", {"part":"speaker_notes"}), (marker, {"part":"speaker_notes"}))
    elif group == 2:
        contents = box('<text:span text:style-name="Emphasis">' + marker
                       + '</text:span><text:span text:style-name="Plain"> displayed</text:span>')
        sheet("Styled", contents, (marker+" displayed",{}))
    elif group == 3:
        contents = ('<draw:g draw:transform="translate(1cm 0cm)"><draw:g draw:transform="translate(0cm '
                    + ("2cm" if alternate else "3cm") + ')">' + box(marker) + '</draw:g>' + box("Parent shape") + '</draw:g>')
        sheet("Groups", contents, (marker,{}), ("Parent shape",{}))
    elif group == 4:
        matrix = [[marker+"\nSecond line","Value"]]
        sheet("Agenda", frame(grid(cell(marker+"<text:line-break/>Second line")+cell("Value"),"Agenda grid")), (None,{"rows":matrix}))
    elif group == 5:
        for name, text, caption in [("Map East", marker, "Eastern caption"),("Map West","Later heading","Western caption")]:
            sheet(name, box(text)+box(caption), (text,{}), (caption,{}))
    elif group == 6:
        footer = frame(textbox(para(marker)), "Updated footer", 'presentation:class="footer"')
        sheet("Override", box("Opened section")+footer, ("Opened section",{}),(marker,{}))
    elif group == 7:
        listing = '<text:list text:style-name="Ordinal"><text:list-item>' + para(marker) \
                  + '<text:list><text:list-item>' + para("Indented item") + '</text:list-item></text:list></text:list-item></text:list>'
        sheet("Reopened list",frame(textbox(listing)),(marker,{"type":"list_item"}),("Indented item",{"type":"list_item"}))
    elif group == 8:
        matrix = [[marker,"47"]]
        contents = frame(grid(cell(marker)+cell("47"),"Near note")) + "<presentation:notes>" + box("Near note 47") + "</presentation:notes>"
        sheet("Separate media",contents,(None,{"rows":matrix}),("Near note 47",{"part":"speaker_notes"}))
    elif group == 9:
        placeholder = frame(textbox(para("")), "Title", 'presentation:class="title" presentation:placeholder="true"')
        sheet("Title placeholder",placeholder+box(marker),(marker,{}))
    elif group == 10:
        for text, note in [(marker,"First agreed note"),("Later public slide","Later agreed note")]:
            sheet("Duplicated name",box(text)+"<presentation:notes>"+box(note)+"</presentation:notes>",
                  (text,{}),(note,{"part":"speaker_notes"}))
    else:
        sheet("Visible plot regions",frame(grid(cell(marker)+cell("6"),"Left"))+frame(grid(cell("Other series")+cell("8"),"Right")),
              (None,{"rows":[[marker,"6"]]}),(None,{"rows":[["Other series","8"]]}))
    if probe > 3 or probe == 2:
        value = f"Later labelled section {probe}"
        sheet("Next",box(value),(value,{}))
    body = ("<!-- alternate document -->" if alternate else "")+"".join(blocks)
    return specimen(key, package("ODP",body,"",{}),f"Native ODP source group {group+1}",
                    "Inspected OpenDocument presentation structure",facts=facts)


def sheets(key, group, marker, probe, alternate):
    from next_wave import specimen
    from office_track_sheets import Grid, ods

    matrix = Grid()
    own = "Price register"
    row = probe+2
    special = {1:"Remote end of grid", 2:"", 3:"#DIV/0!", 4:"Filtered row", 5:"Outside print range",
               6:"14.25 EUR", 7:"Note cell", 8:"Next physical row", 9:"Early styled value",
               10:"2024-06-24T13:03:00+02:00", 11:"Repeated bands"}
    value = special[group]
    matrix.cell(own,row,3,marker)
    matrix.cell(own,row,5,"Register body")
    matrix.cell(own,row,7,value, **({"note":"Second agreement"} if group == 7 else {}))
    if group == 1:
        matrix.merges[own].append(f"C{row}:D{row}")
    elif group == 3:
        matrix.cell(own,row,9,"#DIV/0!")
    elif group == 4:
        matrix.cell(own,row+1,4,"Manually hidden")
    elif group == 5:
        matrix.cell(own,row+2,13,"Late real owner")
    elif group == 8:
        matrix.merges[own].append(f"C{row}:D{row+1}")
        matrix.cell(own,row+1,5,"After covered range")
    elif group == 11:
        matrix.merges[own].extend((f"C{row}:D{row}",f"C{row+1}:F{row+1}"))
        matrix.cell(own,row+1,3,marker)
    features = {2:{"formula":'of:=""'},3:{"formula":"of:=1/0"},6:{"value-type":"currency","value":"14.25","currency":"EUR"},
                10:{"value-type":"date","date-value":value}}
    ns = {prefix:f"{{{namespace}}}" for prefix,namespace in NS.items()}
    with ZipFile(BytesIO(ods(matrix,False))) as z:
        parts = {name:z.read(name) for name in z.namelist()}
        tree = ET.fromstring(parts["content.xml"])
        table = tree.find(".//"+ns["table"]+"table")
        candidates = [node for node in table.iter(ns["table"]+"table-cell") if node.findtext(ns["text"]+"p") == value]
        if group == 2:
            candidates = [node for node in table.iter(ns["table"]+"table-cell")
                          if node.find(ns["text"]+"p") is not None and not node.findtext(ns["text"]+"p")]
        for name, setting in features.get(group,{}).items():
            prefix = "table" if name=="formula" else "office"
            candidates[0].set(ns[prefix]+name,setting)
        if group == 4:
            for record in table.iter(ns["table"]+"table-row"):
                if any(text.text in {value,"Manually hidden"} for text in record.iter(ns["text"]+"p")):
                    record.set(ns["table"]+"visibility", "filter" if alternate else "collapse")
        elif group == 5:
            table.set(ns["table"]+"print-ranges", "'Price register'.C1:E9")
        if alternate:
            ET.indent(tree)
        parts["content.xml"] = ET.tostring(tree,encoding="utf-8")
        data = archive([(name,payload,z.getinfo(name).compress_type) for name,payload in parts.items()])
    expected = matrix.facts("ODS")
    if group == 6:
        next(cell for cell in expected["cells"] if cell["cell"]==f"G{row}").update(value_type="currency",cached="14.25")
    elif group == 10:
        next(cell for cell in expected["cells"] if cell["cell"]==f"G{row}").update(value_type="date")
    return specimen(key, data, f"Native ODS source group {group+1}",
                    "Inspected OpenDocument worksheet data", grid=expected)


SOURCES = {"ODT":writer,"ODS":sheets,"ODP":slides}


def build(key):
    fmt, number = key.split("-")
    group, probe = divmod(int(number)-205,8)
    make = SOURCES[fmt]
    marker = "Regional permit 47"
    if group >= 13:
        from next_wave_workflows import execute

        return execute(key,probe,lambda text:make(key,group-12,text,0,False),marker,"Regional permit 58")
    first = make(key,group,marker,probe,False)
    if probe == 3:
        return PairedCase(key,{"original":first,"alternate":make(key,group,marker,probe,True)})
    return first


RECIPES = {f"{fmt}-{n}": build for fmt in SOURCES for n in [*range(213,301),*range(309,397)]}
