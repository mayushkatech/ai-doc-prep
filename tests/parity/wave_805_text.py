"""File exports, mail bodies and publishing packages with source-specific checks."""

import json
from email import policy
from email.message import EmailMessage
from html import escape
from io import BytesIO
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from fieldwork_track import fact
from fixtures import archive
from next_wave_delimited import encode
from wave_405_text import item, projection

VALUES = ("Route 0087", "Quai été", "納入記録", "Recheck & close", "Prix €18")
CLOSE = "Inventory submission accepted"


def dump(value):
    return json.dumps(value, ensure_ascii=False)


def delimited(fmt, feature, variant):
    value = VALUES[variant]
    sep = "\t" if fmt == "TSV" else [",", ";", "|", ",", ";"][variant]
    codec = ["utf-8", "cp1252", "utf-16", "utf-8-sig", "utf-32"][variant]
    eol = ["\n", "\r\n", "\r", "\r\n", "\n"][variant]
    rows = [["Part", "Source note", "Dispatch"], ["000087", value, "Ready"]]
    status = {}
    if feature == 0:
        rows[1][1] += '\n"' + ("c" * (132_000 + 119 * variant)) + '"'
        rows.append(["000088", "Stock receipt after long notes", "Signed"])
        status["large_export"] = True
    elif feature == 1:
        rows[0][1] = sep + '"Vendor header"'
        rows[1][2] = f"Notes{sep} prior{sep} revision 0"
        rows.append(["000088", "Reviewed on receipt", ""])
    elif feature == 2:
        rows[0].insert(1, "")
        rows[1].insert(1, " ")
        rows.append(["", value, " ", "Closed", "Unexpected final field"])
    elif feature == 3:
        rows[0][0] = "Original\nPart"
        rows[1][1] = "first\r\n " + value + "\nextra\rnote"
        rows.append(["000089", 'Reached "ready"', "Confirmed"])
    elif feature == 4:
        rows[1][0] = "-000087"
        rows.extend([["000087", value, "negative zero -0"], ["000087", "\u00a0", "zero 0"]])
    elif feature == 5:
        rows[1] = [";000087;", f"\t{value}\t", " \u00a0"]
        rows.extend([["", "", ""], [], ["000089", "Observed suffix", "Complete"]])
    elif feature == 6:
        rows[1][1] = value + '" "'
        rows.append(["Quoted serialization", f'"{value}"', "\""])
    elif feature == 7:
        rows[1][2] = "sep=" + sep
        rows.extend([["# Checked", value, "not a comment"], ["Final row", "", ""]])
    elif feature == 8:
        rows[1][1] = "First label\u00a0" + value
        rows.append(["S/N", "12.000", "=42+18"])
    else:
        rows.append(["Last complete record", value, "Closed"])
        status = {"status": "partial", "warning": "Stopped at malformed record"}
    wire = encode(rows, sep, eol, codec, fmt == "CSV", feature == 9 or variant % 2 == 0)
    if feature == 9:
        bad = ('"Unfinished dispatch' + sep + '000099').encode(codec)
        skip = {"utf-16": 2, "utf-32": 4, "utf-8-sig": 3}.get(codec, 0)
        wire += bad[skip:]
    return wire, (
        "Large quoted export note followed by a complete row", "Quoted delimiter in the header and data",
        "Blank column name and ragged trailing field", "Multiple newline styles inside cells",
        "Repeated identifiers with distinct numeric spellings", "Intentional blank rows and quoted padding",
        "Doubled quotes beside a field boundary", "Comment-like and directive-like cell values",
        "Culture-dependent value spelling and formulas as text", "Valid rows before an interrupted export"
    )[feature], f"Python csv.writer with {codec} source", {"facts": [fact(delimiter=sep)], "matrices": [rows], **status}


def txt(fmt, feature, variant):
    value = VALUES[variant]
    codec = ["utf-8-sig", "cp1252", "utf-16", "utf-16-le", "utf-32"][variant]
    eol = ["\n", "\r\n", "\r", "\r\n", "\n"][variant]
    blocks = [
        [f"Account {value}", "Draft and current filenames"],
        [f"  Left aligned {value}  ", " \t Approved  "],
        ["Printed order: " + value + "\r\ndispatch desk", "Confirmed final"],
        [value + " – status checked", "Signer “verified”"],
        [value + "\u00a0with attached label", "Section\u00a0name"],
        ["  Delivery\t" + value, "  Account\t000087"],
        ["Review <record>" + value + "</record>", "Printed &lt;label&gt;"],
        ["Shift register for " + value + " " + "work order closed " * (270 + variant), CLOSE],
        ["Beginning " + value, "Morning\nNoon\rEvening"],
        ["Approval reference " + value, "A/B 0042 " + value, "Duplicate source context"],
    ][feature]
    sep = "\f\f" if feature in {1, 7, 9} else eol + "\t " + eol
    return sep.join(blocks).encode(codec), (
        "Printed account labels", "Form feeds and leading indentation", "CRLF inside a paragraph",
        "Legacy smart punctuation", "Nonbreaking spaces in visibly separated phrases",
        "Tabbed columns in a prose export", "Literal XML-looking examples", "Long registry note and closing paragraph",
        "Mixed line breaks", "Repeated reference in separate print sections"
    )[feature], f"Authored {codec} text", projection(*(item(text, type="paragraph") for text in blocks))


