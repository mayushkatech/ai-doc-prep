"""Outlook compound documents built from MAPI properties and attachment storages."""

import json
import struct
import subprocess
from dataclasses import replace
from html import escape
from io import BytesIO
from pathlib import Path

import olefile
import pythoncom
from fixtures import Case, PairedCase
from interactions import build as interact
from literals import FIELDS
from win32com.storagecon import STGM_CREATE, STGM_READWRITE, STGM_SHARE_EXCLUSIVE

MODE=STGM_CREATE|STGM_READWRITE|STGM_SHARE_EXCLUSIVE


def write_properties(storage, props, head):
    rows=[]
    for tag,value in props.items():
        typ=tag&0xffff
        if typ in (0x1f,0x1e,0x102):
            data = value.encode("utf-16-le" if typ==0x1f else "cp1252") if typ!=0x102 else value
            stream=storage.CreateStream(f"__substg1.0_{tag:08X}",MODE,0,0)
            stream.Write(data);stream.Commit(0);del stream
            length=len(data)+({0x1f:2,0x1e:1}.get(typ,0))
            raw=struct.pack("<II",length,0)
        else:
            raw=struct.pack("<II",value,0)
        rows.append(struct.pack("<II",tag,6)+raw)
    stream=storage.CreateStream("__properties_version1.0",MODE,0,0)
    stream.Write(head+b"".join(rows));stream.Commit(0)


def compound_message(storages):
    memory=pythoncom.CreateILockBytesOnHGlobal()
    root=pythoncom.StgCreateDocfileOnILockBytes(memory,MODE,0)
    root.SetClass(pythoncom.MakeIID("{00020D0B-0000-0000-C000-000000000046}"))
    directories = {"": root}
    for path, header, props in storages:
        if path:
            parent, _, leaf = path.rpartition("/")
            directories[path] = directories[parent].CreateStorage(leaf, MODE, 0, 0)
        write_properties(directories[path], props, header)
    for path in reversed(directories):
        directories[path].Commit(0)
    directories.clear()
    del root
    return memory.ReadAt(0,memory.Stat(1)[2])


def poi_message(storages, encoding):
    from setup_tika import JAR
    spec = [{"path": path, "header": header.hex(), "encoding": encoding,
             "properties": [[tag, val.hex() if isinstance(val, bytes) else val]
                            for tag, val in sorted(props.items())]}
            for path, header, props in storages]
    process = subprocess.run(
        ["java", "--class-path", str(JAR), str(Path(__file__).with_name("MapiWriter.java"))],
        check=False, input=json.dumps(spec).encode(), capture_output=True, timeout=45,
    )
    if process.returncode:
        raise RuntimeError(process.stderr.decode(errors="replace"))
    return process.stdout


def verify_storage(data, storages, encoding):
    with olefile.OleFileIO(BytesIO(data)) as ole:
        for path, header, props in storages:
            folder = path.split("/") if path else []
            table = ole.openstream(folder + ["__properties_version1.0"]).read()
            if table[:len(header)] != header:
                raise ValueError(f"Incorrect MSG property header in {path}")
            rows = {tag: value for tag, _, value, _ in struct.iter_unpack("<IIII", table[len(header):])}
            if rows.keys() != props.keys():
                raise ValueError(f"Incorrect MSG property tags in {path}")
            for tag, value in props.items():
                typ = tag & 0xffff
                if typ in (0x1f, 0x1e, 0x102):
                    raw = ole.openstream(folder + [f"__substg1.0_{tag:08X}"]).read()
                    actual = raw if typ == 0x102 else raw.decode("utf-16-le" if typ == 0x1f else encoding)
                    if rows[tag] != len(raw) + {0x1f: 2, 0x1e: 1}.get(typ, 0):
                        raise ValueError(f"Incorrect MSG property size for {path}/{tag:08X}")
                else:
                    actual = rows[tag]
                if actual != value:
                    raise ValueError(f"Incorrect MSG property value for {path}/{tag:08X}")


