"""Native binary decks exported from separately labelled slide objects."""

from io import BytesIO

from fieldwork_track import fact
from fixtures import PairedCase
from office_track_export import desktop_export
from pilot import stable_package


def chart_deck(key, group, probe, marker, alternate):
    from base64 import b64encode

    from deck_native_track import bitmap, graph_object
    from markup_track_ppt import b64, encode
    from next_wave import specimen

    native_slot = ("Hold" if alternate else "Dock") + marker.rsplit(" ",1)[-1]
    chart, data = graph_object(native_slot)
    object_label = data[1][0]
    preview = "CLOSED PROOF 061"
    recipe = ["slide"]
    facts = []
    if probe in {1, 6}:
        lead = "Earlier register 041" if probe == 1 else "L" * 4040
        recipe.append("p\t" + b64(lead))
        facts.append(fact(lead, slide=1))
    if group == 5:
        facts.append(fact(preview, contains=True, slide=1, part="object_preview"))
    attachment = bitmap(preview if group == 5 else None)
    recipe.append("graph\t" + b64encode(chart).decode() + "\t" + b64encode(attachment).decode())
    facts.append(fact(rows=data, part="chart_datasheet", slide=1))
    recipe.extend(["slide", "title\t" + b64(object_label)])
    facts.append(fact(object_label, slide=2))
    if probe in {2,4,5,7}:
        label = f"Regular handoff {probe}"
        recipe.append("p\t" + b64(label))
        facts.append(fact(label, slide=2))
    encoded = encode("\n".join(recipe))
    return specimen(key, encoded, "Legacy deck retains distinct chart and slide text", "HSLF native chart and labelled preview",
                    facts=facts, shared=[object_label])