def structured(fmt, feature, variant):
    value = VALUES[variant]
    members = [
        [("ware/house~", dump(value)), ("ware/house~", "true"), ("", '""')],
        [("curr", f"-0.000{variant}e+007"), ("posted", "10000000000000000000000000000000000001"), ("tag", dump(value))],
        [("parts", f'[{dump(value)}, {{"owner": null, "owner": "dispatch"}}, 0]'), ("sealed", "{}")],
        [("quantity", "-0"), ("revision", "-0.0000"), ("checked", dump(value))],
        [("line\rupload", dump(value + "\r\nclosing\u2028")), ("later", dump(r"\u2028"))],
        [("nested", f'{{"record": {dump(value)}, "ref": [1.00, "01"]}}'), ("final", "false")],
        [("representation", dump('{"not":"a nested member"}')), ("printed", dump(value))],
        [("File ID", dump("  " + value)), ("owner", "null"), ("slot01", "[]")],
        [("serial", "4" * (103 + variant)), ("next", dump(value)), ("value", "2E-09")],
        [("open", dump(value)), ("closed", "[0, null, false, 4.0]")],
    ][feature]
    codec = ["utf-8-sig", "cp1252", "utf-16", "utf-8", "utf-32"][variant]
    if variant == 1 and feature == 4:
        codec = "utf-16"
    notes = {}
    if fmt == "JSONL":
        lines = ["{" + dump(key) + ": " + raw + "}" for key, raw in members]
        if feature in {3, 7}:
            lines = [raw for _, raw in members]
        if feature in {0, 5}:
            lines.insert(1, "")
        if feature == 9:
            lines.insert(1, '{"unavailable":')
            notes = {"status": "partial", "warning": "Skipped invalid JSON on source line 2."}
        source = ["\n", "\r", "\r\n", "\r\n", "\n"][variant].join(lines)
        labels = [item(line, type="record", line=ordinal) for ordinal, line in enumerate(lines, 1)
                  if line and line != '{"unavailable":']
    elif feature in {2, 7}:
        source = "[" + ",\n".join(raw for _, raw in members) + "]"
        labels = [item(f"{i}: {raw}", pointer=f"/{i}") for i, (_, raw) in enumerate(members)]
    else:
        source = "{" + ",\n".join(dump(key) + ":" + raw for key, raw in members) + "}"
        labels = [item(f"{key}: {raw}", pointer="/" + key.replace("~", "~0").replace("/", "~1"))
                  for key, raw in members]
    return source.encode(codec), (
        "Repeated escaped property and empty key", "Exponent and high-precision token spelling",
        "Array with duplicate nested members", "Negative zero forms", "Control escapes and literal backslashes",
        "Nested mixed records with original number spellings", "Serialized JSON as a string",
        "Leading padding and null values", "Long numeric literal and following member", "Interrupted record among readable data"
    )[feature], f"Authored {fmt} tokens, {codec}", {**projection(*labels), **notes}


