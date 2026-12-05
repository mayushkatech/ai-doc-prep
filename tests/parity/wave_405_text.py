"""Text and container fixtures with expectations authored from logical source values."""

from email import policy
from email.message import EmailMessage
from html import escape
import json
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED

from fieldwork_track import fact
from fixtures import archive
from next_wave_delimited import encode


VALUES = ("Signed release", "Dépôt régional", "東京受領", "Return & review", "Zone 00042")
CLOSING = "Closing inventory"


def projection(*items):
    return {"projection": [{"text": text, **meta} for text, meta in items]}


def item(text, **meta):
    return text, meta


def delimited(fmt, group, variant):
    sep = "\t" if fmt == "TSV" else [",", ";", "|", ",", ";"][group]
    ending = ["\r\n", "\n", "\r", "\r\n", "\n"][variant]
    encoding = ["utf-8", "utf-8-sig", "utf-16", "utf-32", "utf-8"][variant]
    rows = [["Receipt", "Owner", "Posting"], ["000042", VALUES[variant], "Filed"]]
    if group == 0:
        rows[1] = [f"{sep}0042{sep}", " \t ", ""]
    elif group == 1:
        rows[0][1] = "First\rSecond\nThird"
        rows[1][2] = f"Balance{sep} \"original\"\r\nReviewed"
    elif group == 2:
        rows.extend([[], ["", ""], ["Closing", "", "", "Last"]])
    elif group == 3:
        rows[1] = ["=1+2", "'=1+2", "+00042"]
        rows.append(["-0", "\u22120", VALUES[variant]])
    else:
        rows[1][0] = "sep=" + sep
        rows.append(["# complete", "\u00a0", " \t "])
    source = encode(rows, sep, ending, encoding, fmt == "CSV", variant != 4)
    return source, ("Quoted delimiters and trailing empties", "Multiple newline sequences in quoted fields",
                    "Physical blank and ragged records", "Formula-looking literal values",
                    "Directive-looking data and Unicode whitespace")[group], "Python csv.writer", {
        "matrices": [rows], "facts": [fact(delimiter=sep)]}


def plain(fmt, group, variant):
    value = VALUES[variant]
    newline = ["\r", "\n", "\r\n", "\r", "\n"][variant]
    codec = ["utf-8", "utf-16", "utf-8-sig", "utf-32", "utf-8"][variant]
    if group == 0:
        source, labels = newline.join([value, " " + value, "\t", CLOSING]), [
            value + newline + " " + value, CLOSING]
    elif group == 1:
        source, labels = value + "\f\f" + CLOSING, [value, CLOSING]
    elif group == 2:
        visual = "\u00a0" + value + "\u200b"
        source, labels = visual + newline + newline + CLOSING, [visual, CLOSING]
    elif group == 3:
        consecutive = [value, "north\ncentral\rsouth"]
        source, labels = consecutive[0] + "\r\n \r\n" + consecutive[1], consecutive
    else:
        special = f"<label> {value} </label> &amp;"
        source, labels = CLOSING + newline + special, [CLOSING + newline + special]
    return source.encode(codec), ("Indented consecutive source lines", "Repeated form feeds",
                                  "Nonbreaking and zero-width characters", "Mixed line endings",
                                  "Markup punctuation exported literally")[group], f"Python {codec} text", {
        **projection(*(item(p, type="paragraph") for p in labels))}


