"""PowerPoint XML charts, presentation relationships and slide-local structure."""

from copy import deepcopy
from io import BytesIO

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from fieldwork_track import fact
from fixtures import PairedCase
from pilot import stable_package


def native(key, group, probe, alternate, marker):
    from next_wave import specimen

    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    facts, absent = [], []
    ordinary = "Source slide annotation"

    def box(parent, label, name="Body panel", x=1, y=1):
        result = parent.shapes.add_textbox(Inches(x), Inches(y), Inches(5), Inches(.6))
        result.name = name
        result.text = label
        return result

    def chart(categories, name, values):
        data = CategoryChartData()
        data.categories = categories
        data.add_series(name, values)
        return slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2),
                                      Inches(7), Inches(4), data).chart

    if probe in {1,6}:
        stem = "Approved panel 41" if probe==1 else "Long record " + "A"*4110
        box(slide,stem,"Adjacent control")
        facts.append(fact(stem,slide=1,shape="Adjacent control"))
    if group == 1:
        box(slide,marker)
        slide.notes_slide.notes_text_frame.text = "Author note " + marker
        facts.extend([fact(marker,slide=1,shape="Body panel"),fact("Author note "+marker,slide=1,type="speaker_notes")])
    elif group == 2:
        if not alternate:
            slide._element.set("show","0")
        box(slide,marker,"Hidden authored slide")
        after=deck.slides.add_slide(deck.slide_layouts[6])
        box(after,"Published following slide")
        facts.extend([fact(marker,slide=1),fact("Published following slide",slide=2)])
    elif group == 3:
        chart([marker,"Repeated close","Repeated close"],"Volume",[11,17,21])
        graph=slide.shapes[-1].chart
        cats=graph._chartSpace.find(".//{*}cat")
        namespace="{http://schemas.openxmlformats.org/drawingml/2006/chart}"
        from lxml import etree

        cats.clear()
        reference=etree.SubElement(cats,namespace+"multiLvlStrRef")
        etree.SubElement(reference,namespace+"f").text="Sheet1!$A$2:$B$4"
        cache=etree.SubElement(reference,namespace+"multiLvlStrCache")
        etree.SubElement(cache,namespace+"ptCount",val="3")
        for values in ([marker,"Repeated close","Repeated close"], ["West","West","East"]):
            level=etree.SubElement(cache,namespace+"lvl")
            for index,value in enumerate(values):
                etree.SubElement(etree.SubElement(level,namespace+"pt",idx=str(index)),namespace+"v").text=value
        facts.append(fact(rows=[["Category","Category","Volume"],["West",marker,"11"],["West","Repeated close","17"],
                                 ["East","Repeated close","21"]],part="chart_series",slide=1))
    elif group == 4:
        chart([marker,"Next","Last"],"Count",[None,0,47 if not alternate else 58])
        facts.append(fact(rows=[["Category","Count"],[marker,""],["Next","0"],["Last","47" if not alternate else "58"]],
                          part="chart_series",slide=1))
    elif group == 5:
        table=slide.shapes.add_table(3,3,Inches(1),Inches(2),Inches(7),Inches(2)).table
        matrix=[[marker,"Type","Count"],["","West","47"],["","East","58"]]
        for i,row in enumerate(matrix):
            for j,value in enumerate(row):
                table.cell(i,j).text=value
        table.cell(0,0).merge(table.cell(2,0))
        facts.append(fact(rows=matrix,slide=1))
    elif group == 6:
        for index,text in enumerate((marker,"Nearby upright shape"),1):
            parent=slide.shapes.add_group_shape()
            child=box(parent,text,f"Rotated owner {index}",x=index,y=index)
            parent.rotation=18 if index==1 else 343
            child.rotation=15 if alternate else 22
            facts.append(fact(text,slide=1,shape=f"Rotated owner {index}"))
    elif group == 7:
        secondary=deck.slides.add_slide(deck.slide_layouts[6])
        from pptx.oxml.ns import qn

        inherited=box(secondary,marker,"Shared layout footer")
        element=deepcopy(inherited._element)
        old=inherited._element
        old.getparent().remove(old)
        slide.slide_layout._element.find(".//"+qn("p:spTree")).append(element)
        slide._element.set("showMasterSp","0")
        box(slide,"Override excludes inherited footer")
        box(secondary,"Footer inherited on second slide")
        facts.extend([fact("Override excludes inherited footer",slide=1),
                      fact("Footer inherited on second slide",slide=2),
                      fact(marker,slide=2,shape="Shared layout footer",inherited_from="slide_layout")])
    elif group == 8:
        box(slide,marker,"Native annotation")
        chart(["East","West"],marker,[7,9])
        facts.extend([fact(marker,slide=1,shape="Native annotation"),
                      fact(rows=[["Category",marker],["East","7"],["West","9"]],part="chart_series",slide=1)])
    elif group == 9:
        text=box(slide,"","Bidi marker")
        para=text.text_frame.paragraphs[0]
        para.add_run().text=marker+" "
        rtl=para.add_run()
        rtl.text="الملف"
        rtl._r.get_or_add_rPr().set("lang","ar-SA")
        facts.append(fact(marker+" الملف",slide=1,shape="Bidi marker"))
    elif group == 10:
        for index,url in enumerate(("https://example.invalid/west","https://example.invalid/east"),1):
            item=box(slide,"",f"Link owner {index}",y=index)
            run=item.text_frame.paragraphs[0].add_run()
            run.text=marker
            run.hyperlink.address=url
            facts.append(fact(marker,slide=1,shape=f"Link owner {index}",runs=[{"text":marker,"href":url}]))
    else:
        graph=chart(["Warehouse"],"Count",[47])
        graph.has_title=True
        text=graph.chart_title.text_frame.paragraphs[0]
        text.add_run().text=marker
        text.add_run().text="."
        box(slide,marker+"!","Nearby ordinary panel",y=6)
        facts.extend([fact(marker+".",slide=1,part="chart_title"),
                      fact(marker+"!",slide=1,shape="Nearby ordinary panel")])
    if probe in {2,4,5,6,7}:
        trailer=deck.slides.add_slide(deck.slide_layouts[6])
        label=f"Later verified panel {probe}"
        box(trailer,label)
        facts.append(fact(label,slide=len(deck.slides),shape="Body panel"))
    output=BytesIO()
    deck.save(output)
    data=stable_package(output.getvalue())
    assert len(Presentation(BytesIO(data)).slides)==len(deck.slides)
    return specimen(key,data,f"Native PPTX source feature group {group+1}","Inspected python-pptx native document",
                    facts=facts,absent=absent,shared=[marker])


def build(key):
    group,probe=divmod(int(key[-3:])-205,8)
    if group>=13:
        from next_wave_workflows import execute

        return execute(key,probe,lambda marker:native(key,group-12,0,False,marker),
                       "Approved panel 47","Approved panel 58")
    first=native(key,group,probe,False,"Approved panel 47")
    if probe==3:
        return PairedCase(key,{"original":first,"alternate":native(key,group,probe,True,"Approved panel 47")})
    return first


RECIPES={f"PPTX-{n}":build for n in [*range(213,301),*range(309,397)]}
