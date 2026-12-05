"""Independently written EPUB packages and their source-spine annotations."""

from dataclasses import replace
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from fieldwork_track import fact


def build(key):
    from next_wave import specimen

    number = int(key[-3:])
    notes = "Guide/OEBPS/"
    base = '<item id="a" href="body.xhtml" media-type="application/xhtml+xml"/>'
    manifest = base
    spine = '<itemref idref="a"/>'
    chapters = {notes + "body.xhtml": '<p>Intake protocol 061</p>'}
    expected = [fact("Intake protocol 061", part=notes + "body.xhtml", spine_index=1)]
    absent = []
    warning = None
    direction = "ltr"
    if number == 397:
        manifest += ('<item id="appendix" href="appendix.xhtml" media-type="application/xhtml+xml"/>'
                     '<item id="last" href="last.xhtml" media-type="application/xhtml+xml"/>')
        spine += '<itemref idref="appendix" linear="no"/><itemref idref="last"/>'
        chapters[notes + "appendix.xhtml"] = "<p>Operator appendix</p>"
        chapters[notes + "last.xhtml"] = "<p>Closing signature</p>"
        expected += [fact("Operator appendix", part=notes + "appendix.xhtml", spine_index=2),
                     fact("Closing signature", part=notes + "last.xhtml", spine_index=3)]
    elif number == 398:
        manifest += ('<item id="diagram" href="diagram.svg" media-type="image/svg+xml" fallback="transcript"/>'
                     '<item id="transcript" href="diagram.xhtml" media-type="application/xhtml+xml"/>')
        spine += '<itemref idref="diagram"/>'
        chapters[notes + "diagram.xhtml"] = "<p>Intake protocol 062</p>"
        expected += [fact("Intake protocol 062", part=notes + "diagram.xhtml", spine_index=2)]
    elif number == 399:
        manifest = manifest.replace('href="body.xhtml"', 'href="../registered/chapter.xhtml"')
        chapter = "Guide/registered/chapter.xhtml"
        chapters[chapter] = "<p>North ledger</p><p>Closed</p><p>South ledger</p><p>Closed</p>"
        expected = [fact("North ledger", part=chapter, spine_index=1), fact("Closed", part=chapter, spine_index=1, count=2),
                    fact("South ledger", part=chapter, spine_index=1), fact("Closed", part=chapter, spine_index=1, count=2)]
    elif number == 400:
        manifest = manifest.replace('href="body.xhtml"', 'href="approved%23rev.xhtml#release"')
        chapters[notes + "approved#rev.xhtml"] = '<p id="release">Accepted release 6E</p>'
        chapters[notes + "approved"] = '<p>Withdrawn release 6D</p>'
        expected = [fact("Accepted release 6E", part=notes + "approved#rev.xhtml", spine_index=1)]
        absent = ["Withdrawn release 6D"]
    elif number == 401:
        chapter = notes + "body.xhtml"
        chapters[chapter] = ('<p>Record before approval</p><figure><img alt="Valve and case" src="a.jpg"/>'
                             '<span epub:type="pagebreak" id="p47" title="47"/>'
                             '<figcaption>Release picture 071-A</figcaption></figure><p>Final seal 072-A</p>')
        expected = [fact("Record before approval", part=chapter, spine_index=1),
                    fact("Valve and case", part=chapter, spine_index=1, image_alt=True),
                    fact("Release picture 071-A", part=chapter, spine_index=1, type="caption"),
                    fact("Final seal 072-A", part=chapter, spine_index=1)]
    elif number == 402:
        manifest += ('<item id="missing" href="empty.xhtml" media-type="application/xhtml+xml"/>'
                     '<item id="tail" href="tail.xhtml" media-type="application/xhtml+xml"/>')
        spine += '<itemref idref="missing"/><itemref idref="tail"/>'
        chapters[notes + "empty.xhtml"] = ""
        chapters[notes + "tail.xhtml"] = "<p>Recovery registers 106</p>"
        expected += [fact("Recovery registers 106", part=notes + "tail.xhtml", spine_index=3)]
        warning = "No readable text or image description in EPUB spine item Guide/OEBPS/empty.xhtml."
    elif number == 403:
        direction = "rtl"
        chapter = notes + "later.xhtml"
        manifest += '<item id="next" href="later.xhtml" media-type="application/xhtml+xml"/>'
        spine += '<itemref idref="next"/>'
        chapters = {chapter: '<p>Supply copy 42</p>', **chapters}
        expected += [fact("Supply copy 42", part=chapter, spine_index=2)]
    else:
        manifest += '<item id="index" href="toc.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        spine += '<itemref idref="a"/>'
        chapters[notes + "toc.xhtml"] = ('<nav epub:type="toc"><ol><li><a href="body.xhtml">Earlier alias</a></li>'
                                        '<li><a href="body.xhtml">Later alias</a></li></ol></nav>')
        expected += [fact("Intake protocol 061", part=notes + "body.xhtml", spine_index=2)]
        absent = ["Earlier alias", "Later alias"]
    opf = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="record">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="record">holdout-field-record</dc:identifier>'
           '<dc:title>Field publication</dc:title><dc:language>en</dc:language>'
           '<meta property="dcterms:modified">2024-03-23T10:30:00Z</meta></metadata>'
           f'<manifest>{manifest}</manifest><spine page-progression-direction="{direction}">{spine}</spine></package>')
    container = ('<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles>'
                 f'<rootfile full-path="{notes}book.opf" media-type="application/oebps-package+xml"/>'
                 '</rootfiles></container>')
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as publication:
        publication.writestr("mimetype", "application/epub+zip", ZIP_STORED)
        publication.writestr("META-INF/container.xml", container)
        publication.writestr(notes + "book.opf", opf)
        for path, body in chapters.items():
            publication.writestr(path, '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
                                 f'<head><title>Field Record</title></head><body>{body}</body></html>')
        if number == 398:
            publication.writestr(notes + "diagram.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50"/>')
    case = specimen(key, output.getvalue(), "Restricted field-publication source", "Independently written OPF and XHTML",
                    facts=expected, absent=absent)
    return replace(case, status="partial", warning=warning) if warning else case


RECIPES = {f"EPUB-{number}": build for number in range(397, 405)}