def literal_json(fmt, group, variant):
    value = VALUES[variant]
    quoted = lambda v: json.dumps(v, ensure_ascii=False)
    if fmt == "JSONL":
        by_group = [
            ['"\\u2028"', quoted(value), '"A\\u2029B"'],
            [' { "qty": -0e+12 }\t', '{"path":"posted/42"}', quoted(value)],
            ["null", '""', " 0 ", quoted(value)],
            ['{"nested":{"x":1,"x":2}}', quoted(value), '["follow", 0.00]'],
            ['{"draft":false}', "", "\t ", quoted(value), "{}"],
        ][group]
        ending = ["\n", "\r", "\r\n", "\n", "\r\n"][variant]
        payload = ending.join(by_group).encode(["utf-8", "utf-16", "utf-32", "utf-8-sig", "utf-8"][variant])
        labels = [item(line, type="record", line=i) for i, line in enumerate(by_group, 1) if line.strip()]
        return payload, ("Escaped Unicode line separators", "Literal record spaces and exponent",
                         "Scalar lines including empty string", "Nested duplicate member text",
                         "Blank lines preserve source record numbers")[group], "Authored JSON Lines", projection(*labels)
    if group == 0:
        entries = [(f"~/{variant}", quoted(value)), ("", "[]"), (f"~/{variant}", "{}")]
    elif group == 1:
        entries = [("raw", f"-0.{variant}00e-004"), ("nested", f"[{variant}, -0e+00, 1.0000]"), ("label", quoted(value))]
    elif group == 2:
        entries = [("first", f'{{"nested": false, "nested": {quoted(value)}}}'), ("nest", "[]")]
    elif group == 3:
        entries = [("olá\t\u0001", quoted(value)), ("line\r\n", quoted("\\u0001"))]
    else:
        entries = [("primary", f'[{quoted(value)}, null, {{"slot": true}}]'), ("01", "false")]
    raw = "{" + ",\n".join(quoted(key) + ":" + token for key, token in entries) + "}"
    labels = [item(f"{key}: {token}", type="record", pointer="/" + key.replace("~", "~0").replace("/", "~1"))
              for key, token in entries]
    return raw.encode(["utf-8", "utf-16", "utf-32", "utf-8-sig", "utf-8"][variant]), (
        "Duplicate escaped pointers and blank key", "Signed zero and nested numeric spelling",
        "Duplicate nested members", "Control characters in object keys", "Mixed array and numeric-looking key"
    )[group], "Authored JSON tokens", projection(*labels)


def xml(fmt, group, variant):
    value = VALUES[variant]
    literal = escape(value)
    if group == 0:
        ns = f"urn:stores:{variant}"
        raw = f'<r xmlns:s="{ns}"><s:item>{literal}</s:item><item>{literal}</item><s:item/></r>'
        labels = [item(value, xml_path=f"/r[1]/{{{ns}}}item[1]"), item(value, xml_path="/r[1]/item[1]"),
                  item("", xml_path=f"/r[1]/{{{ns}}}item[2]", xml_content="empty")]
    elif group == 1:
        raw = f'<r xml:space="preserve"> <x>{literal}</x>\t<x xml:space="default"> </x>  </r>'
        labels = [item(" ", xml_path="/r[1]"), item(value, xml_path="/r[1]/x[1]"),
                  item("\t", xml_content="tail"), item('{"{http://www.w3.org/XML/1998/namespace}space": "default"}',
                  xml_path="/r[1]/x[2]", xml_content="attributes"), item("  ", xml_content="tail")]
    elif group == 2:
        raw = f'<r>Intake<x><![CDATA[{value}]]></x> after <?slot ignored-label?><x>last</x> released</r>'
        labels = [item("Intake", type="field"), item(value, xml_path="/r[1]/x[1]"),
                  item(" after ", xml_content="tail"), item("last", xml_path="/r[1]/x[2]"),
                  item(" released", xml_content="tail")]
    elif group == 3:
        raw = f'<r><!--Ignored label--><x code="{literal}"/><x code="00042">{literal}</x></r>'
        labels = [item(json.dumps({"code": value}, ensure_ascii=False), xml_content="attributes", attributes={"code": value}),
                  item(value, xml_content="text", attributes={"code": "00042"})]
    else:
        raw = f'<r><x>A&#13;B&#10;{literal}</x><y>&lt;entry&gt;</y></r>'
        labels = [item("A\rB\n" + value, tag="x"), item("<entry>", tag="y")]
    assert ET.fromstring(raw).tag == "r"
    return raw.encode(["utf-8", "utf-16", "utf-32", "utf-8-sig", "utf-8"][variant]), (
        "Namespace and local-name sibling numbering", "Inherited and reset XML whitespace",
        "CDATA and processing-instruction boundaries", "Attribute-only and text-bearing elements",
        "Numeric character references and escaped markup"
    )[group], "Authored and independently decoded XML", projection(*labels)


