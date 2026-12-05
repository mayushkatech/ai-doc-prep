"""Raw MIME fixtures with source-labelled headers, bodies and attachment identities."""

import base64
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
from io import BytesIO
from urllib.parse import quote
from itertools import groupby

from api_cases import labelled_image, labelled_pdf
from fixtures import Case
from interactions import build


def entity(headers, data):
    return ("\r\n".join(headers)+"\r\n\r\n").encode("ascii") + data


def multipart(kind, boundary, parts, pre=b"", post=b""):
    mark = b"--"+boundary.encode()
    body = pre+b"\r\n" if pre else b""
    body += b"".join(mark+b"\r\n"+part+b"\r\n" for part in parts)
    return entity([f'Content-Type: multipart/{kind}; boundary="{boundary}"'],body+mark+b"--\r\n"+post)


def textpart(value, kind="plain"):
    return entity([f"Content-Type: text/{kind}; charset=utf-8","Content-Transfer-Encoding: 8bit"],value.encode())


def filepart(name, data, mime="text/plain", inline=False, segmented=False, irregular=False):
    param = ('filename*0*=utf-8\'\''+quote(name[:3])+';\r\n filename*1*='+quote(name[3:])) if segmented else (
        "filename*=utf-8''"+quote(name))
    headers = ["Content-Type: "+mime, "Content-Disposition: "+("inline" if inline else "attachment")+"; "+param,
               "Content-Transfer-Encoding: base64"]
    if inline:
        headers.append("Content-ID: <panel>")
    encoded = base64.b64encode(data)
    if irregular and len(encoded)>12:
        encoded = encoded[:4]+b"\r\n"+encoded[4:12]+b"\r\n"+encoded[12:]
    else:
        encoded = b"\r\n".join(encoded[i:i+76] for i in range(0,len(encoded),76))
    return entity(headers,encoded)


def mail_case(n):
    g, key = (n-1)//8, f"EML-{n:03}"
    def writer(units, alternate=False):
        parts, facts, warning = [], [], ""
        targets = [v for t,v in units if t]
        subject = ("Re: Re: Ledger" if n==177 else "Ledger") + " " + " ".join(targets)
        recipients = ["dean1@example.org","dean2@example.org"] if g==11 else ["desk@example.org"]
        def fact(txt, path="", **kw):
            facts.append({"text":txt, "path":path, **kw})
        def body(v):
            parts.append(textpart(v))
            fact(v)
        def attachment(name,v,**kwargs):
            parts.append(filepart(name,v.encode(),**kwargs))
            fact(v,name)
        for is_target,batch in groupby(units, key=lambda x:x[0]):
            values = [v for _,v in batch]
            if not is_target:
                parts.append(textpart("\n\n".join(values)))
                for v in values:
                    fact(v)
                continue
            for v in values:
                marker = "Record "+v
                if n==178:
                    body("تقرير 047")
                    attachment("report.txt",v)
                elif n==179:
                    body(marker)
                    parts.append(filepart("empty.txt",b""))
                    attachment("end.txt",v)
                    warning="empty.txt (empty)"
                elif n==180 or g==12:
                    quote_text = "> Subject: old\n> From: former@example.org" if n==180 else "> Earlier "+v
                    parts.append(textpart(marker+"\n\n"+quote_text))
                    fact(marker)
                    fact(quote_text, role="quoted_reply")
                elif n==181 or g in (6,15):
                    body("Outer "+v)
                    inner = "Inner "+v
                    sub = "Forward "+v
                    name = "forwarded.eml"
                    attached = b"From: sender@example.org\r\nTo: desk@example.org\r\nSubject: "+sub.encode()+b"\r\n"+textpart(inner)
                    parts.append(entity(["Content-Type: message/rfc822",f'Content-Disposition: attachment; filename="{name}"'],attached))
                    fact(sub,name,role="subject")
                    fact(inner,name)
                elif n==182:
                    parts.append(textpart(marker+"\n\n-- \nOffice signature"))
                    fact(marker)
                    fact("-- \nOffice signature")
                elif n==183:
                    body(marker)
                    parts.append(filepart("ledger.csv",(subject+",Value\nWest,47").encode(),"text/csv"))
                    fact("", "ledger.csv", rows=[[subject,"Value"],["West","47"]])
                elif n==184:
                    disclaimer="Terms apply. "*800+"End of terms."
                    parts.append(textpart("<p>"+disclaimer+"</p><p>Concluding "+v+"</p>","html"))
                    fact(disclaimer)
                    fact("Concluding "+v)
                elif g==1:
                    parts.append(multipart("alternative",f"alt{len(parts)}",
                                           [textpart(marker),textpart("<p>"+marker+"</p>","html")]))
                    fact(marker)
                elif g==2:
                    raw = v[:3].encode()+b"=\r\n"+v[3:].encode()
                    parts.append(entity(["Content-Type: text/plain; charset=ascii","Content-Transfer-Encoding: quoted-printable"],raw))
                    fact(v)
                elif g in (3,5,13,14,19):
                    body(marker)
                    if g==3:
                        attachment("ledger.txt","Attachment payload "+v,irregular=True)
                    elif g in (5,14):
                        attachment("café-"+v+".txt","Inside "+v,segmented=g==5)
                    else:
                        attachment("West.txt","West "+v)
                        attachment("west.txt" if g==19 else "East.txt","East "+v)
                elif g in (4,17):
                    out=BytesIO()
                    labelled_image("Ledger").save(out,format="PNG")
                    parts.append(multipart("related",f"rel{len(parts)}",[textpart('<p>'+marker+'</p><img src="cid:panel">',"html"),
                                filepart("panel.png",out.getvalue(),"image/png",inline=True)]))
                    fact(marker)
                    fact("Ledger","panel.png")
                elif g==7:
                    body("--outer-boundary-similar "+v)
                    attachment("end.txt","After "+v)
                elif g==9:
                    parts.append(entity(["Content-Type: text/plain; charset=us-ascii","Content-Transfer-Encoding: 8bit"],
                                        ("Price € "+v).encode("cp1252")))
                    fact("Price € "+v)
                    warning="fallback encoding"
                elif g==16:
                    label = "Read "+v
                    parts.append(textpart(f'<ul><li>First {v}</li><li>Second {v}</li></ul><p><a href="https://example.org/docs">{label}</a></p>',"html"))
                    fact("First "+v,role="list_item")
                    fact("Second "+v,role="list_item")
                    fact(label,href="https://example.org/docs")
                elif g==18:
                    body(marker)
                    parts.append(filepart("receipt",labelled_pdf("Total "+v),"application/pdf"))
                    fact("Total "+v,"receipt")
                else:
                    body(marker)
        if g==0:
            words = subject.split(" ",1)
            subj = "\r\n ".join("=?UTF-8?B?"+base64.b64encode(w.encode()).decode()+"?=" for w in (words[0]+" ",words[1]))
        else:
            subj = subject
        to = "Dean One <dean1@example.org>, Dean Two <dean2@example.org>" if g==11 else recipients[0]
        hdr = f"From: sender@example.org\r\nTo: {to}\r\nSubject: {subj}\r\nMIME-Version: 1.0\r\n"
        raw = hdr.encode()+multipart("mixed","outer-boundary",parts,
                        pre=b"Preamble DECOY" if g==8 else b"", post=b"Epilogue DECOY" if g==8 else b"")
        if alternate:
            # Parse the custom wire representation into the independent stdlib MIME generator.
            parsed=BytesParser(policy=policy.default).parsebytes(raw)
            parsed["X-Exporter"]="Python email generator"
            raw=parsed.as_bytes(policy=policy.SMTP.clone(refold_source="none"))
        return Case(key,raw,"mime-facts",{"subject":subject,"recipients":recipients,"parts":facts},
                    "partial" if n==179 else "complete",warning)
    return build(key,writer) if n<=160 else writer([(True,"North47")])