def message(subject,body,*,ansi=False,headers=None,html=None,attachments=(),recipients=(),extra=None,
            reverse_storage=False, embedded=(), alternate=False, verify=False, recipient_positions=None):
    t=0x1e if ansi else 0x1f
    cpid = 65001 if alternate else 1252
    encoding = "utf-8" if alternate else "cp1252"
    props={0x001A0000|t:"IPM.Note",0x00370000|t:subject,0x10000000|t:body,
           0x0C1A0000|t:"Ledger sender",0x0C1F0000|t:"ledger@example.org",0x3FDE0003:cpid,0x3FFD0003:cpid}
    if headers:props[0x007D0000|t]=headers
    if html is not None:props[0x10130102]=html.encode(encoding)
    if extra:props.update(extra)
    recips=list(recipients)
    count = len(attachments) + len(embedded)
    head = struct.pack("<QIIIIQ",0,len(recips),count,len(recips),count,0)
    storages = [("", head, props)]
    for i,(name,email) in enumerate(recips):
        pos = i if recipient_positions is None else recipient_positions[i]
        storages.append((f"__recip_version1.0_#{pos:08X}", b"\0"*8,
                         {0x3001001f:name,0x3002001f:"SMTP",0x3003001f:email,0x39fe001f:email,0x0c150003:1,0x30000003:pos}))
    order = list(enumerate(attachments))
    for i,att in (reversed(order) if reverse_storage else order):
        name,content,*extra_props=att
        ap={0x37050003:1,0x0e210003:i,0x3707001f:name,0x3704001f:name[:8],0x37010102:content,0x370e001f:"application/octet-stream"}
        if extra_props:
            for tag, value in extra_props[0].items():
                if value is None:
                    ap.pop(tag,None)
                else:
                    ap[tag] = value
        storages.append((f"__attach_version1.0_#{i:08X}", b"\0"*8, ap))
    for i,(name, child_subject, child_body, *details) in enumerate(embedded, len(attachments)):
        folder = f"__attach_version1.0_#{i:08X}"
        storages.append((folder, b"\0"*8, {0x37050003:5,0x0e210003:i,0x3707001f:name,
                                           0x3704001f:name,0x3701000d:0}))
        storages.append((folder+"/__substg1.0_3701000D", b"\0"*24,
                         {0x001a001f:"IPM.Note",0x0037001f:child_subject,0x1000001f:child_body,
                          0x0c1a001f:details[0] if details else "Ledger sender",0x0c1f001f:"ledger@example.org"}))
    data = poi_message(storages, encoding) if alternate else compound_message(storages)
    if verify:
        verify_storage(data, storages, encoding)
    return data


GROUPS=set(range(20))


def ids():
    return {f"MSG-{n:03}" for n in range(1,161) if (n-1)//8 in GROUPS} | {
        f"MSG-{n}" for n in (*range(161,177),178,179,180,181,182,183,184,191,192)}


def make(key,subject,lines,atts=(),recips=(),**kwargs):
    gold={"subject":subject,"body":lines,"attachments":[[name,blob.decode()] for name,blob,*_ in atts],"recipients":[list(r) for r in recips]}
    return Case(key,message(subject,"\r\n\r\n".join(lines),attachments=atts,recipients=recips,**kwargs),"office-msg",gold)


def build(key):
    n=int(key[-3:])
    if n in FIELDS:return make(key,"Ledger report",[f"{k}: {v}" for k,v in FIELDS[n]])
    if n in {191,192}:
        if n==191:return PairedCase(key,{s:replace(make(key,"Report "+v,["Body "+v]),filename="ledger.msg") for s,v in [("first","North"),("second","South")]})
        doc=make(key,"Full export",[f"Entry {i:03}" for i in range(1,126)])
        return PairedCase(key,{"canonical":doc,"preview":replace(doc,endpoint="convert")})
    if n==178:return make(key,"Subject alone",[],[("included.txt",b"Attachment text")])
    if n==179:
        result=make(key,"Two attachments",["Body"],[("empty.txt",b""),("good.txt",b"Good payload")])
        result.gold["attachments"]=[["good.txt","Good payload"]];result.status="partial";result.warning="empty.txt"
        return result
    if n==180:return make(key,"Original subject",["New text","> From: decoy"," > Subject: old thread"])
    if n==181:
        case=make(key,"Outer dispatch",["Outer body"],embedded=[("forward.msg","Inner dispatch","Forwarded body")])
        case.gold["embedded"]=[["forward.msg","Inner dispatch","Forwarded body"]]
        return case
    if n==182:return make(key,"Signed message",["First paragraph","Second paragraph","-- ","Ledger editor"])
    if n==183:
        case=make(key,"Amount",["Mail body"],[("grid.csv",b"Amount,Unit\n47,USD")])
        case.gold["attachment_rows"]=[["Amount","Unit"],["47","USD"]]
        return case
    if n==184:return make(key,"Final word",["Terms and conditions. "*300+"Terminus47"])
    g=(n-1)//8
    def writer(units,alternate=False):
        lines=[];subjects=[];atts=[];rc=[];extra={};embedded=[];pictures=[]
        for i,(target,s) in enumerate(units,1):
            if not target:lines.append(s);continue
            if g==0:subjects.append("Résumé "+s);lines.append("Message "+s)
            elif g==1:lines.append("Résumé à €47 "+s)
            elif g==2:lines.append("Dispatch "+s)
            elif g==4:
                lines.append("Two records "+s)
                atts.extend([(f"z{i}.txt",("West "+s).encode()),(f"a{i}.txt",("East "+s).encode())])
            elif g in (6,15):
                lines.append("Cover "+s)
                embedded.append((f"forward{i}.msg","Forwarded "+s,"Inner body "+s))
            elif g in (8,17):
                lines.append("Illustration "+s)
                pictures.append((i,s))
            elif g==3:lines.append("Ledger link "+s)
            elif g in (5,13,14,19):
                lines.append("Attachment list "+s)
                names={5:["long label "+s+".txt"],13:["west.txt","east.txt"],14:["மதுரை "+s+".txt"],19:["Report.txt","report.txt"]}[g]
                for j,name in enumerate(names):
                    atts.append((name,("Payload "+s+" "+str(j)).encode()))
            elif g in (7,11):
                lines.append("Recipient list "+s)
                rc.append(("Ledger "+s,"ledger"+str(i)+"@example.org"))
                if g==11:rc.append(("Ledger "+s+"a","ledger"+str(i)+"a@example.org"))
            elif g==9:subjects.append("Re: "+s);extra[0x003d001f]="Re: ";lines.append("Reply "+s)
            elif g==10:subjects.append("Topic "+s);lines.append("Body "+s)
            elif g==12:lines.extend(["New "+s,"> Earlier "+s])
            elif g==16:lines.extend(["First "+s,"Second "+s,"Open "+s])
            elif g==18:lines.append("Attachment "+s);atts.append(("source"+str(i),("placeholder "+s).encode()))
        options = {"alternate": alternate, "verify": n % 8 == 0}
        kw={"ansi":g==1,"extra":extra,"reverse_storage":g==4,"embedded":embedded, **options}
        if g==2:
            from compressed_rtf import compress
            extra[0x10090102]=compress(("{\\rtf1\\ansi "+"\\par ".join(lines)+"}").encode("ascii"))
        if g==0:kw["headers"]="Subject: Decoy subject\r\nFrom: ledger@example.org\r\n"
        if g in (3,16):
            if g == 16:
                items = ["<a href='https://example.org'>"+escape(line)+"</a>" if line.startswith("Open ") else escape(line) for line in lines]
                kw["html"] = "<ul>" + "".join("<li>"+item+"</li>" for item in items) + "</ul>"
            else:
                kw["html"] = "".join("<p><a href='https://example.org'>"+escape(line)+"</a></p>" for line in lines)
        case=make(key," / ".join(subjects) if subjects else "Ledger",lines,atts,rc,**kw)
        if embedded:
            case.gold["embedded"]=[list(a) for a in embedded]
        if pictures:
            from office_track_slides import bitmap
            paths = [(f"figure{i}.png", bitmap(s), {0x3712001f:f"fig{i}",0x370e001f:"image/png",0x37140003:4}) for i,s in pictures]
            html = "".join("<p>"+escape(line)+"</p>" for line in lines)
            html += "".join(f'<img src="cid:fig{i}"/>' for i,s in pictures)
            case.data = message("Ledger","\r\n\r\n".join(lines),html=html,attachments=paths, **options)
            case.gold["attachments"]=[[f"figure{i}.png",s] for i,s in pictures]
        if g==18:
            from api_cases import labelled_pdf
            attachments=[(name,labelled_pdf(blob.decode().replace("placeholder","PDF"))) for name,blob in atts]
            case.data=message("Ledger","\r\n\r\n".join(lines),attachments=attachments, **options)
            case.gold["attachments"]=[[name,blob.decode().replace("placeholder","PDF")] for name,blob in atts]
        if options["verify"]:
            case.gold["producer"] = "Apache POI POIFS" if alternate else "Windows COM IStorage"
        return case
    return interact(key,writer)