def markup(fmt, group, variant):
    value = VALUES[variant]
    safe = escape(value)
    tick = chr(96)
    if fmt == "HTML":
        snippets = [
            (f'<template><p>Internal label</p></template><p>{safe}</p><p hidden>Internal label</p><p>{CLOSING}</p>',
             [fact(value, type="paragraph"), fact(CLOSING, type="paragraph")], ["Internal label"]),
            (f'<figure><img src="map.png" alt="{safe}"><figcaption>{CLOSING}</figcaption></figure>',
             [fact(value, image_alt=True), fact(CLOSING, type="caption")], []),
            (f'<dl><dt>Receipt</dt><dd><strong>{safe}</strong></dd><dt>{CLOSING}</dt></dl>',
             [fact("Receipt: " + value, type="field", label="Receipt"), fact(CLOSING, type="definition_term")], []),
            (f'<blockquote><p>{safe}</p><blockquote><p>{CLOSING}</p></blockquote></blockquote>',
             [fact(value, quote_depth=1), fact(CLOSING, quote_depth=2)], []),
            (f'<table><caption>{safe}</caption><tr><th scope="row">00042</th><td>{CLOSING}</td></tr></table>',
             [fact(value, type="caption"), fact(rows=[["00042", CLOSING]])], []),
        ]
        names = ("Inert and hidden markup", "Figure alternative and caption ownership", "Definition with a dangling term",
                 "Nested block quotation depth", "Caption before its table")
        fragment, facts, absent = snippets[group]
        source = '<!doctype html><meta charset="utf-8"><main>' + fragment + '</main>'
    else:
        snippets = [
            (f'## {value} ##\n\n{CLOSING}', [fact(value, type="heading", level=2), fact(CLOSING)]),
            (f'~~~text\n## {value}\n~~~\n\n{CLOSING}', [fact(f"## {value}", contains=True, type="code"), fact(CLOSING)]),
            (f'> {value}\n>\n>> {CLOSING}', [fact(value, quote_depth=1), fact(CLOSING, quote_depth=2)]),
            (f'| Receipt | Status |\n| --- | --- |\n| 00042 | {value} |\n\n{CLOSING}',
             [fact(rows=[["Receipt", "Status"], ["00042", value]]), fact(CLOSING)]),
            (f'The label {tick}{value}{tick} was **filed**.\n\n{CLOSING}',
             [fact(f"The label {value} was filed."), fact(CLOSING)]),
        ]
        names = ("Closing ATX heading markers", "Tilde-fenced literal heading", "Nested Markdown block quote",
                 "Pipe table followed by prose", "Inline code and bold inside prose")
        source, facts = snippets[group]
        absent = []
    gold = {"facts": facts, "absent": absent, "shared": [value]}
    if fmt == "MD" and group == 4:
        gold["marked_runs"] = [{"text": value, "marks": ["code"]}, {"text": "filed", "marks": ["bold"]}]
    return source.encode(), names[group], f"Authored {fmt} markup", gold