def xml(fmt, feature, variant):
    value = VALUES[variant]
    v = escape(value)
    features = [
        (f'<p><loc>{v}</loc></p><p><loc>{v}</loc></p>', [
            item(value, xml_path="/dispatch[1]/p[1]/loc[1]"), item(value, xml_path="/dispatch[1]/p[2]/loc[1]")]),
        (f'<p xml:space="preserve"><a> </a>\t<b xml:space="default"> </b>\n{v}</p>', [
            item(dump({"{http://www.w3.org/XML/1998/namespace}space": "preserve"}), tag="p"),
            item(" ", tag="a"), item("\t", xml_content="tail"),
            item(dump({"{http://www.w3.org/XML/1998/namespace}space": "default"}), tag="b"),
            item("\n"+value, xml_content="tail")]),
        (f'<a xmlns:f="urn:controller" f:ref="42">{v}</a><a ref="42">{CLOSE}</a>', [
            item(value, attributes={"{urn:controller}ref": "42"}), item(CLOSE, attributes={"ref": "42"})]),
        (f'<a>{v}<!-- note --> approved<?release accepted?> at depot</a>', [item(value + " approved at depot", tag="a")]),
        (f'<a><![CDATA[{value} <registry>]]> signed</a><a> &amp; accepted </a>', [
            item(value + " <registry> signed", tag="a"), item(" & accepted ", tag="a")]),
        (f'<e xmlns="urn:east"><part>{v}</part></e><e xmlns="urn:old"><part>{v}</part></e>', [
            item(value, xml_path="/dispatch[1]/{urn:east}e[1]/{urn:east}part[1]"),
            item(value, xml_path="/dispatch[1]/{urn:old}e[1]/{urn:old}part[1]")]),
        (f'<a code="&#48;042" revision=""/><a>Ref&#x9;{v}</a>', [
            item('{"code": "0042", "revision": ""}', xml_content="attributes"), item("Ref\t"+value, tag="a")]),
        (f'<p><a>{v}</a> after <a /> and after <a code="0042"/></p>', [
            item(value, xml_path="/dispatch[1]/p[1]/a[1]"), item(" after ", xml_content="tail"),
            item("", xml_path="/dispatch[1]/p[1]/a[2]"), item(" and after ", xml_content="tail"),
            item('{"code": "0042"}', xml_path="/dispatch[1]/p[1]/a[3]")]),
        (f'<a><b><c>{v}</c> reviewed</b> permanently</a>', [
            item(value, tag="c"), item(" reviewed", xml_path="/dispatch[1]/a[1]/b[1]"),
            item(" permanently", xml_path="/dispatch[1]/a[1]")]),
        (f'<marked>  {v} </marked>\n<printed/><!-- prior owner --><close>{CLOSE}</close>', [
            item("  " + value + " ", tag="marked"), item("", tag="printed"), item(CLOSE, tag="close")]),
    ]
    chunk, labels = features[feature]
    source = f"<!-- local export {variant} -->\n<?inventory audit?>\n<dispatch>{chunk}</dispatch>"
    assert ET.fromstring(source).tag == "dispatch"
    return source.encode(["utf-8", "utf-8-sig", "utf-16", "utf-32", "utf-8"][variant]), (
        "Preamble comments and instructions before nested paths", "Significant inherited element whitespace",
        "Qualified attribute beside identically named ordinary attribute", "Comments and instructions between adjacent text",
        "CDATA and literal entity outside it", "Two default namespaces in sibling scopes", "Numeric entities within attributes",
        "Mixed tails around empty and attribute-only siblings", "Child tails assigned to different ancestors",
        "Trailing spaces in printed register"
    )[feature], "Authored XML independently read with ElementTree", projection(*labels)


