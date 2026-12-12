"""EPUB source facts anchored to package paths and actual reading order."""
from dataclasses import replace
from html import escape
from io import BytesIO
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZIP_STORED

from fixtures import Case, PairedCase, archive
from interactions import build as interact
from PIL import Image


def xhtml(fragment):
    return ('<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml">'
            '<head><title>Ledger</title></head><body>'+fragment+'</body></html>').encode()


def book(key, chapters, resources=(), alternate=False, *, second_opf=False, missing=False):
    prefix = "OEBPS/library/"
    manifest, spine, members, facts = [], [], [], []
    for i,(name,markup,labels) in enumerate(chapters,1):
        manifest.append(f'<item id="c{i}" href="{quote(name)}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="c{i}"/>')
        if markup is not None:
            members.append((prefix+name,xhtml(markup)))
        facts.extend([dict(label,part=prefix+name) for label in labels])
    for i,(name,payload,media,props) in enumerate(resources):
        prop = ' properties="'+props+'"' if props else ""
        manifest.append(f'<item id="r{i}" href="{quote(name)}" media-type="{media}"{prop}/>')
        members.append((prefix+name,payload))
    ncx = next((f' toc="r{i}"' for i,r in enumerate(resources) if r[2]=="application/x-dtbncx+xml"),"")
    opf = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:aidocprep:fixture</dc:identifier>'
           '<dc:language>en</dc:language><dc:title>Ledger</dc:title></metadata>'
           '<manifest>'+''.join(manifest)+'</manifest><spine'+ncx+'>'+''.join(spine)+'</spine></package>')
    container = ('<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="'+prefix+'content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    entries = [("mimetype",b"application/epub+zip",ZIP_STORED),("META-INF/container.xml",container.encode(),ZIP_DEFLATED)]
    if second_opf:
        entries.append(("A/first.opf", b'<package><manifest/><spine/></package>', ZIP_DEFLATED))
    entries.append((prefix+"content.opf",opf.encode(),ZIP_DEFLATED))
    # Logical order is never inferred from the ZIP directory.
    entries.extend((n,b,ZIP_STORED if alternate else ZIP_DEFLATED) for n,b in reversed(members))
    return Case(key,archive(entries,streamed=alternate),"markup-blocks",facts,
                status="partial" if missing else "complete", warning="Skipped EPUB spine item" if missing else "")


def build(key, n):
    from literals import FIELDS
    from markup_track import block, boundary, grid, standard
    g = (n-1)//8
    if n in (191,192):
        def labelled(lines):
            return replace(book(key,[("reading.xhtml","".join("<p>"+s+"</p>" for s in lines),[block(s) for s in lines])]),filename="ledger.epub")
        if n==191:
            return PairedCase(key,{"first":labelled(["North 47"]),"second":labelled(["South 58"])})
        first=labelled([f"Entry {i:03} amount {i:03}" for i in range(1,126)])
        return PairedCase(key,{"canonical":first,"preview":replace(first,endpoint="convert")})
    if 161 <= n <= 176:
        entries = []
        for i,(label,value) in enumerate(FIELDS[n]):
            s=label+": "+value
            entries.append((f"units/{i}.xhtml","<p>"+escape(s).replace("\n","<br/>")+"</p>",[block(s)]))
        return book(key,entries)
    if n in (177,178):
        chapters = [("first.xhtml","<p>Before</p>",[block("Before")]),("last.xhtml","<p>After</p>",[block("After")])]
        if n == 177:
            chapters.insert(1,("missing.xhtml",None,[]))
        return book(key,chapters,second_opf=n==178,missing=n==177)
    if 179 <= n <= 184:
        fragment,facts = boundary(n,"HTML")
        return book(key,[("chapter.xhtml",fragment,facts)])
    def writer(units,alternate=False):
        chapters,resources = [],[]
        for i,(target,v) in enumerate(units):
            stem=f"unit{i}"
            def add(markup, facts, tail="main.xhtml", *, stem=stem):
                chapters.append((stem+"/"+tail,markup,facts))
            if not target:
                add(f"<p>{v}</p>",[block(v)])
            elif g >= 10:
                markup,facts=standard(g,v,"HTML")
                add(markup,facts)
            elif g in {0,1,2,7,9}:
                names = {0:["z.xhtml","a.xhtml"],1:["shelf/deep/chapter.xhtml"],
                         2:["spine.xhtml"],7:["chapter with spaces.xhtml"],9:["a/page.xhtml","b/page.xhtml"]}[g]
                for j,name in enumerate(names):
                    s=f"{v} chapter {j+1}"
                    add(f"<p>{s}</p>",[block(s)],name)
                if g==2:
                    resources.append((stem+"/decoy.xhtml",xhtml("<p>Decoy</p>"),"application/xhtml+xml",""))
            elif g==3:
                for current,other in [("one","two"),("two","one")]:
                    uri = other+".xhtml#start"
                    add(f'<h1 id="start">Ledger</h1><p><a href="{uri}">{v} {other}</a></p>',
                        [block("Ledger","heading",level=1),block(v+" "+other,links=[[v+" "+other,uri]])],current+".xhtml")
            elif g==4:
                add(f'<p>Before <img src="image.png" alt="Map {v}"/> after</p>',[block(f"Before Map {v} after")])
            elif g==5:
                add(f"<p>{v}</p>",[block(v)])
                resources.extend([(stem+"/contents.ncx",f'<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/"><navMap><navPoint id="one"><navLabel><text>{v}</text></navLabel><content src="main.xhtml"/></navPoint></navMap></ncx>'.encode(),"application/x-dtbncx+xml",""),
                                  (stem+"/nav.xhtml",xhtml(f'<nav xmlns:epub="http://www.idpf.org/2007/ops" epub:type="toc"><ol><li><a href="main.xhtml">{v}</a></li></ol></nav>'),"application/xhtml+xml","nav")])
            elif g==6:
                add(f"<h1>Cover {v}</h1>",[block("Cover "+v,"heading",level=1)],"cover.xhtml")
            elif g==8:
                add(f"<table><tbody><tr><td>First</td><td>7</td></tr></tbody><tbody><tr><td>{v}</td><td>8</td></tr></tbody></table>",
                    [grid([["First","7"],[v,"8"]])])
            if target and g in (4,6):
                img=BytesIO()
                Image.new("RGB",(16,16),"white").save(img,format="PNG")
                resources.append((stem+"/image.png",img.getvalue(),"image/png","cover-image" if g==6 else ""))
        return book(key,chapters,resources,alternate)
    return interact(key,writer)