def outline(fmt, group, variant):
    value = VALUES[variant]
    if fmt == "ORG":
        snippets = [
            (f'* {value}\n** {CLOSING}', [fact(value, type="heading", level=1), fact(CLOSING, type="heading", level=2)]),
            (f'#+BEGIN_EXAMPLE\n* {value}\n#+END_EXAMPLE\n\n{CLOSING}', [fact("* " + value, type="code", contains=True), fact(CLOSING)]),
            (f'#+BEGIN_QUOTE\n{value}\n#+END_QUOTE\n\n{CLOSING}', [fact(value, quote_depth=1), fact(CLOSING)]),
            (f'| Receipt | Status |\n|---------+--------|\n| 00042   | {value} |\n\n{CLOSING}',
             [fact(rows=[["Receipt", "Status"], ["00042", value]]), fact(CLOSING)]),
            (f'# {CLOSING} private\nAccount ~00042~: {value}\n\n{CLOSING}', [fact("Account 00042: " + value), fact(CLOSING)]),
        ]
    else:
        literal = chr(96) * 2
        snippets = [
            (f'{value}\n{"=" * 25}\n\n{CLOSING}\n{"-" * 25}', [fact(value, type="heading", level=1), fact(CLOSING, type="heading", level=2)]),
            (f'Posted::\n\n    # {value}\n\n{CLOSING}', [fact("# " + value, type="code", contains=True), fact(CLOSING)]),
            (f'.. warning:: {value}\n\n{CLOSING}', [fact(value, admonition="warning"), fact(CLOSING)]),
            (f'Receipt\n    {value}\n\n{CLOSING}', [fact(f"Receipt: {value}", label="Receipt"), fact(CLOSING)]),
            (f'.. {CLOSING} private\n\nAccount {literal}00042{literal}: {value}\n\n{CLOSING}', [fact("Account 00042: " + value), fact(CLOSING)]),
        ]
    source, labels = snippets[group]
    return (source + "\n").encode(), (
        "Heading hierarchy", "Literal block with markup-looking content", "Structured enclosure for prose",
        "Labelled value and following prose", "Comment exclusion with an inline literal"
    )[group], f"Authored {fmt} dialect", {"facts": labels, "absent": [CLOSING + " private"], "shared": [value]}


def rtf(fmt, group, variant):
    mark, switch = [("bold", r"\b"), ("italic", r"\i"), ("underline", r"\ul"),
                    ("strikethrough", r"\strike"), ("small_caps", r"\scaps")][variant]
    body = [
        r"Receipt {\b approved{\b0 original} accepted}\par Closing inventory",
        r"{\*\generator Hidden producer;}\pard Literal \{check\} \\ trail\par Closing inventory",
        r"Opening{\footnote Witness register}\par Closing inventory",
        r"Signed\line Confirmed\tab Next\par Closing inventory",
        rf"{switch} Purchase\plain  {{\b approved}}\par Closing inventory",
    ][group]
    extra = [
        {"marked_runs": [{"text": "approved", "marks": ["bold"]}, {"text": " accepted", "marks": ["bold"]}]},
        {"absent": ["Hidden producer"]},
        {},
        {},
        {"marked_runs": [{"text": "Purchase", "marks": [mark]}, {"text": "approved", "marks": ["bold"]}]},
    ][group]
    label = ["Receipt approvedoriginal accepted", r"Literal {check} \ trail", "Opening", "Signed\nConfirmed\tNext",
             "Purchase approved"][group]
    facts = [fact(label)]
    facts.append(fact(CLOSING))
    if group == 2:
        facts.append(fact("Witness register", part="footnote"))
    if group != 4:
        body = rf"{switch} Source marker {variant}\plain\par " + body
        facts.insert(0, fact(f"Source marker {variant}"))
        extra.setdefault("marked_runs", []).append({"text": f"Source marker {variant}", "marks": [mark]})
    return (r"{\rtf1\ansi " + body + "}").encode(), (
        "Nested direct-format overrides and restoration", "Ignorable destination and escaped punctuation",
        "Footnote destination and body continuation", "Soft break and tab in a paragraph",
        "Explicit character-format release"
    )[group], "Authored RTF control words", {"facts": facts, **extra}


