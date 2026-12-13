"""WordPerfect packet and document-stream fixtures from Corel's WPFF field tables."""
import struct

from fixtures import Case
from interactions import build as interact
from office_track_wpd import encode, prefix
from wp_second_producer import SUPPORTED, independent_case

GROUPS = {6,7,8,9,10,11,12,13,15,16,17,18,19}


def ids():
    return {f"WPD-{n:03}" for n in range(1,161) if (n-1)//8 in GROUPS and (n%8 or n in SUPPORTED)} | {
        f"WPD-{n}" for n in (179,180,181,182,183,184)}


def word(value):
    return struct.pack("<H", value)


def function(group, sub, content=b"", refs=(), flags=0):
    ids = bytes([len(refs)]) + b"".join(map(word,refs)) if refs else b""
    size = word(10 + len(ids) + len(content))
    return (bytes([group,sub]) + size + bytes([flags | (128 if refs else 0)]) +
            ids + word(len(content)) + content + size + bytes([group]))


class Document:
    def __init__(self):
        self.original = prefix()
        self.first = int.from_bytes(self.original[14:16],"little")
        self.count = int.from_bytes(self.original[self.first+2:self.first+4],"little")
        self.packets = []
        self.body = bytearray()
        self.gold = []

    def packet(self, typ, data):
        self.packets.append((typ, data))
        return self.count + len(self.packets) - 1

    def finish(self):
        end = self.first + self.count * 14
        doc_pos = int.from_bytes(self.original[4:8],"little")
        added = len(self.packets) * 14
        head = bytearray(self.original[:end])
        for i in range(1,self.count):
            addr = self.first + 14*i + 10
            offset, = struct.unpack_from("<I",head,addr)
            struct.pack_into("<I",head,addr,offset + added)
        offset = doc_pos + added
        payload = bytearray(self.original[end:doc_pos])
        for typ, data in self.packets:
            head.extend(struct.pack("<BBHHII",0,typ,1,0,len(data),offset))
            payload.extend(data)
            offset += len(data)
        struct.pack_into("<I",head,4,offset)
        struct.pack_into("<H",head,self.first+2,self.count+len(self.packets))
        result = head + payload + self.original[doc_pos:] + self.body
        struct.pack_into("<I",result,20,len(result))
        return bytes(result)

    def add(self, raw, text, **fields):
        self.body.extend(raw)
        self.gold.append(dict(text=text, **fields))

    def paragraph(self, text):
        self.add(encode(text) + b"\xcc", text)

    def story(self, text):
        raw = encode(text) + b"\xcc"
        return self.packet(8, struct.pack("<HII", 1, 10, len(raw)) + raw)

    def heading(self, text, level):
        style = function(0xdd,10,word(0)+bytes([67+level]),refs=(4,),flags=3)
        self.add(style + encode(text) + function(0xdd,11,flags=3) + b"\xcc", text,
                 type="heading", level=level)

    def table(self, cells):
        raw = function(0xd4,42,bytes(8)+word(2)+word(0),flags=3)
        col = function(0xd4,44,b"\0"+word(1800)+bytes(14))
        raw += col*len(cells) + function(0xd4,43,flags=3)
        values = [b"\xcc".join(encode(s) for s in v.split("\n")) for v in cells]
        raw += function(0xd0,10,word(0)).join(values) + function(0xd0,17,word(0))
        self.add(raw, "", rows=[cells])

    def header(self,text,sub=1):
        self.body.extend(function(0xd6,sub,b"\x03\x00",refs=(self.story(text),)))
        self.gold.append({"text":text,"part":"header" if sub<2 else "footer"})

    def note(self, left, right, text):
        raw = function(0xd7,0,refs=(self.story(text),),flags=3) + function(0xd7,1,flags=3)
        self.add(encode(left)+raw+encode(right)+b"\xcc",left+right)
        self.gold.append({"text":text,"part":"footnote"})

    def list_items(self, label):
        self.body.extend(function(0xd8,6,b"\x01\x00"+word(1)))
        for ordinal in (1,2):
            text = label + " item " + str(ordinal)
            marker = function(0xda,12,flags=3)+encode(str(ordinal))+function(0xda,13,flags=3)
            self.add(marker+encode(". "+text)+b"\xcc",text, type="list_item",list_ordinal=ordinal)


