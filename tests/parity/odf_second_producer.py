"""Independent ODFPy constructions for the first ten Writer and Impress features."""
from io import BytesIO
from zipfile import ZipFile

from odf import draw, presentation, style, svg, table, text
from odf.namespaces import PRESENTATIONNS, STYLENS, XMLNS
from odf.opendocument import OpenDocumentPresentation, OpenDocumentText

from fixtures import archive
from office_track_slides import bitmap


def add(parent, element):
    parent.addElement(element)
    return element


def paragraph(parent, value):
    return add(parent, text.P(text=value))


def region(parent, role=None, name=None):
    frame = draw.Frame(x="2cm", y="2cm", width="14cm", height="3cm")
    if name:
        frame.setAttribute("name", name)
    if role:
        frame.setAttrNS(PRESENTATIONNS, "class", role)
    return add(parent, frame)


def label_frame(parent, value, role=None):
    box = add(region(parent, role), draw.TextBox())
    return paragraph(box, value)


def matrix(parent, label, last_cell, repeat=False):
    tbl = add(parent, table.Table(name="Ledger"))
    add(tbl, table.TableColumn(numbercolumnsrepeated=4 if repeat else 3))
    row = add(tbl, table.TableRow())
    props = {"numbercolumnsrepeated": 3} if repeat else {"numbercolumnsspanned": 2}
    paragraph(add(row, table.TableCell(valuetype="string", **props)), label)
    if not repeat:
        add(row, table.CoveredTableCell())
    paragraph(add(row, table.TableCell(valuetype="string")), last_cell)


def build(fmt, group, units):
    doc = OpenDocumentText() if fmt == "ODT" else OpenDocumentPresentation()
    layout = add(doc.automaticstyles, style.PageLayout(name="PrintLayout"))
    add(layout, style.PageLayoutProperties(pagewidth="20cm", pageheight="28cm"))
    master = add(doc.masterstyles, style.MasterPage(name="Standard", pagelayoutname=layout))
    bold = add(doc.styles, style.Style(name="Strong", family="text"))
    add(bold, style.TextProperties(fontweight="bold"))
    plain = add(doc.automaticstyles, style.Style(name="Reset", family="text", parentstylename=bold))
    add(plain, style.TextProperties(fontweight="normal"))
    order = add(doc.styles, text.ListStyle(name="LedgerList"))
    for level in (1, 2):
        add(order, text.ListLevelStyleNumber(level=level, numformat="1", numsuffix="."))
    for i, (target, value) in enumerate(units, 1):
        if fmt == "ODP":
            page = add(doc.presentation, draw.Page(name=f"Page_{i}", masterpagename=master))
            if not target:
                label_frame(page, value)
            elif group == 0:
                label_frame(page, "Title " + value, "title")
            elif group == 1:
                label_frame(page, "Body " + value)
                notes = add(page, presentation.Notes())
                add(notes, draw.PageThumbnail(pagenumber=i, x="2cm", y="1cm", width="4cm", height="3cm"))
                label_frame(notes, "Note " + value)
            elif group == 2:
                group_shape = add(page, draw.G())
                for side in ("West", "East"):
                    label_frame(group_shape, side+" "+value)
            elif group == 3:
                path = doc.addPicture(f"Pictures/sign{i}.png", "image/png", bitmap(value))
                add(region(page), draw.Image(href=path, type="simple", show="embed", actuate="onLoad"))
            elif group == 4:
                p = label_frame(page, "Left")
                add(p, text.Span(stylename=bold, text=value))
                p.addText("Right")
            elif group in (5, 6):
                matrix(region(page), value, "East", repeat=group == 5)
            elif group == 7:
                shape = add(page, draw.CustomShape(x="1cm", y="7cm", width="8cm", height="2cm"))
                paragraph(shape, "Shape " + value)
                add(shape, draw.EnhancedGeometry(type="rectangle"))
                label_frame(page, "Body " + value)
            elif group == 8:
                box = add(region(page), draw.TextBox())
                entry = add(add(box, text.List(stylename=order)), text.ListItem())
                paragraph(entry, "Top " + value)
                paragraph(add(add(entry, text.List()), text.ListItem()), value)
            else:
                label_frame(master, "Reporting office", "footer")
                label_frame(page, "Body " + value)
        elif not target:
            paragraph(doc.text, value)
        elif group == 0:
            base = add(doc.styles, style.Style(name="BaseHeading", family="paragraph"))
            base.setAttrNS(STYLENS, "default-outline-level", "2")
            title = add(doc.automaticstyles, style.Style(name="ReportHeading", family="paragraph", parentstylename=base))
            add(doc.text, text.P(stylename=title, text=value))
        elif group == 1:
            paragraph(doc.text, "Body " + value)
            paragraph(add(master, style.Footer()), "Footer " + value)
        elif group == 2:
            p = paragraph(doc.text, value)
            add(p, text.S(c=4))
            p.addText("units")
        elif group == 3:
            span = add(add(doc.text, text.P()), text.Span(stylename=bold, text="Left"))
            add(span, text.Span(stylename=plain, text=value))
            span.addText("Right")
        elif group == 4:
            path = doc.addPicture(f"Pictures/item{i}.png", "image/png", bitmap())
            frame = region(add(doc.text, text.P()), name=f"Diagram{i}")
            frame.setAttribute("anchortype", "as-char")
            add(frame, draw.Image(href=path, type="simple"))
            add(frame, svg.Desc(text=value))
        elif group == 5:
            note = add(paragraph(doc.text, value), text.Note(id=f"n{i}", noteclass="footnote"))
            add(note, text.NoteCitation(text=str(i)))
            paragraph(add(note, text.NoteBody()), "Note " + value)
        elif group == 6:
            p = paragraph(doc.text, "Left")
            add(p, text.Tab())
            p.addText(value)
        elif group == 7:
            matrix(doc.text, value, "East " + value)
        elif group == 8:
            p = paragraph(doc.text, "Be")
            add(p, text.BookmarkStart(name="ReportID"))
            add(p, text.Span(text=value))
            add(p, text.BookmarkEnd(name="ReportID"))
            p.addText("End")
        else:
            first = add(doc.text, text.List(stylename=order))
            first.setAttrNS(XMLNS, "id", "series")
            paragraph(add(first, text.ListItem()), "West " + value)
            continued = add(doc.text, text.List(stylename=order, continuelist="series"))
            paragraph(add(continued, text.ListItem()), "East " + value)
    out = BytesIO()
    doc.save(out)
    with ZipFile(BytesIO(out.getvalue())) as pkg:
        return archive([(p.filename, pkg.read(p), p.compress_type) for p in pkg.infolist()])