def notebook(fmt, group, variant):
    value = VALUES[variant]
    source = f"# current posting {variant}\nvalue = '00042'\n"
    code = {"cell_type": "code", "id": f"post-{variant}", "execution_count": variant + 1, "metadata": {},
            "source": source.splitlines(keepends=True), "outputs": []}
    result, expected, absent = (
        ({"output_type": "stream", "name": "stderr", "text": [value, "\r", "Retried\n"]},
         item(value + "\rRetried\n", type="code", stream="stderr"), []),
        ({"output_type": "error", "ename": "ValueError", "evalue": value, "traceback": []},
         item("ValueError: " + value, type="code", error_name="ValueError", error_value=value), []),
        ({"output_type": "display_data", "metadata": {}, "data": {"text/markdown": f"**{value}**", "text/plain": "Ignored plain output"}},
         item(value, mime_type="text/markdown"), ["Ignored plain output"]),
        ({"output_type": "execute_result", "metadata": {}, "execution_count": variant + 1,
          "data": {"application/json": {"post": value, "ordinal": variant}, "text/plain": "Ignored plain output"}},
         item(json.dumps({"post": value, "ordinal": variant}, ensure_ascii=False), mime_type="application/json"), ["Ignored plain output"]),
        ({"output_type": "display_data", "metadata": {}, "data": {"text/html": "<span></span>", "text/plain": [value, "\n"]}},
         item(value + "\n", mime_type="text/plain"), []),
    )[group]
    code["outputs"].append(result)
    raw = {"cell_type": "raw", "id": "remainder", "metadata": {}, "source": CLOSING}
    book = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"language_info": {"name": "python"}}, "cells": [code, raw]}
    text, fields = expected
    labels = projection(item(source, notebook_cell=1, cell_id=f"post-{variant}", part="cell_source", language="python"),
                        item(text, notebook_cell=1, part="cell_output", output_index=1,
                             output_type=result["output_type"], **fields),
                        item(CLOSING, notebook_cell=2, cell_id="remainder", part="cell_source"))
    return json.dumps(book, ensure_ascii=False).encode(), ("Saved stderr chunks", "Error without a traceback",
        "Markdown MIME preference", "JSON execute result over plain representation", "Empty rich display falls back"
    )[group], "Authored Jupyter nbformat v4", {**labels, "absent": absent}


def eml(fmt, group, variant):
    from wave_405 import zip_bytes

    value = VALUES[variant]
    message = EmailMessage(policy=policy.SMTP)
    message["Subject"] = f"Record {variant}: {value}"
    message["From"] = "writer@example.invalid"
    message["To"] = "registry@example.invalid"
    message.set_content(value, cte=["base64", "quoted-printable", "8bit", "base64", "quoted-printable"][variant])
    labels = [fact("Subject: " + str(message["Subject"]), contains=True, type="message_headers")]
    absent = []
    if group == 0:
        message.set_content(value + "\n> " + CLOSING)
        labels.extend([fact(value, type="paragraph"), fact("> " + CLOSING, type="quoted_reply")])
    elif group == 1:
        message.add_alternative(f"<h2>{escape(CLOSING)}</h2>", subtype="html")
        message.set_boundary("author-405-alternatives")
        labels.append(fact(CLOSING, type="heading", level=2))
        absent.append("Subject: " + CLOSING)
    elif group == 2:
        name = f"Receipt {variant} é.txt"
        message.add_attachment(CLOSING.encode(), maintype="application", subtype="octet-stream", filename=name)
        message.set_boundary("author-405-mixed")
        labels.extend([fact(value, type="paragraph"), fact(CLOSING, source_path=[name])])
    elif group == 3:
        forward = EmailMessage(policy=policy.SMTP)
        forward["Subject"] = "Forwarded register"
        forward.set_content(CLOSING)
        message.add_attachment(forward, filename="forwarded.eml")
        message.set_boundary("author-405-forwarded")
        labels.extend([fact(value, type="paragraph"), fact(CLOSING, source_path=["forwarded.eml"])])
    else:
        message.add_attachment(zip_bytes(("notice.txt", CLOSING.encode())), maintype="application",
                               subtype="zip", filename="notice.zip")
        message.set_boundary("author-405-zip")
        labels.extend([fact(value, type="paragraph"), fact(CLOSING, source_path=["notice.zip", "notice.txt"])])
    return message.as_bytes(), ("Quoted reply block", "Rich alternative selected once", "International attachment filename",
                                "Attached original message", "Archived mail attachment")[group], "Python EmailMessage", {
        "facts": labels, "absent": absent}


