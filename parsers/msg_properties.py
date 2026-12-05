"""Read authoritative Outlook property streams while preserving Tika's fallback for RTF-only bodies."""

import codecs
import io
import re
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import olefile

from .textual import html_elements


def outlook(data, child, report):
    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        paths=ole.listdir(streams=True,storages=False)
        pathset={tuple(p) for p in paths}
        def prop(folder,tag):
            path=tuple(folder)+(f"__substg1.0_{tag:08X}",)
            return ole.openstream(list(path)).read() if path in pathset else None
        root=ole.openstream("__properties_version1.0").read()
        ints={tag: val for tag,_,val,_ in struct.iter_unpack("<IIII",root[32:32+((len(root)-32)//16)*16]) if tag&0xffff==3}
        cpid=ints.get(0x3FFD0003,ints.get(0x3FDE0003,1252))
        encoding="utf-8" if cpid==65001 else "cp"+str(cpid)
        try: codecs.lookup(encoding)
        except LookupError: encoding="cp1252"
        def string(folder,id):
            raw=prop(folder,(id<<16)|0x1f)
            if raw is not None:return raw.decode("utf-16-le","replace").rstrip("\0")
            raw=prop(folder,(id<<16)|0x1e)
            return raw.decode(encoding,"replace").rstrip("\0") if raw is not None else None
        subject=string([],0x37)
        if subject:
            yield {"type":"heading","level":1,"text":subject,"part":"body","headers":{"Subject":subject}}
        sender=string([],0x0c1a)
        if sender:yield {"type":"field","label":"From","text":"From: "+sender,"part":"body"}
        recipients=[]
        for folder in sorted({p[0] for p in paths if len(p)>1 and p[0].startswith("__recip_version1.0_#")}):
            name=string([folder],0x3001)
            address=string([folder],0x39fe) or string([folder],0x3003)
            if address:recipients.append(f"{name} <{address}>" if name and name!=address else address)
        display_to=string([],0x0e04)
        if recipients or display_to:
            value="; ".join(recipients) or display_to
            yield {"type":"field","label":"Recipients","text":"Recipients: "+value,"part":"body","headers":{"To":value}}
            if display_to and display_to not in value:
                yield {"type":"field","label":"To","text":"To: "+display_to,"part":"body"}
        raw_html=prop([],0x10130102)
        html=raw_html.decode(encoding,"replace").rstrip("\0") if raw_html else string([],0x1013)
        plain=string([],0x1000)
        if html:
            for e in html_elements(html):yield dict(e,part="body")
        elif plain:
            for block in re.split(r"\n(?:[ \t]*\n)+",plain.replace("\r\n","\n").replace("\r","\n")):
                if block.strip():
                    yield {"type":"quoted_reply" if block.lstrip().startswith(">") else "paragraph",
                           "text":block.strip("\n"),"part":"body"}
        elif prop([],0x10090102):
            # Tika's RTF decompression and rendered text remain authoritative in this mode.
            yield None
        for folder in sorted({p[0] for p in paths if len(p)>1 and p[0].startswith("__attach_version1.0_#")}):
            name=string([folder],0x3707) or string([folder],0x3704) or string([folder],0x3001) or folder
            blob=prop([folder],0x37010102)
            embedded = [folder, "__substg1.0_3701000D"]
            if blob is None and ole.exists(embedded + ["__properties_version1.0"]):
                from setup_tika import JAR
                helper = Path(__file__).with_name("EmbeddedMessage.java")
                try:
                    with TemporaryDirectory() as tmp:
                        source = Path(tmp) / "message.msg"
                        source.write_bytes(data)
                        process = subprocess.run(["java", "-Xmx192m", "--class-path", str(JAR), str(helper),
                                                  str(source), folder], capture_output=True, check=True, timeout=45)
                    blob = process.stdout
                except (OSError, subprocess.SubprocessError):
                    report.skip(f"Unable to open embedded Outlook message {name}.")
                    continue
            if blob is None:
                properties_path = [folder, "__properties_version1.0"]
                if ole.exists(properties_path):
                    properties = ole.openstream(properties_path).read()
                    entries = properties[8:8 + ((len(properties) - 8) // 16) * 16]
                    if any(tag == 0x37050003 and value == 5 for tag, _, value, _ in struct.iter_unpack("<IIII", entries)):
                        report.skip(f"Missing embedded Outlook message {name}.")
                        continue
                # Embedded MAPI objects remain available in Tika's recursive result.
                yield {"tika_attachment":name}
                continue
            for e in child(name,blob):
                yield dict(e,part="/"+name)