def markup(fmt, feature, variant):
    value = VALUES[variant]
    safe = escape(value)
    tick = chr(96)
    marks, absent = [], ["Unselected draft prose"]
    if fmt == "HTML":
        parts = [
            ((f'<ul><li>{safe}<ul><li><input type="checkbox" checked>Nested only</li></ul>'
             '<input type="checkbox">Owner approval</li></ul>'),
             [fact(value, checked=False, list_level=0), fact("Nested only", checked=True, list_level=1),
              fact("Owner approval", checked=False, type="list_continuation")]),
            ((f'<table><caption>{safe}</caption><tr><th>Vendor</th><th>Qty</th></tr><tr><td rowspan="2">West</td>'
             '<td>12</td></tr><tr><td>19</td></tr></table>'), [fact(value, type="caption"),
                fact(rows=[["Vendor","Qty"],["West","12"],["19"]])]),
            (f'<p><a href="#revision"><del>{safe}</del></a> approved.</p>', [fact(value+" approved.")]),
            (f'<p>Open <span style="font-style:italic">{safe}</span><br>  reviewed</p>', [fact("Open " + value + "\nreviewed")]),
            (f'<figure><img alt="{safe}" src="drawing.jpg"><figcaption>{CLOSE}</figcaption></figure>',
             [fact(value, image_alt=True), fact(CLOSE, type="caption")]),
            (f'<dl><dt>{safe}</dt><dd>Received</dd><dd>Confirmed</dd><dt>Unrecorded</dt></dl>',
             [fact(value+": Received", label=value), fact(value+": Confirmed", label=value), fact("Unrecorded", type="definition_term")]),
            (f'<blockquote><p>{safe}</p><blockquote><h3>{CLOSE}</h3></blockquote></blockquote>',
             [fact(value, quote_depth=1), fact(CLOSE, quote_depth=2, level=3)]),
            (f'<p hidden>Unselected draft prose</p><p>{safe}<img src="seal.png" alt="Registry seal"></p>', [fact(value+"Registry seal")]),
            (f'<pre><code>{safe}\n  &lt;receipt&gt; &amp; 00087</code></pre>', [fact(value + "\n  <receipt> & 00087", type="code")]),
            (f'<p><span style="font-weight:bold">{safe}<span style="font-weight:normal"> reset</span> signed</span></p>',
             [fact(value+" reset signed")]),
        ]
        if feature == 2:
            marks = [{"text": value, "marks": ["deletion"], "href": "#revision"}]
        elif feature == 3:
            marks = [{"text": value, "marks": ["italic"]}]
        elif feature == 9:
            marks = [{"text": value, "marks": ["bold"]}, {"text": " reset"}, {"text": " signed", "marks": ["bold"]}]
        raw, labels = parts[feature]
        raw = "<!doctype html><html><body>" + raw + "</body></html>"
    else:
        parts = [
            (f'- {value}\n  - Nested only\n\n  {CLOSE}',
             [fact(value, list_level=0), fact("Nested only", list_level=1), fact(CLOSE, type="list_continuation")]),
            (f'| Vendor | Qty |\n| --- | --- |\n| {value} | {tick}00087{tick} |\n| Prior | 19 |',
             [fact(rows=[["Vendor","Qty"],[value,"00087"],["Prior","19"]])]),
            (f'~~[{value}](#revision)~~ approved.', [fact(value+" approved.")]),
            (f'Open *{value}*  \nreviewed', [fact("Open " + value + "\nreviewed")]),
            (f"Published ![{value}](drawing.jpg) with receipt.", [fact("Published "+value+" with receipt.")]),
            (f'---\nowner: {value}\nsource: dispatch\n---\n\n## {CLOSE}',
             [fact(f"owner: {value}\nsource: dispatch"), fact(CLOSE, level=2)]),
            (f'> {value}\n>\n>> ### {CLOSE}', [fact(value, quote_depth=1), fact(CLOSE, quote_depth=2, level=3)]),
            (f'<!-- Unselected draft prose -->\n\n<div><p>{safe}<img src="seal.png" alt="Registry seal"></p></div>',
             [fact(value+"Registry seal")]),
            (f'{tick*3}text\n{value}\n  <receipt> & 00087\n{tick*3}',
             [fact(value+"\n  <receipt> & 00087\n", type="code")]),
            (f'**{value}** reset **signed**', [fact(value+" reset signed")]),
        ]
        if feature == 2:
            marks = [{"text": value, "marks": ["strikethrough"], "href": "#revision"}]
        elif feature == 3:
            marks = [{"text": value, "marks": ["italic"]}]
        elif feature == 9:
            marks = [{"text": value, "marks": ["bold"]}, {"text": " reset "}, {"text": "signed", "marks": ["bold"]}]
        raw, labels = parts[feature]
    return raw.encode(), ("Nested item and scope", "Caption or header adjacent to row data", "Revision mark inside a link",
        "Inline mark and authored hard line break", "Alternative text in context", "Definitions or authored metadata",
        "Nested quote owns a heading", "Hidden content beside an image alternative", "Literal block with special characters",
        "Explicit inline formatting resets")[feature], f"Authored {fmt}", {
        "facts": labels, "absent": absent, "marked_runs": marks, "shared": [value]}


