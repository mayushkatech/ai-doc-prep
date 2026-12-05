"""WordPerfect 6 development inputs using the public corpus specimen's native prefix."""

from dataclasses import replace
from hashlib import sha256
import json

from fixtures import Case, PairedCase
from interactions import build as interact
from literals import FIELDS
from pilot import ROOT
from wp_second_producer import SUPPORTED, independent_case

GROUPS={0,1,2,3,4,5,14}
LITERALS=set(FIELDS)


def ids():
    nums={n for n in range(1,161) if (n-1)//8 in GROUPS and (n%8 or n in SUPPORTED)}
    return {f"WPD-{n:03}" for n in nums|LITERALS|{178,191,192}}


def prefix():
    name="wordperfect.wpd"
    info=json.loads((ROOT/"tests/corpus_sources.json").read_text())[name]
    data=(ROOT/info["local"] if "local" in info else ROOT/".runtime/corpus/files"/name).read_bytes()
    if sha256(data).hexdigest()!=info["sha256"]:raise ValueError("WordPerfect specimen digest changed")
    start=int.from_bytes(data[4:8],"little")
    return data[:data.index(b"APPENDIX",start)]


def encode(text):
    # WordPerfect International 1:6 combining acute, WP Typographic 4:17 one half.
    specials={" ":b"\x80","é":b"\xf0\x29\x01\xf0","\u0301":b"\xf0\x06\x01\xf0",
              "½":b"\xf0\x11\x04\xf0"}
    for char, (charset, index) in {"−":(6,0), "–":(4,33), "ت":(13,64), "ر":(13,88),
                                   "ق":(13,128), "ي":(13,156)}.items():
        specials[char] = bytes((0xf0, index, charset, 0xf0))
    return b"".join(specials[c] if c in specials else c.encode("ascii") for c in text)


def build(key):
    n=int(key[-3:])
    start=prefix()
    def labelled(lines,filename=""):
        data=start+b"\xcc".join(encode(s) for s in lines)+b"\xcc"
        return Case(key,data,"office-wpd",lines,filename=filename)
    if n in LITERALS:
        lines=[f"{a}: {b}" for a,b in FIELDS[n]]
        if n in {166,167,172}:
            # WPFF E124 stores the full Unicode scalar as a little-endian DWORD.
            # E125 closes the paired reference after its legacy display fallback.
            from wp_structure_track import Document, function
            document = Document()
            for line in lines:
                for char in line:
                    if char.isascii():
                        document.body.extend(encode(char))
                    else:
                        number = ord(char).to_bytes(4, "little")
                        document.body.extend(function(0xe1, 0x24, b"?\x01" + number, flags=3))
                        document.body.extend(b"?" + function(0xe1, 0x25, flags=3))
                document.body.append(0xcc)
            return Case(key, document.finish(), "office-wpd", lines)
        if n==173:
            lines=["Code: AB-01"]
            # WP's invisible soft end of line is a layout wrap, with the hard hyphen retained.
            return Case(key,start+b"Code:\x80AB\x84\x8601\xcc","office-wpd",lines)
        return labelled(lines)
    if n==178:return labelled(["Original WordPerfect record","Terminal ledger value 0047"],"document")
    if n==191:
        return PairedCase(key,{label:labelled([s],"ledger.wpd") for label,s in [("first","North 47"),("second","South 58")]})
    if n==192:
        f=labelled([f"Entry {i:03} count {i}" for i in range(1,126)])
        return PairedCase(key,{"canonical":f,"preview":replace(f,endpoint="convert")})
    group=(n-1)//8
    def writer(units,alternate=False):
        raw=[];want=[]
        for target,value in units:
            v=encode(value)
            if not target:raw.append(v);want.append(value);continue
            if group==0:raw.append(b"Caf\xf0\x29\x01\xf0\x80"+v);want.append("Café "+value)
            elif group==1:raw.append(b"Book\x82keeper\x80"+v);want.append("Bookkeeper "+value)
            elif group==2:raw.append(b"AB\x84"+v);want.append("AB-"+value)
            elif group==3:raw.extend([b"Before\x80"+v,b"End\x80"+v]);want.extend(["Before "+value,"End "+value])
            elif group==4:
                # Center justification and left reset copied from the public WPD's first heading.
                raw.append(bytes.fromhex("d3050c0000010002000c00d3")+v+bytes.fromhex("d3050c0007010000020c00d3"));want.append(value)
            elif group==5:
                tab=bytes.fromhex("e0 00 08 00 00 08 00 e0")
                raw.append(b"West"+tab+v+tab+b"East");want.append("West "+value+" East")
            elif group==14:
                raw.append(b"Pre\xf2\x0c\xf2"+v+b"\xf3\x0c\xf3\xf2\x0a\xf2End\xf3\x0a\xf3");want.append("Pre"+value+"End")
        data = start+b"\xcc".join(raw)+b"\xcc"
        case = Case(key,data,"office-wpd",want)
        if n in SUPPORTED:
            # The primary specimen has a document-size field in its extended header.
            case.data = data[:20] + len(data).to_bytes(4,"little") + data[24:]
            return independent_case(case, alternate)
        return case
    return interact(key,writer)


def check(case,elements,reference):
    import unicodedata
    def norm(text):
        if int(case.id[-3:]) in range(41,49):
            text=" ".join(text.split())
        return unicodedata.normalize("NFC",text)
    return {"exact ordered WordPerfect paragraphs":[norm(e["text"]) for e in elements if e["text"]]==[norm(s) for s in case.gold]}
