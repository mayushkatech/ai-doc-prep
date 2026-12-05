"""EPUB package fixtures preserving spine, fallback and member identities."""

from dataclasses import replace
from html import escape
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZIP_STORED

from fieldwork_track import fact
from fixtures import PairedCase, archive
from markup_track_epub import xhtml


ROOT = "OEBPS/book/"


def epub_fixture(key, group, probe, marker, *, alternate=False):
    from next_wave import specimen

    manifest, spine, members, facts, absent = [], [], [], [], []
    warnings = {}

    def resource(name, markup, *, href=None, media="application/xhtml+xml", attributes=""):
        id = f"piece-{len(manifest) + 1}"
        path = ROOT + name
        url = quote(name) if href is None else href
        manifest.append(f'<item id="{id}" href="{url}" media-type="{media}" {attributes}/>')
        members.append((path, xhtml(markup), ZIP_STORED if alternate else ZIP_DEFLATED))
        return id, path

    def use(item, text=None, attrs="", **fields):
        id, path = item
        spine.append(f'<itemref idref="{id}" {attrs}/>')
        if text is not None:
            facts.append(fact(text, spine_index=len(spine), part=path, **fields))

    def chapter(name, text, *, markup=None, attrs=""):
        item = resource(name, markup or "<p>" + escape(text) + "</p>")
        use(item, text, attrs)

    if probe in {1, 6, 7}:
        prefix = {1: "Ledger 41", 6: "A" * 4100, 7: "Before collector's filing"}[probe]
        chapter("guide.xhtml", prefix)
    if group == 0:
        chapter("opening.xhtml", "Open procedure")
        chapter("appendix.xhtml", marker, attrs='linear="no"')
        chapter("following.xhtml", "Follow printed directions")
    elif group == 1:
        primary_id = f"piece-{len(manifest) + 1}"
        primary = resource("custom.bin", "Proprietary placeholder", media="application/vnd.example.guidance",
                           attributes=f'fallback="piece-{len(manifest) + 2}"')
        fallback = resource("fallback.xhtml", f"<p>{escape(marker)}</p>")
        assert primary[0] == primary_id
        use(primary)
        facts.append(fact(marker, spine_index=len(spine), part=fallback[1]))
        absent.append("Proprietary placeholder")
        chapter("following.xhtml", "Following supported chapter")
    elif group == 2:
        item = resource("read.xhtml", f"<p>{escape(marker)}</p>", href="../normal/read.xhtml")
        members[-1] = ("OEBPS/normal/read.xhtml", members[-1][1], members[-1][2])
        use((item[0], "OEBPS/normal/read.xhtml"), marker)
    elif group == 3:
        item = resource("repeat.xhtml", f"<p>{escape(marker)}</p>")
        use(item, marker)
        chapter("between.xhtml", "Intervening map")
        use(item, marker)
    elif group == 4:
        for filename, notes in [("north.xhtml", marker), ("south.xhtml", "Lower station")]:
            item = resource(filename, f'<p>Verified by <a href="#ledger-note">dispatch</a>.</p>'
                                      f'<aside id="ledger-note"><p>{escape(notes)}</p></aside>')
            use(item, notes)
    elif group == 5:
        item = resource("ticket#part.xhtml", f'<h1 id="anchor">{escape(marker)}</h1>')
        use(item, marker, type="heading")
    elif group == 6:
        item = resource("proof.xhtml", f"<p><ruby>Station<rp>(</rp><rt>reading</rt><rp>)</rp> {escape(marker)}</p>")
        use(item, "Station " + marker)
    elif group == 7:
        item = resource("formula.xhtml", '<p><math xmlns="http://www.w3.org/1998/Math/MathML" alttext="Square feet">'
                                          f'<mtext>{escape(marker)}</mtext></math></p><p>Following calculation text</p>')
        use(item, marker)
        facts.append(fact("Following calculation text", spine_index=len(spine), part=item[1]))
    elif group == 8:
        item = resource("photo.xhtml", '<figure><img src="map.png" alt="Printed map"/>'
                        f'<span epub:type="pagebreak" xmlns:epub="http://www.idpf.org/2007/ops">7</span>'
                        f'<figcaption>{escape(marker)}</figcaption></figure>')
        use(item)
        facts.extend([fact("Printed map", image_alt=True, part=item[1]), fact(marker, type="caption", part=item[1])])
    elif group == 9:
        chapter("cover.xhtml", marker)
        use(resource("empty.xhtml", ""))
        warnings["status"] = "partial"
        warnings["warning"] = "No readable text or image description in EPUB spine item OEBPS/book/empty.xhtml."
        chapter("end.xhtml", "Read after empty page")
    elif group == 10:
        chapter("right.xhtml", marker)
        chapter("left.xhtml", "Next logical left page")
    else:
        item = resource("body.xhtml", f'<h1 id="body">{escape(marker)}</h1>')
        use(item, marker, type="heading")
        navigation = f'<nav xmlns:epub="http://www.idpf.org/2007/ops" epub:type="toc"><ol>' \
                     f'<li><a href="body.xhtml#body">{escape(marker)}</a></li><li><a href="body.xhtml#body">Alias</a></li></ol></nav>'
        resource("nav.xhtml", navigation, attributes='properties="nav"')
        absent.append("Alias")
    if probe in {2, 4, 5, 6, 7}:
        end = {2:"Printed note appears twice", 4:"After source section", 5:"Current destination",
               6:"Boundary trailer", 7:"Subsequent owner"}[probe]
        chapter("parent-control.xhtml", end)
        if probe == 2:
            item = resource("parent-control-repeat.xhtml", f"<p>{end}</p>")
            use(item, end)

    progression = ' page-progression-direction="rtl"' if group == 10 else ""
    package = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:receipt:edition:47</dc:identifier>'
               '<dc:title>Reading itinerary</dc:title><dc:language>en</dc:language></metadata><manifest>'
               + "".join(manifest) + "</manifest><spine" + progression + ">" + "".join(spine) + "</spine></package>")
    container = ('<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles>'
                 f'<rootfile full-path="{ROOT}layout.opf" media-type="application/oebps-package+xml"/>'
                 '</rootfiles></container>')
    files = [("mimetype", b"application/epub+zip", ZIP_STORED),
             ("META-INF/container.xml", container.encode(), ZIP_DEFLATED),
             (ROOT + "layout.opf", package.encode(), ZIP_DEFLATED), *reversed(members)]
    case = specimen(key, archive(files), f"EPUB checklist group {group + 1}",
                    "Independently labelled OPF and XHTML package", facts=facts, absent=absent, shared=[marker])
    return replace(case, **warnings)


def build(key):
    group, probe = divmod(int(key[-3:]) - 205, 8)
    if group >= 12:
        from next_wave_workflows import execute

        return execute(key, probe, lambda marker: epub_fixture(key, group - 12, 0, marker),
                       "Regional notice 47", "Regional notice 54")
    first = epub_fixture(key, group, probe, "Regional notice 47")
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": epub_fixture(key, group, probe, "Regional notice 47", alternate=True)})
    return first


RECIPES = {f"EPUB-{number}": build for number in range(205, 397)}