def outline(fmt, feature, variant):
    value, tick = VALUES[variant], chr(96)
    if fmt == "ORG":
        variants = [
            (f'* {value}\n:PROPERTIES:\n:CUSTOM_ID: dock-{variant+1}\n:END:\n** {CLOSE}', [fact(value, anchor=f"dock-{variant+1}"), fact(CLOSE, level=2)]),
            (f'#+begin_quote\n*{value}*\n#+end_quote\n\n{CLOSE}', [fact(value, quote_depth=1), fact(CLOSE)]),
            (f'#+begin_example\n{value}\n  Signed <42>\n#+end_example', [fact(value+"\n  Signed <42>", contains=True, type="code")]),
            (f'| Status | Ticket |\n|--------+--------|\n| {value} | 0087 |\n\n{CLOSE}', [fact(rows=[["Status","Ticket"],[value,"0087"]]), fact(CLOSE)]),
            (f'* {value}\nSCHEDULED: <2025-06-01 Sun>\n:PROPERTIES:\n:CUSTOM_ID: station-{variant}\n:END:\n', [fact(value, anchor=f"station-{variant}"), fact("SCHEDULED: <2025-06-01 Sun>")]),
            (f'- {value}\n  - Printed copy\n\n{CLOSE}', [fact(value, list_level=0), fact("Printed copy", list_level=1), fact(CLOSE)]),
            (f': {value}\n: 00087 recorded\n\n{CLOSE}', [fact(value+"\n00087 recorded", contains=True, type="code"), fact(CLOSE)]),
            (f'Station ~{value}~ with =00087=.\n\n{CLOSE}', [fact(f"Station {value} with 00087."), fact(CLOSE)]),
            (f'# Unapproved schedule\n* Dispatch\n{value}\n\n{CLOSE}', [fact("Dispatch", level=1), fact(value), fact(CLOSE)]),
            (f'* {value}\n\n#+begin_src text\nchecked\n#+end_src\n\n** {CLOSE}', [fact(value, level=1), fact("checked", contains=True, type="code"), fact(CLOSE, level=2)]),
        ]
    else:
        variants = [
            (f'{value}\n===========================\n\n{CLOSE}\n-----------------------------', [fact(value, level=1), fact(CLOSE, level=2)]),
            (f'    *{value}*\n\n{CLOSE}', [fact(value, quote_depth=1), fact(CLOSE)]),
            (f'.. code-block:: text\n\n    {value}\n      Signed <42>', [fact(value+"\n  Signed <42>", contains=True, type="code")]),
            (f'Status\n    {value}\n\n{CLOSE}', [fact("Status: "+value, label="Status"), fact(CLOSE)]),
            (f'.. warning:: {value}\n\n{CLOSE}', [fact(value, admonition="warning"), fact(CLOSE)]),
            (f'- {value}\n\n  - Printed copy\n\n{CLOSE}', [fact(value, list_level=0), fact("Printed copy", list_level=1), fact(CLOSE)]),
            (f'Confirmed::\n\n    {value}\n    00087 recorded\n\n{CLOSE}', [fact(value+"\n00087 recorded", contains=True, type="code"), fact(CLOSE)]),
            (f'Station {tick*2}{value}{tick*2} with {tick*2}00087{tick*2}.\n\n{CLOSE}', [fact(f"Station {value} with 00087."), fact(CLOSE)]),
            (f'.. Unapproved schedule\n\nDispatch\n=============\n\n{value}\n\n{CLOSE}', [fact("Dispatch", level=1), fact(value), fact(CLOSE)]),
            (f'.. important:: {value}\n\n.. note:: {CLOSE}', [fact(value, admonition="important"), fact(CLOSE, admonition="note")]),
        ]
    raw, labels = variants[feature]
    return (raw + "\n").encode(), ("Heading anchors and order", "Styled quotation", "Indented literal block",
        "Labelled values and closing prose", "Planning or warning metadata", "Nested checklist",
        "Fixed-width identifier content", "Inline literals", "Comment exclusion", "Distinct authored roles"
    )[feature], f"Authored {fmt} markup", {"facts": labels, "shared": [value], "absent": ["Unapproved schedule"]}


def rtf(fmt, feature, variant):
    value = VALUES[variant]
    raw = "".join(rf"\u{ord(c) - 65536 if ord(c) > 32767 else ord(c)}?" if not c.isascii() else c for c in value)
    marks, extra = [], {}
    lines = [
        (r"{\b " + raw + r"}\plain  signed", value+" signed"),
        (raw + r"\tab 000087\line " + CLOSE, value+"\t000087\n"+CLOSE),
        (r"{\i " + raw + r"{\i0  reset} checked}", value+" reset checked"),
        (r"\{" + raw + r"\} \\' audit", "{"+value+"} \\' audit"),
        (r"{\header Source " + raw + "}" + raw, value),
        (raw + r"{\footnote Control " + raw + "}", value),
        (r"{\upr{Unselected text}{\*\ud " + raw + "}}", value),
        (raw + r"{\sub 0087}", value+"0087"),
        (r"{\*\generator Unselected text;}" + raw + r"\line signed", value+"\nsigned"),
        (raw + r"\par {\strike Withdrawn copy}\par " + CLOSE, value),
    ]
    source, expected = lines[feature]
    labels = [fact(expected, part="body")]
    if feature == 0:
        marks = [{"text": value, "marks": ["bold"]}]
    elif feature == 2:
        marks = [{"text": value, "marks": ["italic"]}, {"text": " checked", "marks": ["italic"]}]
    elif feature == 4:
        extra["story_facts"] = [fact("Source "+value, part="header")]
    elif feature == 5:
        extra["story_facts"] = [fact("Control "+value, part="footnote")]
    elif feature == 7:
        marks = [{"text": "0087", "marks": ["subscript"]}]
    elif feature == 9:
        labels.append(fact("Withdrawn copy", part="body"))
        marks = [{"text": "Withdrawn copy", "marks": ["strikethrough"]}]
    if feature != 9:
        source += r"\par " + CLOSE
    labels.append(fact(CLOSE, part="body"))
    return (r"{\rtf1\ansi\uc1 " + source + "}").encode("ascii"), (
        "Explicit formatting reset", "Tab followed by a hard line break", "Nested override and restored italics",
        "Escapes beside native punctuation", "Page story separated from body", "Note owner separated from following prose",
        "Unicode alternative selected", "Subscript identifier", "Ignored generator destination", "Struck prior entry in intact paragraphs"
    )[feature], "Authored native RTF controls", {"facts": labels, "marked_runs": marks, "absent": ["Unselected text"], **extra}


