"""Source-labelled MIME messages and ZIP archives for the next campaign."""

from base64 import b64encode
from dataclasses import replace
from email import policy
from email.parser import BytesParser
from io import BytesIO
from struct import pack, unpack_from
from urllib.parse import quote
from zipfile import ZIP_BZIP2, ZIP_DEFLATED, ZIP_LZMA, ZIP_STORED, ZipFile, ZipInfo
from zlib import crc32

from fieldwork_track import fact
from fixtures import PairedCase, archive
from mail_track_native import entity, filepart, multipart, textpart


def zip_bytes(entries, *, wide=False, reorder=False):
    stream = BytesIO()
    with ZipFile(stream, "w") as target:
        for name, data, compress, extra in entries:
            item = ZipInfo(name, date_time=(2024, 5, 3, 0, 0, 0))
            item.compress_type, item.extra = compress, extra
            with target.open(item, "w", force_zip64=wide and not item.is_dir()) as member:
                member.write(data)
    data = stream.getvalue()
    if reorder:
        end = data.rfind(b"PK\x05\x06")
        start = unpack_from("<I", data, end + 16)[0]
        records, offset = [], start
        while offset < end:
            assert data[offset:offset + 4] == b"PK\x01\x02"
            size = 46 + sum(unpack_from("<HHH", data, offset + 28))
            records.append(data[offset:offset + size])
            offset += size
        data = data[:start] + b"".join(reversed(records)) + data[end:]
    return data


def zip_case(key, group, probe, *, alternate=False, marker="Workshop A47"):
    from next_wave import specimen

    entries, facts, warnings = [], [], []

    def add(name, text, compression=ZIP_DEFLATED, *, extra=b"", owner=None):
        data = text.encode() if isinstance(text, str) else text
        if alternate and compression == ZIP_DEFLATED:
            compression = ZIP_STORED
        entries.append((name, data, compression, extra))
        if isinstance(text, str) and not name.endswith("/"):
            facts.append(fact(text, source_path=[owner or name]))

    if probe == 1:
        add("alpha/report.txt", "Workshop A41")
    elif probe == 5:
        add("archive/older.txt", "Retired revision")
    elif probe == 6:
        add("archive/preamble.txt", "A" * 4096)
    elif probe == 7:
        add("b/report.txt", "Workshop B47")

    if group == 0:
        add("workshop/report.txt", marker, ZIP_STORED if alternate else ZIP_DEFLATED)
    elif group == 1:
        name = "press-report.txt"
        selected = "press-\u00e9preuve.txt"
        body = b"\x01" + pack("<I", crc32(name.encode())) + selected.encode()
        add(name, marker, extra=pack("<HH", 0x7075, len(body)) + body, owner=selected)
    elif group == 2:
        add("card-\x7e.txt", marker)
        add("card-\u00c8.txt", "Published labels")
        facts[-2]["fields"]["source_path"] = ["card-\u00c9.txt"]
    elif group == 3:
        add("original/report.txt", "Earlier stored notes")
        add("current/report.txt", marker)
    elif group == 4:
        add("cards.txt", marker, ZIP_BZIP2)
        add("summary.txt", "Published summary")
    elif group == 5:
        add("cards.txt", marker, ZIP_LZMA)
        add("billing.txt", "Billing enclosed", ZIP_STORED)
    elif group == 6:
        add("reading.data", ('{"marker":"' + marker + '"}').encode())
        facts.append(fact(f'marker: "{marker}"', type="record", source_path=["reading.data"], source_format="json"))
        warnings.append("reading.data: Detected JSON content in a file named .data.")
        add("reading.txt", "Unstructured note")
    elif group == 7:
        inner = archive([("empty.txt", b" ", ZIP_STORED), ("report.txt", marker.encode(), ZIP_STORED)])
        add("intake.zip", inner)
        facts.append(fact(marker, source_path=["intake.zip", "report.txt"]))
        warnings.append("intake.zip: empty.txt (no_content): No readable document content.")
    elif group == 8:
        add("workshop/", b"", ZIP_STORED)
        add("workshop", marker, ZIP_STORED)
    elif group == 9:
        from docx import Document
        from pilot import stable_package

        add("pending.json", b"{")
        doc = Document()
        doc.add_paragraph(marker)
        buf = BytesIO()
        doc.save(buf)
        add("signed.docx", stable_package(buf.getvalue()))
        facts.append(fact(marker, source_path=["signed.docx"]))
        warnings.append("pending.json (damaged): Unable to read json content (JSONDecodeError).")
    elif group == 10:
        add("Caf\u00e9/report.txt", marker)
        add("Cafe\u0301/report.txt", "Second distinct report")
    else:
        add("delivery/late.txt", marker)
        add("delivery/final/", b"", ZIP_STORED)

    if probe == 2:
        add("second/report.txt", marker)
    elif probe == 4:
        add("final.txt", "Reviewed and closed")
    data = zip_bytes(entries, wide=group == 0, reorder=group == 3 and not alternate)
    if group == 2:
        # Substitute a single legal CP437 byte in a flag-clear filename. Size,
        # checksums and all member and directory offsets stay identical.
        data = data.replace(b"card-\x7e.txt", b"card-\x90.txt")
    if group == 3 and not alternate:
        facts.reverse()
    with ZipFile(BytesIO(data)) as inspected:
        assert inspected.testzip() is None
        if group == 0:
            for entry in inspected.infolist():
                header = entry.header_offset
                assert unpack_from("<II", data, header + 18) == (0xffffffff, 0xffffffff)
                extra = header + 30 + unpack_from("<H", data, header + 26)[0]
                assert unpack_from("<H", data, extra)[0] == 1
        if group == 1:
            # Python releases without Unicode Path support keep the primary
            # directory filename. Qualify the actual supported path policy.
            if selected not in inspected.namelist():
                next(label for label in facts if label["fields"]["source_path"] == [selected])["fields"]["source_path"] = [name]
    case = specimen(key, data, "ZIP checklist case group " + str(group + 1), "Python ZIP writer with verified directory",
                    facts=facts, warnings=warnings)
    return replace(case, status="partial" if group in {7, 9} else "complete")


