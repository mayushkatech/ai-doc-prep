"""Source-labelled presentation shapes, rendered order, notes and table coordinates."""

from io import BytesIO
from zipfile import ZipFile

from bs4 import BeautifulSoup
from fixtures import Case, archive
from interactions import build as interact
from odf import draw, opendocument, presentation, table, text
from pilot import stable_package
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches


def feature(group, units):
    slides=[]
    def item(kind, string, **props): return {"kind":kind,"text":string,**props}
    for enabled,v in units:
        body=[]
        if not enabled:body=[item("p",v)]
        elif group==10:body=[item("title","Title "+v),item("p","Body "+v)]
        elif group==11:
            for suffix in ("First","Second"):slides.append([item("title","Report "+v),item("p",suffix+" "+v)])
            continue
        elif group==12:
            slides.extend([[item("p","Before "+v)],[],[item("p","After "+v)]]);continue
        elif group==13:body=[item("table","",rows=[["Left "+v,"","Right "+v]])]
        elif group==14:body=[item("overlay",v)]
        elif group==15:body=[item("title","Report "+v),item("left","West "+v),item("right","East "+v)]
        elif group==16:body=[item("bullet","West "+v+"\ncontinued"),item("bullet","East "+v)]
        elif group==17:body=[item("p",v),item("notes",v)]
        elif group==18:body=[item("chart",v)]
        elif group==19:
            slides.extend([[item("p","Revised first "+v)],[item("p","Former first "+v)]]);continue
        slides.append(body)
    return slides


def bitmap(label=None):
    from PIL import Image, ImageDraw, ImageFont
    im=Image.new("RGB",(420,110), (220,235,247))
    if label:
        ImageDraw.Draw(im).text((8,10),label,fill="black",font=ImageFont.truetype("arial.ttf",42))
    out=BytesIO();im.save(out,format="PNG");return out.getvalue()


def pptx(slides,g,alternate=False):
    doc=Presentation()
    for body in (reversed(slides) if g==19 else slides):
        has_title=any(it["kind"]=="title" for it in body)
        slide=doc.slides.add_slide(doc.slide_layouts[5 if has_title else 6])
        for index,it in enumerate(body):
            kind,s=it["kind"],it["text"]
            y=Inches(1.5 if kind in ("left","right") else 1+index*1.1)
            x=Inches(5.2 if kind=="right" else .6)
            if kind=="title":
                slide.shapes.title.text=s
            elif kind=="notes":
                slide.notes_slide.notes_text_frame.text=s
            elif kind=="table":
                matrix=it["rows"]
                tbl=slide.shapes.add_table(len(matrix),len(matrix[0]),x,y,Inches(8),Inches(1)).table
                for ri,row in enumerate(matrix):
                    for ci,val in enumerate(row):tbl.cell(ri,ci).text=val
            elif kind=="chart":
                chart=CategoryChartData();chart.categories=["West","East"]
                for i,label in enumerate(("Revenue","Cost","Tax")):
                    chart.add_series(label+" "+s,(i+1,i+5))
                graph=slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,x,y, Inches(8), Inches(4),chart).chart
                graph.has_legend=True
            else:
                if kind=="overlay":
                    slide.shapes.add_picture(BytesIO(bitmap()),x,y,Inches(4),Inches(1))
                tb=slide.shapes.add_textbox(x,y,Inches(4),Inches(1.15));tb.name="Ledger "+str(index)
                p=tb.text_frame.paragraphs[0];p.text=s.replace("\n","\v")
                if kind=="bullet":
                    from pptx.oxml.xmlchemy import OxmlElement
                    p.level=0;bullet=OxmlElement("a:buChar");bullet.set("char","•");p._p.get_or_add_pPr().append(bullet)
                if alternate:
                    # A second authored representation splits runs at an inline style transition.
                    run=p.add_run();run.text="";run.font.italic=True
    if g==19:
        seq=doc.slides._sldIdLst
        for node in list(seq):seq.insert(0,node)
    out=BytesIO();doc.save(out);return stable_package(out.getvalue())