def notebook(fmt, feature, variant):
    value = VALUES[variant]
    code = f"ledger = {value!r}\n"
    cell = {"cell_type": "code", "id": "posted-source", "metadata": {}, "source": [code],
            "execution_count": variant + 2, "outputs": []}
    special = {
        0: ({"output_type": "stream", "name": "stdout", "text": [value, "\n0042 issued\n"]}, value+"\n0042 issued\n"),
        1: ({"output_type": "stream", "name": "stderr", "text": [value, "\rRetry\n"]}, value+"\rRetry\n"),
        2: ({"output_type": "display_data", "data": {"text/html": f"<p><u>{escape(value)}</u></p>",
              "text/plain": "Prior hidden value"}}, value),
        3: ({"output_type": "display_data", "data": {"text/markdown": f"**{value}**"}}, value),
        4: ({"output_type": "execute_result", "execution_count": variant + 2,
             "data": {"application/json": {"printed": value, "id": "0087"}}}, dump({"printed": value, "id": "0087"})),
        5: ({"output_type": "error", "ename": "LookupError", "evalue": value, "traceback": ["Trace", value]}, "Trace\n"+value),
        6: ({"output_type": "display_data", "data": {"text/html": "<span></span>", "text/plain": [value, "\n"]}}, value+"\n"),
        7: ({"output_type": "display_data", "data": {"text/latex": [value, "\n"]}}, value+"\n"),
        8: ({"output_type": "display_data", "data": {"application/javascript": [value]}}, value),
        9: ({"output_type": "stream", "name": "stdout", "text": ["Repaired result ", value]}, "Repaired result "+value),
    }
    output, text = special[feature]
    meta = {}
    if feature == 9:
        cell["outputs"].append({"output_type": "stream", "name": "stdout", "text": None})
        meta.update(status="partial", warning="Malformed saved output")
    if "data" in output:
        output["metadata"] = {}
    cell["outputs"].append(output)
    raw = {"cell_type": "raw", "id": "raw-receipt", "metadata": {}, "source": [CLOSE, "\n"]}
    book = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"language_info": {"name": "python"}}, "cells": [cell, raw]}
    labels = projection(item(code, notebook_cell=1, part="cell_source", language="python", execution_count=variant+2),
                        item(text, notebook_cell=1, part="cell_output", output_index=len(cell["outputs"]),
                             output_type=output["output_type"]),
                        item(CLOSE+"\n", notebook_cell=2, part="cell_source", cell_type="raw"))
    return dump(book).encode(), ("Stored stdout fragment", "Progress-return text on stderr", "HTML preferred to stale plain output",
        "Styled Markdown display", "JSON cache paired with execution counter", "Exception traceback pieces",
        "Blank HTML fallback to the stored text", "Package retains saved LaTeX", "Script displayed as saved source",
        "Malformed output followed by a readable result")[feature], "Authored nbformat v4", {
        **labels, **meta, "absent": ["Prior hidden value"]}