def epub(fmt, group, variant):
    value = VALUES[variant]
    folder = "OEBPS/guide"
    first = ["route.xhtml", "guide one.xhtml", "état.xhtml", "entry#42.xhtml", "memo+review.xhtml"][variant]
    second = "release.xhtml"
    skipped = "unselected.xhtml"
    body = [f"<h1>{escape(value)}</h1>", f"<blockquote><p>{escape(value)}</p></blockquote>",
            f"<figure><figcaption>{escape(value)}</figcaption></figure>", f"<p><strong>{escape(value)}</strong></p>",
            f"<p>{escape(value)}<br/>{CLOSING}</p>"][group]
    xhtml = lambda fragment: '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Posting</title></head><body>' + fragment + "</body></html>"
    container = f'<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles><rootfile full-path="{folder}/guide.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
    items = "".join(f'<item id="c{i}" href="{quote(chapter)}" media-type="application/xhtml+xml"/>'
                    for i, chapter in enumerate([first, second, skipped]))
    opf = ('<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="id" version="3.0">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:test:receipts</dc:identifier>'
           '<dc:title>Receipts</dc:title><dc:language>en</dc:language></metadata>'
           f'<manifest>{items}</manifest><spine><itemref idref="c0"/><itemref idref="c1"/></spine></package>')
    entries = [("mimetype", b"application/epub+zip", ZIP_STORED)]
    for name, content in [("META-INF/container.xml", container), (f"{folder}/guide.opf", opf),
                          (f"{folder}/{second}", xhtml("<p>After the selected chapter</p>")),
                          (f"{folder}/{skipped}", xhtml("<p>Off spine draft</p>")), (f"{folder}/{first}", xhtml(body))]:
        entries.append((name, content.encode(), ZIP_DEFLATED))
    kind = ["heading", "paragraph", "caption", "paragraph", "paragraph"][group]
    return archive(entries), "EPUB spine order with encoded chapter path and " + kind, "Authored EPUB OPF and XHTML", {
        "facts": [fact(value, contains=group == 4, type=kind, spine_index=1, part=f"{folder}/{first}"),
                  fact("After the selected chapter", spine_index=2, part=f"{folder}/{second}")],
        "absent": ["Off spine draft"], "shared": [value]}


def zip_fixture(fmt, group, variant):
    from wave_405 import email_bytes, zip_bytes

    value = VALUES[variant]
    name = ["draft.txt", "dépôt.txt", "東京.txt", "review & close.txt", "#00042.txt"][variant]
    labels = [fact(value, source_path=[f"posted/{name}"]), fact(CLOSING, source_path=[f"archive/{name}"])]
    source = [(f"posted/{name}", value.encode()), (f"archive/{name}", CLOSING.encode())]
    if group == 1:
        source.insert(0, ("empty-directory/", b""))
    elif group == 2:
        source[0] = ("posted.zip", zip_bytes((name, value.encode())))
        labels[0] = fact(value, source_path=["posted.zip", name])
    elif group == 3:
        source[0] = ("delivery.eml", email_bytes(name, value.encode()))
        labels[0] = fact(value, source_path=["delivery.eml", name])
    elif group == 4:
        source[0] = ("posted.json", json.dumps({"register": value}, ensure_ascii=False).encode())
        labels[0] = fact("register: " + json.dumps(value, ensure_ascii=False), source_path=["posted.json"], pointer="/register")
    return zip_bytes(*source), ("Matching basenames in distinct folders", "Directory entry before readable members",
        "Nested ZIP member owner", "MIME attachment inside ZIP", "Structured child retains its pointer"
    )[group], "Python zipfile and independent child writers", {"facts": labels}


BUILDERS = {"CSV": delimited, "TSV": delimited, "TXT": plain, "JSON": literal_json, "JSONL": literal_json,
            "XML": xml, "HTML": markup, "MD": markup, "ORG": outline, "RST": outline, "RTF": rtf,
            "IPYNB": notebook, "EML": eml, "EPUB": epub, "ZIP": zip_fixture}