def attachments(key, group, probe, *, alternate=False, marker="Dispatch bulletin 47"):
    from next_wave import specimen

    label = marker
    root_type = "html" if alternate else "plain"
    components, facts, absent = [], [], []
    warning = ""
    sender = "supply@example.invalid"
    recipient = "intake@example.invalid"
    subject = "Inbound shipment"

    def body(text, **attributes):
        components.append(textpart(text))
        facts.append(fact(text, **attributes))

    def attachment(name, value):
        components.append(filepart(name, value.encode()))
        facts.append(fact(value, source_path=[name]))

    if probe == 1:
        attachment("reference-41.txt", "Dispatch bulletin 41")
    elif probe == 5:
        body("Draft comments follow later.")
    elif probe == 6:
        body("Padding " + "A" * 4118)
    elif probe == 7:
        attachment("similar-report.txt", "Report from a different intake")

    if group == 0:
        alternate_body = entity(["Content-Type: text/plain; charset=utf-8", "Content-ID: <side@example.invalid>"],
                                b"Archived body without instructions")
        shown_body = "<p>" + label + "</p>" if alternate else label
        root = entity([f"Content-Type: text/{root_type}; charset=utf-8",
                       "Content-ID: <current@example.invalid>"], shown_body.encode())
        related = multipart("related", "supply-related", [alternate_body, root])
        related = related.replace(b'boundary="supply-related"',
                                  b'boundary="supply-related"; start="<current@example.invalid>"', 1)
        inspection = BytesParser(policy=policy.default).parsebytes(related)
        assert inspection.get_body(preferencelist=("plain", "html")).get_content().strip() == shown_body
        components.append(related)
        facts.append(fact(label))
        absent.append("Archived body without instructions")
    elif group == 1:
        attachment("before.txt", "Incoming siding")
        components.append(entity(["Content-Type: message/delivery-status"],
                                 b"Reporting-MTA: dns; mail.example.invalid\r\n\r\nFinal-Recipient: rfc822; intake@example.invalid\r\nAction: failed"))
        facts.append(fact("Action: failed", contains=True, report_block=2))
        attachment("after.txt", "Freight desk telephone")
    elif group == 2:
        chosen = "march-\u00e9tat.txt"
        components.append(entity(["Content-Type: text/plain; charset=utf-8",
                                  "Content-Disposition: attachment; filename*0*=utf-8''" +
                                  quote("march-\u00e9") + "; filename*1=tat.txt; filename=fallback.txt"],
                                 label.encode()))
        facts.append(fact(label, source_path=[chosen]))
    elif group == 3:
        attachment("ahead.txt", "Beginning of packet")
        hidden = "Unchecked legacy payload: " + label
        components.append(entity(["Content-Type: text/plain", 'Content-Disposition: attachment; filename="transfer.txt"',
                                  "Content-Transfer-Encoding: x-old-gateway"], hidden.encode()))
        attachment("tail.txt", "End of packet")
        warning = "transfer.txt"
        absent.append(hidden)
    elif group == 4:
        child = (b"From: replies@example.invalid\r\nSubject: Local report\r\n" +
                 entity(["Content-Type: text/plain; charset=windows-1252"], "D\u00e9p\u00f4t nord".encode("cp1252")))
        components.append(entity(["Content-Type: message/rfc822", 'Content-Disposition: attachment; filename="forward.eml"'], child))
        facts.append(fact("D\u00e9p\u00f4t nord", source_path=["forward.eml"]))
        body("Pi\u00e8ce au quai.")
    elif group == 5:
        for index, value in enumerate([label, "Dispatch bulletin companion"], 1):
            related = multipart("related", f"branch-{index}", [
                entity(["Content-Type: text/plain", "Content-ID: <current@example.invalid>"], value.encode())])
            components.append(related)
            facts.append(fact(value))
    elif group == 6:
        recipient = '"Desk, East" <intake@example.invalid>, Sally <sally@example.invalid>'
        facts.insert(0, fact('To: "Desk, East" <intake@example.invalid>, Sally <sally@example.invalid>',
                             contains=True, type="message_headers"))
        body(label)
    elif group == 7:
        alternate_part = multipart("alternative", "nested-choice", [textpart(label), textpart("<p> </p>", "html")])
        child = b"From: replies@example.invalid\r\nSubject: Local report\r\n" + alternate_part
        components.append(filepart("forward.eml", child, mime="message/rfc822"))
        facts.append(fact(label, source_path=["forward.eml"]))
        body("Signed by desk.")
    elif group == 8:
        body("Dispatch follows.\nFrom former@site Sat Jan 1 00:00:00 2024\n" + label)
    elif group == 9:
        components.append(entity(['Content-Type: text/plain; name="named.txt"', "Content-Disposition: attachment"], label.encode()))
        facts.append(fact(label, source_path=["named.txt"]))
    elif group == 10:
        attachment("handoff.txt", label)
        child = b"From: replies@example.invalid\r\nSubject: Local report\r\n" + multipart(
            "mixed", "nested-files", [filepart("handoff.txt", b"Inner signed copy")])
        components.append(filepart("forward.eml", child, mime="message/rfc822"))
        facts.append(fact("Inner signed copy", source_path=["forward.eml", "handoff.txt"]))
    else:
        subject = "Signed =?utf-8?Q?F=C3=A9vrier?= =?utf-8?Q?47?="
        facts.insert(0, fact("Subject: Signed F\u00e9vrier47", contains=True, type="message_headers"))
        body(label)
    if marker != "Dispatch bulletin 47":
        body("Independently filed: " + marker)
    if probe == 2:
        body("Review copy ends here.")
    elif probe == 3:
        sentinel = "Independent \u00e9dition"
        if alternate:
            components.append(entity(["Content-Type: text/plain; charset=utf-8",
                                      "Content-Transfer-Encoding: base64"], b64encode(sentinel.encode())))
            facts.append(fact(sentinel))
        else:
            body(sentinel)
    elif probe == 4:
        attachment("final.txt", "Final attachment remains readable")
    headers = f"From: {sender}\r\nTo: {recipient}\r\nSubject: {subject}\r\nMIME-Version: 1.0\r\n".encode()
    data = headers + multipart("mixed", "supply-main-alternate" if alternate else "supply-main", components)
    terms = {0: [label], 1: ["Freight desk telephone"], 2: [label], 4: ["Pi\u00e8ce au quai."],
             5: [label, "Dispatch bulletin companion"], 6: [label], 7: ["Signed by desk."],
             8: [label], 9: [label], 10: [label], 11: [label]}
    case = specimen(key, data, "EML checklist case group " + str(group + 1), "Hand-authored MIME with verified headers",
                    facts=facts, absent=absent, shared=terms.get(group, []))
    return replace(case, status="partial", warning=warning) if warning else case


def build(key):
    fmt, number = key.split("-")
    group, probe = divmod(int(number) - 205, 8)
    make = zip_case if fmt == "ZIP" else attachments
    if group >= 12:
        from next_wave_workflows import execute

        markers = ("Workshop A47", "Workshop A48") if fmt == "ZIP" else ("Dispatch bulletin 47", "Dispatch bulletin 48")
        return execute(key, probe, lambda marker: make(key, group - 12, 0, marker=marker), *markers)
    source = make(key, group, probe)
    if probe == 3:
        return PairedCase(key, {"original": source, "alternate": make(key, group, probe, alternate=True)})
    return source


RECIPES = {f"{fmt}-{number}": build for fmt in ("ZIP", "EML") for number in range(205, 397)}