def mail(fmt, feature, variant):
    value = VALUES[variant]
    message = EmailMessage(policy=policy.SMTP)
    message["From"], message["To"], message["Subject"] = "records@example.invalid", "inbox@example.invalid", f"Dispatch {value}"
    cte = ["base64", "quoted-printable", "8bit", "quoted-printable", "base64"][variant]
    message.set_content(value, cte=cte)
    labels = [fact(f"Subject: Dispatch {value}", contains=True, type="message_headers"), fact(value)]
    extra = {}
    if feature == 0:
        message.set_content(value+"\n\n> Earlier copy\n\n"+CLOSE, cte=cte)
        labels += [fact("> Earlier copy", type="quoted_reply"), fact(CLOSE)]
    elif feature == 1:
        message.add_alternative(f"<p><strong>{escape(value)}</strong></p><p>{CLOSE}</p>", subtype="html")
        labels.append(fact(CLOSE))
        extra["marked_runs"] = [{"text": value, "marks": ["bold"]}]
    elif feature == 2:
        mailname = f"entrée état {variant + 1}.txt"
        message.add_attachment(CLOSE.encode(), maintype="text", subtype="plain", filename=mailname)
        labels.append(fact(CLOSE, source_path=[mailname]))
    elif feature == 3:
        message.set_content(f"<blockquote><p>{escape(value)}</p></blockquote><p>{CLOSE}</p>", subtype="html")
        labels[-1] = fact(value, quote_depth=1)
        labels.append(fact(CLOSE))
    elif feature == 4:
        message.add_attachment(("{\"count\":\"00087\",\"status\":"+dump(value)+"}").encode(),
                               maintype="application", subtype="json", filename="summary.json")
        labels += [fact('count: "00087"', source_path=["summary.json"], pointer="/count"),
                   fact("status: "+dump(value), source_path=["summary.json"], pointer="/status")]
    elif feature == 5:
        message.add_attachment(b"", maintype="text", subtype="plain", filename="missing.txt")
        message.add_attachment(CLOSE.encode(), maintype="text", subtype="plain", filename="verified.txt")
        labels.append(fact(CLOSE, source_path=["verified.txt"]))
        extra.update(status="partial", warning="missing.txt (empty)")
    elif feature == 6:
        nested = EmailMessage(policy=policy.SMTP)
        nested["Subject"] = "Signed dispatch"
        nested.set_content(CLOSE)
        message.add_attachment(nested, filename="signed.eml")
        labels.append(fact(CLOSE, source_path=["signed.eml"]))
    elif feature == 7:
        message.set_content(value+"\n\n"+CLOSE, charset="utf-8", cte=cte)
        labels.append(fact(CLOSE))
    elif feature == 8:
        message.add_attachment(b"Part\tStatus\r\n000087\tVerified\r\n", maintype="text", subtype="tab-separated-values",
                               filename="details.tsv")
        labels.append(fact(rows=[["Part","Status"],["000087","Verified"]], source_path=["details.tsv"]))
    else:
        message.add_alternative("<p>Retired draft</p>", subtype="html")
        extra["absent"] = ["Retired draft"]
    if message.is_multipart():
        message.set_boundary("inventory-email-805")
    return message.as_bytes(), ("Quoted history between original paragraphs", "Rich alternative and original formatting",
        "Encoded source attachment name", "HTML-only quoted body", "Record pointers within a MIME attachment",
        "Empty attachment and surviving text", "Attached original under its own path", "Paragraph break after transfer decoding",
        "A TSV MIME attachment", "Retain the authoritative plain alternative")[feature], "Python EmailMessage", {"facts": labels, **extra}


def epub(fmt, feature, variant):
    value = VALUES[variant]
    v = escape(value)
    folder = "OPS/transfer"
    first = ["réception.xhtml", "guide room.xhtml", "手順.xhtml", "case+2.xhtml", "journal#9.xhtml"][variant]
    text, expect = [
        (f"<h1>{v}</h1>", fact(value, type="heading", level=1)),
        (f"<p>Issued <em>{v}</em>.</p>", fact("Issued "+value+".")),
        (f'<blockquote><p>{v}</p></blockquote>', fact(value, quote_depth=1)),
        (f'<dl><dt>{v}</dt><dd>Signed</dd><dd>Located</dd></dl>', fact(value+": Signed", label=value)),
        (f'<figure><img alt="{v}" src="photo.png"/><figcaption>{CLOSE}</figcaption></figure>', fact(value, image_alt=True)),
        (f'<table><caption>{v}</caption><tr><td>Lot</td><td>0087</td></tr></table>', fact(value, type="caption")),
        (f'<p><a href="#release">{v}</a><br/>Signed</p>', fact(value+"\nSigned")),
        (f'<p hidden="hidden">Stale draft</p><p>{v}</p>', fact(value)),
        (f'<ol><li>{v}</li></ol>', fact(value, list_level=0)),
        (f'<pre>{v}\n  0087</pre>', fact(value+"\n  0087", type="code")),
    ][feature]
    items = f'<item id="a" href="{quote(first)}" media-type="application/xhtml+xml"/>' + (
        '<item id="b" href="done.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="unused" href="old.xhtml" media-type="application/xhtml+xml"/>')
    root = ('<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">'
            f'<rootfiles><rootfile full-path="{folder}/volume.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    package = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="volume">'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="volume">urn:ledger:0087</dc:identifier>'
               '<dc:title>Dispatch</dc:title><dc:language>en</dc:language></metadata>'
               f'<manifest>{items}</manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>')
    def xhtml(contents):
        return f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Dispatch</title></head><body>{contents}</body></html>'
    entries = [("mimetype", b"application/epub+zip", ZIP_STORED)]
    for path, content in [("META-INF/container.xml", root), (f"{folder}/volume.opf", package),
                          (f"{folder}/done.xhtml", xhtml(f"<h2>{CLOSE}</h2>")),
                          (f"{folder}/old.xhtml", xhtml("<p>Excluded earlier draft</p>")),
                          (f"{folder}/{first}", xhtml(text))]:
        entries.append((path, content.encode(), ZIP_DEFLATED))
    owner = {"part": f"{folder}/{first}", "spine_index": 1}
    expect["fields"].update(owner)
    labels = [expect]
    if feature == 3:
        labels.append(fact(value+": Located", label=value, **owner))
    if feature == 4:
        labels.append(fact(CLOSE, type="caption", **owner))
    if feature == 5:
        labels.append(fact(rows=[["Lot","0087"]], **owner))
    labels.append(fact(CLOSE, type="heading", spine_index=2, part=f"{folder}/done.xhtml"))
    return archive(entries), ("Heading", "Emphasized phrase", "Block quotation", "Multiple definitions",
        "Image alternative and caption", "Table caption and cells", "Local hyperlink and line break", "Concealed draft",
        "Numbered item", "Code whitespace")[feature] + " in an encoded EPUB spine entry", "Authored EPUB OPF and XHTML", {
        "facts": labels, "shared": [value], "absent": ["Excluded earlier draft", "Stale draft"]}