def odp(slides,g,alternate=False):
    doc=opendocument.OpenDocumentPresentation()
    for ix,body in enumerate(reversed(slides) if g==19 else slides,1):
        page=draw.Page(name=f"Page {ix}",masterpagename="Standard");doc.presentation.addElement(page)
        for j,it in enumerate(body,1):
            kind,s=it["kind"],it["text"]
            if kind=="notes":
                notes=presentation.Notes();page.addElement(notes)
                frame=draw.Frame(x="1cm",y="1cm",width="20cm",height="4cm");notes.addElement(frame)
            else:
                frame=draw.Frame(name=f"Region {j}",x="12cm" if kind=="right" else "1cm",
                                 y="4cm" if kind in ("left","right") else f"{j*2}cm",width="10cm",height="2cm")
                page.addElement(frame)
            if kind=="title":frame.setAttrNS("urn:oasis:names:tc:opendocument:xmlns:presentation:1.0","class","title")
            if kind=="table":
                tbl=table.Table(name="Ledger "+str(j));frame.addElement(tbl)
                tbl.addElement(table.TableColumn(numbercolumnsrepeated=max(map(len,it["rows"]))))
                for row in it["rows"]:
                    tr=table.TableRow();tbl.addElement(tr)
                    for val in row:
                        cell=table.TableCell(valuetype="string");tr.addElement(cell);cell.addElement(text.P(text=val))
            else:
                box=draw.TextBox();frame.addElement(box)
                if kind=="bullet":
                    li=text.List();box.addElement(li);entry=text.ListItem();li.addElement(entry);parent=entry
                else:parent=box
                p=text.P();parent.addElement(p)
                for i,line in enumerate(s.split("\n")):
                    if i:p.addElement(text.LineBreak())
                    p.addText(line)
    if g==19:
        # Change the final tab order after creating the slides in the reverse order.
        container=doc.presentation
        for page in list(container.childNodes)[::-1]:
            container.removeChild(page);container.addElement(page)
    out=BytesIO();doc.save(out)
    with ZipFile(BytesIO(out.getvalue())) as z:return archive([(n,z.read(n),z.getinfo(n).compress_type) for n in z.namelist()])


def ids():
    return {f"{fmt}-{n:03}" for fmt in ("PPTX","ODP") for n in range(81,161)}


def build(key):
    fmt,num=key.split("-");g=(int(num)-1)//8
    def writer(units,alternate=False):
        slides=feature(g,units)
        if alternate or (fmt == "ODP" and g in (14,18)):
            from office_track_export import desktop_export, libreoffice_export
            exporter = libreoffice_export if alternate and fmt == "ODP" and g in (14,18) else desktop_export
            data = exporter(pptx(slides,g), "pptx", fmt.lower())
        else:
            data = (pptx if fmt=="PPTX" else odp)(slides,g)
        if alternate or (fmt == "ODP" and g in (14,18)):
            verify_slide_export(data, fmt, g, slides)
        return Case(key,data,"office-slide",slides)
    return interact(key,writer)


def verify_slide_export(data, fmt, group, slides):
    from collections import Counter

    from lxml import etree
    with ZipFile(BytesIO(data)) as package:
        paths = [p for p in package.namelist() if p.endswith(".xml") and
                 (p.endswith("content.xml") if fmt == "ODP" else
                  p.startswith(("ppt/slides/slide","ppt/charts/","ppt/notesSlides/notesSlide")))]
        roots = [etree.fromstring(package.read(p)) for p in paths]
    nodes = [x for root in roots for x in root.iter() if isinstance(x.tag,str)]
    counts = Counter(etree.QName(x).localname for x in nodes)
    features = ({"pages":"page", 10:"frame", 11:"frame", 12:"page", 13:"table-cell",
                 14:"image", 15:"frame", 16:"list-item", 17:"notes", 18:"series", 19:"page"}
                if fmt == "ODP" else
                {"pages":"sld", 10:"sp", 11:"sp", 12:"sld", 13:"tc", 14:"pic", 15:"sp",
                 16:"buChar", 17:"notes", 18:"ser", 19:"sld"})
    if counts[features["pages"]] != len(slides) or not counts[features[group]]:
        raise ValueError("Export dropped a slide or its required native feature")
    if group == 18:
        chart_count = sum(it["kind"]=="chart" for slide in slides for it in slide)
        if counts[features[group]] != 3*chart_count or counts["legend"] < chart_count:
            raise ValueError("Export dropped chart series or legend")


def check(case,elements,reference):
    expected=[]
    for ix,body in enumerate(case.gold,1):
        for it in body:
            if it["kind"]=="chart":
                for n,name in enumerate(("Revenue","Cost","Tax")):
                    label=name+" "+it["text"]
                    expected.append((ix,"table",[["Category",label],["West",str(n+1)],["East",str(n+5)]]))
            else:expected.append((ix,it["kind"],it.get("rows",it["text"])))
    source=[e for e in elements if e.get("text") and e.get("type")!="PageBreak"]
    checks={"ordered slide content count":len(source)==len(expected)}
    for i,(el,(ix,kind,value)) in enumerate(zip(source,expected)):
        meta=el.get("metadata",{})
        slide=meta.get("page_number") if reference else el.get("slide")
        ok=slide==ix
        if kind=="table":
            if reference:
                soup=BeautifulSoup(meta.get("text_as_html",""),"html.parser")
                rows=[[td.get_text() for td in tr.find_all(["td","th"],recursive=False)] for tr in soup.find_all("tr")]
            else:rows=el.get("rows")
            ok &= rows==value
        else:
            ok &= el["text"]==value
            if kind=="title":
                ok &= el["type"] in {"heading","Title"} or el.get("slide_role")=="title"
            if kind=="notes":
                ok &= el["type"] in {"speaker_notes","SpeakerNotes"} or el.get("part")=="speaker_notes"
            if kind=="bullet" and not reference:ok &= "list_level" in el
        checks[f"block {i+1} on slide {ix} ({kind})"]=ok
    return checks
