"""ZIP members, compression, recovery and source paths for the numbered checklist."""

import base64
from io import BytesIO
from itertools import groupby
import warnings
from zipfile import ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED

import pyzipper
from api_cases import labelled_image
from fixtures import Case, Stream, archive
from interactions import build

# A frozen AES member created by pyzipper using the test password "fixture-only".
LOCKED = base64.b64decode("UEsDBBQAAQBjAAAAIVAAAAAAMgAAABYAAAAKAAsAbG9ja2VkLnR4dAGZBwACAEFFAwAA+fGfsu3m4Yrt9N5N4Pq4CsFnhJL7aFb7ZYiWQRfZDoVby804jh9QODepymEMQQJxunFQSwECFAAUAAEAYwAAACFQAAAAADIAAAAWAAAACgALAAAAAAAAAAAAgAEAAAAAbG9ja2VkLnR4dAGZBwACAEFFAwAAUEsFBgAAAAABAAEAQwAAAGUAAAAAAA==")
CORRUPT = b"ORIGINAL-BENCHMARK-CHECKSUM-PAYLOAD"


def zip_case(n):
    key, group = f"ZIP-{n:03}", (n-1)//8
    def writer(units, alternate=False):
        entries, facts = [], []
        warning = ""
        def record(name, value, role="paragraph", compression=ZIP_STORED, raw=None):
            entries.append((name, value.encode() if raw is None else raw, compression))
            facts.append([[name], value, role])
        def nested(name, path, value):
            entries.append((name, archive([(path,value.encode(),ZIP_STORED)]), ZIP_STORED))
            facts.append([[name,path],value,"paragraph"])
        for features, batch in groupby(units, key=lambda p:p[0]):
            values = [s for _,s in batch]
            if not features:
                name = f"anchors/{values[0]}.txt"
                entries.append((name, "\n\n".join(values).encode(), ZIP_STORED))
                facts.extend([[[name], v, "paragraph"] for v in values])
                continue
            for value in values:
                if group == 0:
                    record("west/report.txt", "West " + value)
                    record("east/report.txt", "East " + value)
                elif group == 1:
                    record("stored.txt", "Stored " + value)
                    record("deflated.txt", "Deflated " + value, compression=ZIP_DEFLATED)
                elif group == 2:
                    entries.append(("checksum.txt", CORRUPT, ZIP_STORED))
                    warning = "checksum.txt"
                    record("tail.txt", "After checksum " + value)
                elif group == 3:
                    record("stream.txt", "Descriptor record " + value)
                elif group == 4:
                    entries.append(("files/", b"", ZIP_STORED))
                    record("files/entry.txt", value)
                elif group == 5:
                    record("copy.txt", "First " + value)
                    record("copy.txt", "Second " + value)
                elif group == 6:
                    record("report.txt", "Outer " + value)
                    nested("inner.zip", "report.txt", "Inner " + value)
                elif group in (7, 12):
                    record(("மதுரை/" if group == 7 else "identity/Ω-") + value + ".txt", value)
                elif group == 8:
                    record("visible.txt", value)
                elif group == 9:
                    record("public.txt", value)
                    warning = "Encrypted ZIP entry: locked.txt"
                elif group == 10:
                    record("west.txt", value + " West")
                    record("east.txt", value + " East")
                elif group == 11:
                    record("north.txt", "Before " + value)
                    entries.append(("empty-child.txt", b"", ZIP_STORED))
                    warning = "empty-child.txt (empty)"
                    record("south.txt", "After " + value)
                elif group == 13:
                    record("long-line.txt", "a" * 8192 + value)
                elif group == 14:
                    out = BytesIO()
                    labelled_image(value).save(out, format="PNG")
                    record("scan.png", value, raw=out.getvalue())
                elif group == 15:
                    record("first.txt", "Plain " + value)
                    record("next.html", "Heading " + value, "heading", raw=f"<h1>Heading {value}</h1>".encode())
                elif group == 16:
                    name = "report.md"
                    entries.append((name, f"# Section\n\nFirst {value}\n\n# Section\n\nSecond {value}".encode(), ZIP_STORED))
                    facts.extend([[[name],t, role] for t,role in [
                        ("Section","heading"),("First "+value,"paragraph"),("Section","heading"),("Second "+value,"paragraph")]])
                elif group == 17:
                    record("account.txt", "Account 0000" + value[-2:])
                elif group == 18:
                    entries.append(("bad.xml", b"<ledger><unclosed>", ZIP_STORED))
                    warning = "bad.xml (damaged)"
                    record("survivor.txt", value)
                else:
                    record("large.txt", "data " * 20000 + value)
                    record("small.txt", "End " + value)
        out = Stream() if group == 3 else BytesIO(LOCKED if group == 9 else b"")
        cls = pyzipper.ZipFile if alternate else ZipFile
        info_class = cls.zipinfo_cls if alternate else ZipInfo
        with warnings.catch_warnings(), cls(out, "a" if group == 9 else "w") as z:
            warnings.filterwarnings("ignore", message="Duplicate name:")
            if group == 8:
                z.comment = b"DECOY archive comment"
            for name, data, compression in entries:
                info = info_class(name, (2020,1,1,0,0,0))
                if alternate:
                    info.comment = b"Independent ZIP producer"
                z.writestr(info, data, compress_type=compression)
        data = out.getvalue().replace(CORRUPT, b"X" + CORRUPT[1:]) if group == 2 else out.getvalue()
        return Case(key, data, "zip-members", facts, "partial" if warning else "complete", warning)
    if n <= 160:
        return build(key, writer)
    if n == 178:
        data = archive([("bad.txt",CORRUPT,0),("docs.zip",archive([("inner.txt",b"North",0)]),0)])
        return Case(key, data.replace(CORRUPT, b"X"+CORRUPT[1:]), "zip-members",
                    [[["docs.zip","inner.txt"],"North","paragraph"]],"partial","bad.txt")
    if n in (179,183):
        path = ["Level 1.zip","Level 2.zip","Level 3.zip","last.txt"] if n == 179 else ["north #%.zip","file %23 #.txt"]
        data = b"Tail"
        for name in reversed(path):
            data = archive([(name,data,0)])
        return Case(key,data,"zip-members",[[path,"Tail","paragraph"]])
    if n in (180,181):
        name = "opaque.bin" if n == 180 else "large.txt"
        payload = b"MZ\0\0benign" if n == 180 else b" "*((20<<20)+1)
        data = archive([(name,payload,ZIP_DEFLATED),("end.txt",b"Tail",0)])
        return Case(key,data,"zip-members",[[["end.txt"],"Tail","paragraph"]],"partial",name)
    if n == 182:
        return Case(key, archive([(f"d{i}/",b"",0) for i in range(3001)]),"error",[422,"limit"],"failed")
    if n == 184:
        rows = [(f"record-{i:02}.txt", f"Record {i:02}") for i in range(1,32)]
        return Case(key,archive([(name,v.encode(),0) for name,v in rows]),"zip-members",[[[name],v,"paragraph"] for name,v in rows])
    raise ValueError(key)


def check(case, elements):
    return {"ordered member paths, text and roles": [[e.get("source_path"),e["text"],e["type"]] for e in elements] == case.gold}
