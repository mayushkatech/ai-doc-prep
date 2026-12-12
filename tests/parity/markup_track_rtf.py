"""RTF source written in control words, with independently declared visible facts."""
from io import BytesIO
from pathlib import Path

from fixtures import Case
from interactions import build as interact
from markup_track import block, grid
from PIL import Image


def table(vals):
    coords = "".join(r"\cellx"+str(1200*i) for i in range(1,len(vals)+1))
    return r"\trowd" + coords + " " + "".join(v+r"\cell " for v in vals)+r"\row\pard "


def feature(g,v,i):
    headings=lambda s,l: block(s,"heading",level=l)
    if g==0:
        return r"{\uc2\u937??} "+v,[block("Ω "+v)]
    if g==1:
        return r"{\ansicpg1250 \'8a} "+v,[block("Š "+v)]
    if g==2:
        return r"{\b West {\i "+v+r"} East}",[block("West "+v+" East",marks={"bold":"West "+v+" East","italic":v})]
    if g==3:
        return r"L\{"+v+r"\}\\R",[block("L{"+v+"}\\R")]
    if g==4:
        return r"{\*\audit Invalid decoy}"+v,[block(v)]
    if g in (5,16):
        return r'{\field{\*\fldinst HYPERLINK "https://example.org/ledger"}{\fldrslt '+v+'}}',[block(v)]
    if g==6:
        return (r"{\footerf First "+v+r"}{\footer Default "+v+r"}Body "+v,
                [block("Body "+v),block("First "+v,part="footerf"),block("Default "+v,part="footer")])
    if g in (7,13):
        vals=["West","","Right "+v]
        return table(vals),[grid([vals])]
    if g==8:
        return r"Line "+v+r"\line Next\par Tail "+v,[block("Line "+v+"\nNext"),block("Tail "+v)]
    if g==9:
        image=BytesIO()
        Image.new("RGB",(8,8),"blue").save(image,format="PNG")
        return r"Before {\pict\pngblip\picw8\pich8 "+image.getvalue().hex()+"}After "+v,[block("Before After "+v)]
    if g==10:
        src=(r"\pard\outlinelevel0 Parent "+v+r"\par\pard\outlinelevel1 Sub "+v+
             r"\par\pard\outlinelevel2 Detail "+v+r"\par\pard\outlinelevel1 Sub "+v)
        return src,[headings("Parent "+v,1),headings("Sub "+v,2),headings("Detail "+v,3),headings("Sub "+v,2)]
    if g==11:
        return (r"\pard\outlinelevel0 First "+v+r"\par\pard\ls1\ilvl0 Alpha\par\pard\outlinelevel0 Second "+
                v+r"\par\pard\ls2\ilvl0 Beta", [headings("First "+v,1),block("Alpha","list_item",list_id=1),
                headings("Second "+v,1),block("Beta","list_item",list_id=2)])
    if g==12:
        return r"Before{\super 1}{\footnote Note "+v+"}after",[block("Before1after",marks={"superscript":"1"}),block("Note "+v,part="footnote")]
    if g==14:
        return r"We{\b st}{\i "+v+"}",[block("West"+v,marks={"bold":"st","italic":v})]
    if g==15:
        return r"{\header "+v+"}"+v,[block(v,part="header"),block(v,part="body")]
    if g==17:
        return table(["West",v])+r"Caption "+v+r"\par "+table(["East",v]),[
            grid([["West",v]]),block("Caption "+v),grid([["East",v]])]
    if g==18:
        return "West "+v+r"\page East "+v,[block("West "+v),block("East "+v)]
    return r"\pard\outlinelevel0 Empty "+v+r"\par\sect\pard\outlinelevel0 Full "+v+r"\par\pard Body "+v,[
        headings("Empty "+v,1),headings("Full "+v,1),block("Body "+v)]


def build(key,n):
    if n==177:
        return Case(key,Path(__file__).with_name("markup-encrypted.zip").read_bytes(),"children",
                    [["END.txt","Readable sibling"]],"partial","Encrypted ZIP entry: private.rtf","envelope.zip")
    if n>=178:
        def doc(body,facts):
            return Case(key,(r"{\rtf1\ansi "+body+"}").encode("ascii"),"markup-blocks",facts)
        if n==178:
            labels=[f"Passage {i:02d}" for i in range(1,31)]
            return doc(r"\page ".join(labels),[block(v) for v in labels])
        if n==179:
            return doc(r"\titlepg{\headerf }{\header Later header}First\page Second",[
                block("Later header",part="header"),block("First"),block("Second")])
        if n==180:
            return doc(r"Terminal Z{\super 1}{\footnote Last note}",[
                block("Terminal Z1",marks={"superscript":"1"}),block("Last note",part="footnote")])
        if n==181:
            word="تقرير"
            return doc(r"\rtlpar "+ "".join(r"\u"+str(ord(c))+"?" for c in word)+r" {\ltrch ID-047}",[block(word+" ID-047")])
        if n==182:
            return doc(table(["West","47"])+r"\pard\ls1\ilvl0 First item",[grid([["West","47"]]),block("First item","list_item",list_id=1)])
        if n==183:
            return doc(r"{\footer Page {\field{\*\fldinst PAGE}{\fldrslt 1}}}Body 7",[block("Body 7",part="body"),block("Page 1",part="footer")])
        if n==184:
            return doc(r"\pard\outlinelevel0 Final heading\par\page\pard Following passage",
                       [block("Final heading","heading",level=1),block("Following passage")])
    group=(n-1)//8
    def writer(units,alternate=False):
        parts, facts=[],[]
        for i,(target,v) in enumerate(units,1):
            src,items=feature(group,v,i) if target else (v,[block(v)])
            parts.append(src)
            facts.extend(items)
        # The canonical export separates header/body/footer stories.
        facts=([b for b in facts if b.get("part","").startswith("header")]+
               [b for b in facts if b.get("part","body")=="body"]+
               [b for b in facts if b.get("part","body")!="body" and not b.get("part","").startswith("header")])
        controls = ""
        if group == 11:
            controls = (r"{\*\listtable{\list\listsimple{\listlevel\levelnfc0\levelstartat1"
                        r"{\leveltext\'02\'00.;}{\levelnumbers\'01;}}\listid1}}"
                        r"{\*\listoverridetable{\listoverride\listid1\listoverridecount0\ls1}"
                        r"{\listoverride\listid1\listoverridecount0\ls2}}")
        source= r"{\rtf1\ansi\deff0"+(r"{\fonttbl{\f0\fnil Arial;}}" if alternate else "")+controls+r"\pard "+r"\par\pard ".join(parts)+"}"
        return Case(key,source.encode("ascii"),"markup-blocks",facts,
                    "partial" if group==9 else "complete","Embedded RTF pictures" if group==9 else "")
    return interact(key,writer)