def build(key):
    n = int(key[-3:])
    g = (n-1)//8
    def writer(units, alternate=False):
        doc = Document()
        for target,label in units:
            if not target:
                doc.paragraph(label)
            elif n == 179:
                doc.body.extend(function(0xd1,2,b"\x04"))
                doc.header("Later "+label,0)
                doc.paragraph("Opening "+label)
                doc.body.extend(b"\xc7")
                doc.paragraph("Next "+label)
            elif n == 180:
                doc.note("Final "+label, "", "Source "+label)
            elif n == 181:
                doc.paragraph("تقرير 047 AB-47")
            elif n == 182:
                doc.table(["West",label])
                doc.list_items(label)
            elif n == 183:
                doc.paragraph("Body 47")
                ref=doc.story("Page 1")
                typ,_packet=doc.packets[-1]
                contents=encode("Page ")+function(0xda,4,flags=3)+b"1"+function(0xda,5,flags=3)+b"\xcc"
                doc.packets[-1]=(typ,struct.pack("<HII",1,10,len(contents))+contents)
                doc.body.extend(function(0xd6,2,b"\x03\x00",refs=(ref,)))
                doc.gold.append({"text":"Page 1","part":"footer"})
            elif n == 184:
                doc.heading("Closing "+label,2)
                doc.body.extend(b"\xc7")
                doc.paragraph("Next page "+label)
            elif g in (6,15):
                doc.header(label)
                doc.paragraph(label if g==15 else "Body "+label)
            elif g in (7,9):
                def size(value):
                    return function(0xd4,27,struct.pack("<4H",value,0,0,value),refs=(2,))
                first=encode("Pre")
                if g==7:
                    doc.add(first+size(900)+encode(label)+size(600)+b"\xcc","Pre"+label)
                else:
                    face=function(0xd4,26,struct.pack("<4H",600,0,0,600),refs=(2,))
                    doc.add(first+face+encode("é"+label)+b"\xcc","Preé"+label)
            elif g in (8,13):
                doc.table(["West",label+"\nSecond"] if g==8 else ["West "+label,"","East "+label])
            elif g==10:
                for level,text in [(1,label),(2,"West"),(3,"Summary"),(2,"East"),(3,"Summary")]:
                    doc.heading(text,level)
            elif g==11:
                for place in ("West","East"):
                    doc.heading(place+" "+label,1)
                    doc.list_items(label)
            elif g==12:
                doc.note("Before "+label," after","Note "+label)
            elif g==16:
                url="https://example.org/reports/"+label
                address=doc.packet(7,url.encode()+b"\0")
                bookmark=doc.packet(23,word(0))
                raw=function(0xd4,52,b"\x01",refs=(address,bookmark),flags=2)
                doc.add(raw+encode("Open "+label)+function(0xd4,53,flags=2)+b"\xcc","Open "+label,href=url)
            elif g==17:
                doc.table(["West",label])
                doc.paragraph("Caption "+label)
                doc.table(["East",label])
            elif g==18:
                doc.add(encode("Left "+label)+b"\xc7"+encode("Right "+label)+b"\xcc","Left "+label+"\nRight "+label)
            else:
                doc.heading("Empty "+label,1)
                doc.heading("Full "+label,1)
                doc.paragraph("Body "+label)
        case = Case(key,doc.finish(),"wp-structure",doc.gold)
        return independent_case(case, alternate) if n in SUPPORTED else case
    return interact(key,writer) if n<161 else writer([(True,"North47")])


def check(case,elements,reference):
    expected = case.gold
    if 145 <= int(case.id[-3:]) <= 152:
        # A hard page break may produce two elements or two lines of one
        # element. Require each labelled fragment and every neighbouring anchor.
        want = [line for e in expected for line in e["text"].splitlines()]
        got = [line for e in elements for line in e["text"].splitlines()]
        return {"exact fragments in order across the hard page break": got == want}
    extras = {k for k in ("footnote","header","footer") if any(x.get("part")==k for x in expected)}
    def side(e):
        return next((k for k in extras if k in e.get("part","").lower()),"body")
    tests = {}
    for part in ("body",*sorted(extras)):
        want = [e for e in expected if e.get("part","body")==part]
        got = [e for e in elements if e.get("text") and side(e)==part]
        tests[part+" element count"] = len(want)==len(got)
        for i,(w,e) in enumerate(zip(want,got),1):
            if "rows" in w:
                ok = e.get("rows")==w["rows"]
            else:
                ok = w["text"]==e["text"]
            for k in ("type","level","list_ordinal"):
                if k in w:
                    ok &= e.get(k)==w[k]
            if "href" in w:
                ok &= any(r.get("href")==w["href"] for r in e.get("runs",[]))
            tests[f"{part} {i} source facts"] = ok
    return tests