def zip_fixture(fmt, feature, variant):
    from wave_405 import zip_bytes

    value = VALUES[variant]
    name = f"review/dépôt {variant + 1:02d}.txt"
    tail = "Release.txt"
    items = [(name, value.encode(), ZIP_STORED), (tail, CLOSE.encode(), ZIP_DEFLATED)]
    labels = [fact(value, source_path=[name]), fact(CLOSE, source_path=[tail])]
    extra = {}
    if feature == 0:
        items.append((f"prior/{name.rsplit('/',1)[-1]}", b"Prior release recorded", ZIP_DEFLATED))
        labels += [fact("Prior release recorded", source_path=[f"prior/{name.rsplit('/',1)[-1]}"])]
    elif feature == 1:
        items.insert(0, ("empty folder/", b"", ZIP_STORED))
    elif feature == 2:
        items[0] = ("regional.zip", zip_bytes((name, value.encode())), ZIP_DEFLATED)
        labels[0] = fact(value, source_path=["regional.zip",name])
    elif feature == 3:
        items.insert(1, ("missing.txt", b"", ZIP_DEFLATED))
        extra = {"status":"partial", "warning":"missing.txt (empty)"}
    elif feature == 4:
        items.reverse()
        labels.reverse()
    elif feature == 5:
        items[0] = ("register.xml", f"<doc><approved>{escape(value)}</approved></doc>".encode(), ZIP_DEFLATED)
        labels[0] = fact(value, xml_path="/doc[1]/approved[1]", source_path=["register.xml"])
    elif feature == 6:
        items[0] = ("receipt.jsonl", (dump({"part":value})+"\n{}\n").encode(), ZIP_DEFLATED)
        labels[0] = fact(dump({"part":value}), line=1, source_path=["receipt.jsonl"])
    elif feature == 7:
        items[0] = ("ledger.CSV", encode([["Part","Route"],["0087",value]], ",", "\r\n", "utf-8", False, True), ZIP_DEFLATED)
        labels[0] = fact(rows=[["Part","Route"],["0087",value]], source_path=["ledger.CSV"])
    elif feature == 8:
        items[0] = (name, (value+"\n\nFiled separately").encode("utf-16"), ZIP_DEFLATED)
        labels.insert(1, fact("Filed separately", source_path=[name]))
    else:
        items.insert(0, ("manifest.log", b"Before the selected receipt", ZIP_DEFLATED))
        labels.insert(0, fact("Before the selected receipt", source_path=["manifest.log"]))
    data = archive(items, streamed=feature == 9)
    with ZipFile(BytesIO(data)) as package:
        assert package.namelist() == [path for path, _, _ in items]
    return data, ("Reused basename under different owners", "Directory entry skipped", "Archive inside published package",
        "Partial recovery through an empty member", "Members in stored sequence", "XML field owner", "JSON Lines owner",
        "Case-insensitive CSV member suffix", "UTF-16 member", "Archive written without seeking"
    )[feature], "Python ZipFile with independently inspected directory", {"facts": labels, **extra}


BUILDERS = {"CSV": delimited, "TSV": delimited, "TXT": txt, "JSON": structured, "JSONL": structured, "XML": xml,
            "HTML": markup, "MD": markup, "ORG": outline, "RST": outline, "RTF": rtf, "IPYNB": notebook,
            "EML": mail, "EPUB": epub, "ZIP": zip_fixture}