def native(key, group, probe, marker, alternate=False):
    from next_wave import specimen
    from PIL import Image, ImageDraw, ImageFont
    from pptx import Presentation
    from pptx.oxml.ns import qn
    from pptx.util import Inches

    if group in {1, 5}:
        return chart_deck(key, group, probe, marker, alternate)
    deck = Presentation()
    blank = deck.slide_layouts[6]
    slide = deck.slides.add_slide(blank)
    labels, absent = [], []

    def box(parent, value, y, x=1):
        item = parent.shapes.add_textbox(Inches(x), Inches(y), Inches(5), Inches(.65))
        item.text = value
        return item

    if probe == 1:
        box(slide, "Draft panel 041", .15)
        labels.append(fact("Draft panel 041", slide=1))
    elif probe == 6:
        opening = deck.slides.add_slide(blank)
        for index in range(8):
            box(opening, f"Archive panel {index+1:02}", .5 + index * .55)
            labels.append(fact(f"Archive panel {index+1:02}", slide=2))
    facts = []
    if group == 2:
        outer = slide.shapes.add_group_shape()
        inner = outer.shapes.add_group_shape()
        box(inner, marker, 2, 1 if not alternate else 2)
        box(outer, "Independent group register 41", 3)
        box(slide, "Separate report register 41", 4)
        facts += [fact(value, slide=1) for value in [marker, "Independent group register 41", "Separate report register 41"]]
    elif group == 3:
        template = deck.slide_layouts[1]
        master = template.slide_master
        plate = box(slide, "General master routing", .12)
        properties = plate._element.find(".//" + qn("p:cNvPr"))
        properties.set("name", "Master label")
        master._element.find(".//" + qn("p:spTree")).append(plate._element)
        if alternate:
            slide._element.set("showMasterSp", "0")
        box(slide, marker, 2)
        following = deck.slides.add_slide(template)
        following.placeholders[1].text = "Local body on slide two"
        facts.extend([fact(marker, slide=1), fact("General master routing", part="slide_master", slide=len(deck.slides)),
                      fact("Local body on slide two", slide=len(deck.slides))])
    elif group == 4:
        from pptx.oxml import parse_xml

        box(slide, marker, 1)
        note = slide.notes_slide.notes_text_frame.paragraphs[0]
        note.clear()
        note.add_run().text = "Résumé "
        xml = 'http://schemas.openxmlformats.org/drawingml/2006/main'
        date_field = (2,"datetime2","May 13") if alternate else (2,"datetime1","13 May")
        for identity, kind, value in [(1,"slidenum","1"),date_field]:
            timestamp = (f'<a:fld xmlns:a="{xml}" id="{{00000000-0000-0000-0000-{identity:012d}}}" '
                         f'type="{kind}"><a:rPr/><a:t>{value}</a:t></a:fld>')
            note._p.append(parse_xml(timestamp))
            note.add_run().text = " / " if identity == 1 else " restored"
        facts += [fact(marker,slide=1), fact("Résumé",contains=True,slide=1,type="speaker_notes"),
                  fact("restored",contains=True,same_element=True,slide=1,type="speaker_notes")]
    elif group == 6:
        table = slide.shapes.add_table(3, 2, Inches(.75), Inches(1.75), Inches(6), Inches(2)).table
        table.cell(0, 0).text = marker
        table.cell(0, 0).merge(table.cell(2, 0))
        for index, value in enumerate(["First count", "Second count", "Later count" if not alternate else "Revised count"]):
            table.cell(index, 1).text = value
        expected = [[marker, "First count"], ["", "Second count"], ["", "Later count" if not alternate else "Revised count"]]
        box(slide, "Following editable side panel", 5)
        facts.extend([fact("Following editable side panel", slide=1), fact(rows=expected, slide=1)])
    elif group == 7:
        bitmap = Image.new("RGB", (625, 102), "white")
        ImageDraw.Draw(bitmap).text((10, 15), marker, font=ImageFont.truetype("arial.ttf", 54), fill="black")
        encoded = BytesIO()
        bitmap.save(encoded, format="PNG")
        picture = slide.shapes.add_picture(BytesIO(encoded.getvalue()), Inches(1), Inches(1.5))
        description = "Source image parcel-47.png" if not alternate else "Source image parcel-58.png"
        picture._element.find(".//" + qn("p:cNvPr")).set("descr", description)
        box(slide, "Independent visible approval", 4)
        facts.extend([fact("Independent visible approval", slide=1),
                      fact(marker, slide=1, method="ocr", description=description)])
    elif group == 8:
        box(slide, marker, 1)
        box(slide, "Approval continues in the body", 2 if not alternate else 3)
        facts.extend([fact(marker, slide=1), fact("Approval continues in the body", slide=1)])
    elif group == 9:
        for index, note in enumerate(["First author annotation", "Second author annotation" if not alternate else "Later author annotation"], 1):
            current = slide if index == 1 else deck.slides.add_slide(blank)
            number = list(deck.slides).index(current) + 1
            box(current, marker, .6)
            current._element.cSld.set("name", "Same authored slide label")
            current.notes_slide.notes_text_frame.text = note
            facts += [fact(marker, slide=number), fact(note, slide=number, type="speaker_notes")]
    elif group == 10:
        first = box(slide, marker, 1)
        box(slide, marker, 3, 4)
        following = deck.slides.add_slide(blank)
        first.click_action.target_slide = following
        box(following, "Click-through landing panel", 1)
        facts.extend([fact(marker, count=2, slide=1), fact("Click-through landing panel", slide=len(deck.slides))])
    else:
        box(slide, "Opening panel\n" + marker + "\nFinal marked line", 2)
        following = deck.slides.add_slide(blank)
        box(following, marker + ("-next" if not alternate else "-later"), 1)
        facts.extend([fact("Opening panel", contains=True, slide=1), fact(marker, contains=True, same_element=True, slide=1),
                      fact("Final marked line", contains=True, same_element=True, slide=1),
                      fact(marker + ("-next" if not alternate else "-later"), slide=len(deck.slides))])

    if probe in {2, 4, 5, 7}:
        tail = deck.slides.add_slide(blank)
        value = f"Review slide {probe:02}"
        box(tail, value, 2)
        facts.append(fact(value, slide=len(deck.slides)))
    encoded = BytesIO()
    deck.save(encoded)
    data = desktop_export(stable_package(encoded.getvalue()), "pptx", "ppt")
    import olefile

    with olefile.OleFileIO(BytesIO(data)) as native_file:
        stream = native_file.openstream("PowerPoint Document").read()
        assert marker.encode("utf-16-le") in stream or marker.encode("latin-1") in stream or group == 7
    if probe == 6:
        insert = next((index for index, label in enumerate(facts) if label['fields']['slide'] > 2), len(facts))
        facts[insert:insert] = labels
    else:
        facts = labels + facts
    return specimen(key, data, f"PowerPoint binary source group {group+1}", "Microsoft PowerPoint binary export",
                    facts=facts, absent=absent, shared=[marker])


def build(key):
    group, probe = divmod(int(key[-3:]) - 205, 8)
    if group >= 12:
        from next_wave_workflows import execute

        return execute(key, probe, lambda marker: native(key, group - 12, 0, marker), "Approval 047", "Approval 058")
    original = native(key, group, probe, "Approval 047")
    if probe == 3:
        return PairedCase(key, {"original": original, "alternate": native(key, group, probe, "Approval 047", True)})
    return original


GROUPS = range(1, 12)
RECIPES = {f"PPT-{205+8*(group + offset)+probe}": build
           for offset in (0, 12) for group in GROUPS for probe in range(8)}
