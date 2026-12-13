"""Source-labelled workflow recipes for literals, structures and bounded recovery."""

from dataclasses import replace
from html import escape

from campaign_intake import development
from campaign_reserved import native as reserved
from campaign_wave import AFTER, BEFORE, base64_forward, duplicate_mail, make, source
from fieldwork_track import fact
from fixtures import PairedCase
from wave_405 import email_bytes, zip_bytes


def note(text, codec="utf-8"):
    return text.encode(codec), f"{codec} register note", f"Authored {codec} source", {"facts": [fact(text)]}


def literal_sources():
    signed = "Code −0007 and -0007 remain distinct."
    rtl = "رقم الدفعة A-0007 — رقم الإيصال ۰۰۹"
    multilingual = "குறிப்பு 0007 – Café et cafe\u0301"
    payload = '{"posted":-0.0100e+004,"original":"+0007"}\n{}'
    table = [["Receipt", "Equivalent display"], ["+0007", "−0007"], ["0007", "7.000"]]
    return (
        ("register.txt", note("Révision à l’arrivée — €7,00", "cp1252")),
        ("label.txt", note(rtl, "utf-16")),
        ("review.txt", note(multilingual, "utf-32")),
        ("notice.txt", note(signed, "utf-8-sig")),
        ("values.jsonl", (payload.encode(), "Raw numeric JSON Lines tokens", "Hand-authored JSON Lines", {
            "projection": [{"text": text, "line": line, "type": "record"}
                           for line, text in enumerate(payload.splitlines(), 1)]})),
        ("comparison.tsv", ("\r\n".join("\t".join(row) for row in table).encode(), "Four numeric spellings",
                            "Hand-authored TSV", {"matrices": [table]})),
        ("preserved.xml", (b'<r><entry xml:space="preserve">  A  </entry><entry>A</entry></r>',
                           "Significant spaces in two XML siblings", "Hand-authored XML", {
                               "facts": [fact("  A  ", xml_path="/r[1]/entry[1]"), fact("A", xml_path="/r[1]/entry[2]")]})),
        ("print.html", (f'<p><strong>{escape(rtl)}</strong></p><p>{escape(signed)}</p>'.encode(),
                        "Visual direction and sign in styled text", "Hand-authored HTML", {
                            "facts": [fact(rtl), fact(signed)], "marked_runs": [{"text": rtl, "marks": ["bold"]}]})),
    )


def literal(key, native, leaf, operation, holdout):
    values = literal_sources()
    name, companion = values[(operation + 3) % len(values) if holdout else operation]
    content = (name, companion[0])
    if operation % 2:
        container = "retained.eml"
        raw = zip_bytes((container, duplicate_mail([content, (leaf, native[0])])), ("end.txt", AFTER.encode()))
        return make(key, raw, "ZIP", [source(companion, [container, name]), source(native, [container, leaf])],
                    f"{companion[1]} in MIME before the native record", endpoint="workspace", preview_count="bounded",
                    markers=[(["end.txt"], AFTER, "after")])
    raw = zip_bytes((leaf, native[0]), ("copy.txt", AFTER.encode()), content)
    return make(key, raw, "ZIP", [source(native, [leaf]), source(companion, [name])],
                f"{companion[1]} after native records in an HTML export", endpoint="convert", between=[(["copy.txt"], AFTER)])