def check(case,elements,reference):
    g=case.gold
    if reference:
        meta=[e.get("metadata",{}) for e in elements]
        subjects={m.get("subject") for m in meta if m.get("subject") and not m.get("attached_to_filename")}
        body=[e["text"] for e in elements if not e.get("metadata",{}).get("attached_to_filename")]
        atts=[[e["metadata"].get("filename"),e["text"]] for e in elements if e.get("metadata",{}).get("attached_to_filename")]
        rec={s for m in meta for s in (m.get("sent_to") or [])}
    else:
        subjects={e["headers"]["Subject"] for e in elements if e.get("headers",{}).get("Subject") and not e.get("source_path")}
        body=[e["text"] for e in elements if e.get("part","body")=="body" and not e.get("headers") and e["type"] not in {"message_headers","field"} and not e.get("source_path")]
        atts=[[e["source_path"][-1],e["text"]] for e in elements if e.get("source_path")]
        rec={e["headers"].get("To","") for e in elements if "headers" in e}
    match=lambda lines:"\n".join(lines).replace("\r","").replace("\n\n","\n").strip()
    out={"MAPI subject":subjects=={g["subject"]},"ordered message body":match(body)==match(g["body"])}
    if g["attachments"]:
        if "attachment_rows" in g:
            out["attachment matrix"]=any(e.get("rows")==g["attachment_rows"] and e.get("source_path",[])==["grid.csv"] for e in elements)
        else:out["attachment names and contents"]=atts==g["attachments"]
    if g["recipients"]:
        out["decoded recipient identities"]=all(any(address in line and (reference or name in line) for line in rec) for name,address in g["recipients"])
    for name,subject,body_text in g.get("embedded", []):
        if reference:
            matches = [e for e in elements if e.get("metadata",{}).get("attached_to_filename") and
                       e.get("metadata",{}).get("subject")==subject]
            out["embedded body and subject "+name] = [e["text"] for e in matches].count(body_text)==1
        else:
            nested = [e for e in elements if e.get("source_path")==[name]]
            out["embedded body and subject "+name] = ([e.get("headers",{}).get("Subject") for e in nested].count(subject)==1
                                                       and [e["text"] for e in nested].count(body_text)==1)
    return out