def check(case,elements,reference):
    g=case.gold
    actual=[]
    if reference:
        roots=[e.get("metadata",{}) for e in elements if not e.get("metadata",{}).get("attached_to_filename")]
        topics={m.get("subject") for m in roots}
        recipients={addr for m in roots for _,addr in getaddresses(m.get("sent_to") or [])}
    else:
        headers=[e["headers"] for e in elements if "headers" in e and not e.get("source_path")]
        topics={h.get("Subject") for h in headers}
        recipients={addr for h in headers for _,addr in getaddresses([h.get("To","")])}
    for e in elements:
        if reference:
            m=e.get("metadata",{})
            path=m.get("filename","") if m.get("attached_to_filename") else ""
            actual.append((path,e["text"],e))
        elif "headers" not in e or e.get("source_path"):
            path=(e.get("source_path") or [""])[-1]
            actual.append((path,e.get("headers",{}).get("Subject",e["text"]),e))
    def matches(item,f):
        path,txt,e=item
        if path!=f["path"]:
            return False
        if "rows" in f:
            from run import table_rows
            return table_rows([e],reference)==[f["rows"]]
        if txt.replace("\r\n","\n")!=f["text"]:
            return False
        if "href" in f:
            links=(e.get("metadata",{}).get("link_urls") or []) if reference else [r.get("href") for r in e.get("runs",[])]
            if f["href"] not in links:
                return False
        if f.get("role")=="list_item":
            return e["type"]==("ListItem" if reference else "list_item")
        if f.get("role")=="subject":
            return e["type"]==("EmailSubject" if reference else "message_headers")
        if f.get("role")=="quoted_reply" and not reference:
            return e["type"]=="quoted_reply"
        return True
    return {"subject and recipients":topics=={g["subject"]} and recipients==set(g["recipients"]),
            "ordered body and attachment facts":len(actual)==len(g["parts"]) and all(matches(a,f) for a,f in zip(actual,g["parts"]))}