def structure(key, native, leaf, operation):
    data = native[0]
    cover = ("cover.txt", BEFORE.encode())
    signoff = ("signoff.txt", AFTER.encode())
    if operation == 0:
        branch = "registry.eml"
        payload = zip_bytes(cover, (branch, email_bytes(leaf, data)), signoff)
        fmt, path = "ZIP", [branch, leaf]
    elif operation == 1:
        branch = "shipment.zip"
        payload = duplicate_mail([(branch, zip_bytes((leaf, data), signoff))])
        fmt, path = "EML", [branch, leaf]
    elif operation == 2:
        branch = "branch/first-copy.zip"
        payload = zip_bytes(cover, (branch, zip_bytes((leaf, data))), signoff)
        fmt, path = "ZIP", [branch, leaf]
    elif operation == 3:
        payload = base64_forward(leaf, data)
        fmt, path = "EML", ["record.eml", leaf]
    elif operation == 4:
        leaf = f"manifest.txt/{leaf}"
        payload = zip_bytes(("manifest.txt", BEFORE.encode()), (leaf, data), signoff)
        fmt, path = "ZIP", [leaf]
    elif operation == 5:
        branch = "first.edition.zip"
        payload = zip_bytes((branch, zip_bytes((leaf, data))), ("retired.eml", email_bytes("signoff.txt", AFTER.encode())))
        fmt, path = "ZIP", [branch, leaf]
    elif operation == 6:
        payload = duplicate_mail([("cover.txt", BEFORE.encode()), (leaf, data), signoff])
        fmt, path = "EML", [leaf]
    else:
        branch = "Received/Counter copy.eml"
        payload = zip_bytes(cover, (branch, duplicate_mail([signoff, (leaf, data)])))
        fmt, path = "ZIP", [branch, leaf]
    direct = make(key, data, key.split("-")[0], [source(native)], "Standalone native coordinates")
    transported = make(key, payload, fmt, [source(native, path)], "Native coordinates retain their complete source path",
                       endpoint="convert" if operation % 2 else "document")
    return PairedCase(key, {"native": direct, "transport": replace(transported, gold={**transported.gold, "compare_native": True})})


def recovery(key, native, leaf, operation):
    data = native[0]
    signoff = ("closeout.txt", AFTER.encode())
    missing = ("missing.txt", b"")
    diagnostic = "missing.txt (empty)"
    if operation < 3:
        available = (leaf, data)
        entries = ((missing, available, signoff), (available, missing, signoff), (available, signoff, missing))[operation]
        return make(key, zip_bytes(*entries), "ZIP", [source(native, [leaf])],
                    ("Missing entry before native content", "Missing entry between native content and closeout",
                     "Missing entry after a retained closeout")[operation], endpoint="workspace", warning=diagnostic,
                    markers=[(["closeout.txt"], AFTER, "after")], preview_count="bounded")
    if operation == 3:
        name = "received.zip"
        payload = zip_bytes((name, zip_bytes(missing, (leaf, data))), signoff)
        return make(key, payload, "ZIP", [source(native, [name, leaf])], "Nested ZIP warning retains its parent",
                    endpoint="convert", warning=f"{name}: {diagnostic}", markers=[(["closeout.txt"], AFTER, "after")])
    if operation == 4:
        name = "received.zip"
        payload = duplicate_mail([(name, zip_bytes(missing, (leaf, data))), signoff])
        return make(key, payload, "EML", [source(native, [name, leaf])], "An incomplete archive remains readable after MIME intake",
                    endpoint="workspace", warning=f"{name}: {diagnostic}",
                    markers=[(["closeout.txt"], AFTER, "after")], preview_count="bounded")
    lines = (118, 119, 120)[operation - 5]
    index = "\n\n".join(f"Routing decision {i:03d}" for i in range(1, lines + 1)).encode()
    items = [("routing.txt", index), ("spill.txt", ("é" * (128 * 1024)).encode()), (leaf, data), signoff]
    payload = zip_bytes(*items)
    return make(key, payload, "ZIP", [source(native, [leaf])], f"Oversized UTF-8 element after {lines} preview elements",
                endpoint="workspace", preview_count=lines, markers=[(["closeout.txt"], AFTER, "after")])


def build(key, wave_start):
    fmt, number = key.split("-")
    wave = (wave_start - 1005) // 200
    index = int(number) - wave_start
    holdout = index >= 160
    profile, operation = divmod(index - 160, 5) if holdout else divmod(index, 8)
    native = reserved(fmt, wave, profile) if holdout else development(fmt, (profile + wave * 4) % 20)
    leaf = f"intake.{fmt.lower()}"
    if wave_start == 1205:
        return literal(key, native, leaf, operation, holdout)
    if wave_start == 1405:
        return structure(key, native, leaf, operation + 2 if holdout else operation)
    return recovery(key, native, leaf, operation + 3 if holdout else operation)
