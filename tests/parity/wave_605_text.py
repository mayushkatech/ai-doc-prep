"""Text exports, publishing packages, saved notebooks, and mailroom source files."""

from email import policy
from email.message import EmailMessage
from html import escape
from io import BytesIO
import json
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from fieldwork_track import fact
from fixtures import archive
from next_wave_delimited import encode
from wave_405_text import item, projection


LABELS = ("Lot 0042", "Dépôt 0527", "受付 307", "Stock & QA", "Prix €19,50")
END = "Final audit entry"


def delimited(fmt, feature, variant):
    value = LABELS[variant]
    sep = "\t" if fmt == "TSV" else [",", ";", "|", ";", ","][variant]
    codec, eol = [("utf-8", "\n"), ("utf-8-sig", "\r\n"), ("utf-16", "\r\n"),
                  ("utf-16-be", "\r"), ("utf-32", "\n")][variant]
    directive = fmt == "CSV"
    table = [["Identifier", "Details", "Verified"], ["000042", value, "Yes"]]
    if feature == 0:
        table[-1][1] = f'{value}{sep} signed as "received"'
    elif feature == 1:
        table[0][1] = "First address\r\nSecond address"
        table[-1][1] = value + "\nGate 5\rLoading area"
    elif feature == 2:
        table[0].extend(["Quality", "Closing"])
        table[-1].extend(["", "", "Extra"])
        table.extend([[], ["000043", "", ""]])
    elif feature == 3:
        table[-1][0] = "=SUM(1,2)"
        table.append(["'=SUM(1,2)", value, "+00042"])
    elif feature == 4:
        table[-1][1] = " " + value + " \u00a0"
        table.append(["A\u200bB", "A B", "\t" if sep != "\t" else " "])
    elif feature == 5:
        table[-1][1] = '"' + value + '"'
        table.append(["Escaped pair", '""', '"'])
    elif feature == 6:
        table[0][0] = "sep=" + sep
        table.append(["# comment-looking row", "still data", ""])
    elif feature == 7:
        table[-1][1] = value + " | " + "Schedule entry. " * (260 + variant * 5)
        table.append(["Following", "0043", "No"])
    elif feature == 8:
        table[-1] = [value, "12,50", "-0.00"]
        table.append(["00043", "12.50", "0.00"])
    else:
        table[-1][1] = value + "\r\n  "
        table.append(["No last newline", " ", ""])
    if variant == 3 and not directive:
        # A long ASCII header keeps the omitted-BOM endian cue unambiguous.
        table[0][0] += " shipment receiving and verification worksheet"
    status = {}
    if feature == 9:
        wire = encode(table, sep, eol, codec, directive, True)
        # Append an ordinary incomplete final quote as found in interrupted exports.
        bad = (f'00206{sep}"unfinished data').encode(codec)
        if codec in {"utf-16", "utf-32", "utf-8-sig"}:
            bad = bad[{"utf-16": 2, "utf-32": 4, "utf-8-sig": 3}[codec]:]
        wire += bad
        status = {"status": "partial", "warning": "Stopped at malformed record"}
    else:
        wire = encode(table, sep, eol, codec, directive, variant != 4)
    names = ("Embedded delimiters and escaped names", "Multiline contact addresses",
             "Empty records and ragged export cells", "Formula-looking source literals",
             "Whitespace and zero-width identifiers", "Escaped quotes adjacent to cell boundaries",
             "Directive or comment spelling inside the data", "Long note before later records",
             "Decimal spellings and signed zero", "Recover rows preceding an interrupted field")
    return wire, names[feature], f"Python csv.writer, {codec}", {
        "facts": [fact(delimiter=sep)], "matrices": [table], **status}


def plain(fmt, feature, variant):
    value = LABELS[variant]
    codec = ["utf-8", "utf-8-sig", "utf-16", "utf-32", "cp1252"][variant]
    newline = ["\n", "\r\n", "\r", "\n", "\r\n"][variant]
    a, b = [
        ("Received: " + value, "Ref:\t00 42"),
        (" " + value + " ", "  Signed at dispatch"),
        ("[A-0042] " + value, "[-0.00] expiry"),
        (value + "\u00a0inventory", "Final\u00a0receipt"),
        ("Quoted: " + value, ' “Approved” – notated copy'),
        (f'Value <{value}> & "literal"', "Keep <line-break> spelling"),
        (value, "before\rafter\nlast"),
        (value + " / " + value, "Duplicate locations remain distinct"),
        ("Tab stop 1" + newline + "\t" + value, "Tab stop 2"),
        ("Statement " + value + " " + "received and filed " * 275, "Late plain-text receipt"),
    ][feature]
    boundary = "\f" if feature in {2, 7} else newline + " " + newline
    return (a + boundary + b).encode(codec), (
        "Tabular-looking prose", "Indentation and trailing spaces", "Form feed between printed statements",
        "Nonbreaking spaces preserved", "Smart punctuation in local exports", "Markup spelling in plain text",
        "Mixed physical line endings", "Repeated item in plain prose", "Tabs inside an indented paragraph",
        "Long lead record and later prose"
    )[feature], f"Authored plain text, {codec}", projection(item(a, type="paragraph"), item(b, type="paragraph"))


def record(fmt, feature, variant):
    value = LABELS[variant]
    def quoted(value):
        return json.dumps(value, ensure_ascii=False)

    tokens = [
        [('côte/~', quoted(value)), ('côte/~', 'null')],
        [('balance', f'-{variant + 1}0.000e+008'), ('previous', '-0.000'), ('printed', quoted(value))],
        [('owner', f'{{"id": {quoted(value)}, "id": "00042"}}'), ('later', 'true')],
        [('tree', f'[[], {{"ref": {quoted(value)}}}, null, false]'), ('ending', '{}')],
        [('quoted', quoted(r'C:\registers\new')), ('decoded', quoted(value + "\t\u2028end"))],
        [('A', quoted('{"looks":"structured"}')), ('B', f'{{"looks": {quoted(value)}}}')],
        [('receipt\r\nid', quoted(value)), ('part/2~', '"00042"')],
        [('empty', '""'), ('zero', '0'), ('ref', quoted(value))],
        [('long', '9' * (130 + variant)), ('fixed', quoted(value))],
        [('ordered', quoted(value)), ('last', '[1, 2, 3]')],
    ][feature]
    labels, extra = [], {}
    codec = ["utf-8", "utf-16", "utf-32", "utf-8-sig", "utf-8"][variant]
    if fmt == "JSONL":
        lines = ["{" + quoted(k) + ": " + token + "}" for k, token in tokens]
        if feature == 3:
            lines = [tokens[0][1], "", "0", tokens[1][1]]
        if feature == 7:
            lines = [entry[1] for entry in tokens]
        if feature == 9:
            lines.insert(1, '{"unfinished":')
            extra = {"status": "partial", "warning": "Skipped invalid JSON on source line 2."}
        labels = [item(line, type="record", line=i) for i, line in enumerate(lines, 1)
                  if line and line != '{"unfinished":']
        raw = ("\r\n" if variant % 2 else "\r").join(lines)
    elif feature in {3, 7}:
        raw = "[" + ",".join(token for _, token in tokens) + "]"
        labels = [item(f"{index}: {token}", type="record", pointer="/" + str(index))
                  for index, (_, token) in enumerate(tokens)]
    else:
        raw = "{" + ",\n".join(quoted(key) + ":" + token for key, token in tokens) + "}"
        labels = [item(f"{key}: {token}", type="record", pointer="/" + key.replace("~", "~0").replace("/", "~1"))
                  for key, token in tokens]
    return raw.encode(codec), ("Repeated key occurrences", "Exponent and scale as recorded", "Nested duplicate keys",
        "Mixed array values", "Escapes distinct from decoded record values", "Embedded serialized record",
        "Control characters and slash in names", "Scalar values and empty strings", "Precision of long identifiers",
        "Interrupted stream or ordered terminal member")[feature], f"Authored {fmt} source, {codec}", {
        **projection(*labels), **extra}


def xml(fmt, feature, variant):
    value = LABELS[variant]
    literal = escape(value)
    children = [
        (f'<a d:id="0042" xmlns:d="urn:registry">{literal}</a><a id="0042">{END}</a>',
         [item(value, attributes={"{urn:registry}id": "0042"}), item(END, attributes={"id": "0042"})]),
        (f'<a>Begin<b>{literal}</b> after <c/> end</a>',
         [item("Begin", tag="a"), item(value, tag="b"), item(" after ", xml_content="tail"),
          item("", tag="c"), item(" end", xml_content="tail")]),
        (f'<a xml:space="preserve">\t\n<b>{literal}</b>\n </a>',
         [item("\t\n", tag="a"), item(value, tag="b"), item("\n ", xml_content="tail")]),
        (f'<a><![CDATA[ref <{value}>]]></a><!-- draft --><b>&amp; cleared</b>',
         [item(f"ref <{value}>", tag="a"), item("& cleared", tag="b")]),
        (f'<a xmlns="urn:east">{literal}</a><a xmlns="urn:west">{literal}</a>',
         [item(value, xml_path="/schedule[1]/{urn:east}a[1]"), item(value, xml_path="/schedule[1]/{urn:west}a[1]")]),
        (f'<a confirm="false" value=""/><a>{literal}</a><a/>',
         [item('{"confirm": "false", "value": ""}', xml_content="attributes"), item(value, xml_content="text"),
          item("", xml_content="empty")]),
        (f'<?review draft-only?><a>{literal}<?audit discarded?> approved</a><b>&#48;042</b>',
         [item(value + " approved", tag="a"), item("0042", tag="b")]),
        (f'<a><a><a>{literal}</a></a></a><a>{END}</a>',
         [item(value, xml_path="/schedule[1]/a[1]/a[1]/a[1]"), item(END, xml_path="/schedule[1]/a[2]")]),
        (f'<a value="one&#xD;two" /><b>{literal}&#xA;confirmed</b>',
         [item('{"value": "one\\rtwo"}', attributes={"value": "one\rtwo"}), item(value + "\nconfirmed", tag="b")]),
        (f'<a>Receiver {literal}<b xml:space="preserve"> </b> cleared&nbsp;</a>'.replace("&nbsp;", "&#160;"),
         [item("Receiver " + value, tag="a"), item(" ", tag="b"), item(" cleared\u00a0", xml_content="tail")]),
    ]
    raw, labels = children[feature]
    source = "<schedule>" + raw + "</schedule>"
    assert ET.fromstring(source).tag == "schedule"
    return source.encode(["utf-8", "utf-16", "utf-32", "utf-8-sig", "utf-8"][variant]), (
        "Qualified and unqualified attributes", "Mixed content after child elements",
        "Whitespace inherited into descendant boundaries", "CDATA and escaped text", "Local names in multiple namespaces",
        "Attribute-only, text and empty siblings", "Processing instruction between text runs", "Repeated nested path component",
        "Attribute character references", "Significant whitespace before mixed tail text"
    )[feature], "Authored XML with independent tree read", projection(*labels)


def markup(fmt, feature, variant):
    value = LABELS[variant]
    safe = escape(value)
    href = "#registered"
    tick = chr(96)
    marked = []
    absent = []
    if fmt == "HTML":
        cases = [
            (f'<dl><dt>Shipment</dt><dd>{safe}</dd><dd>{END}</dd></dl>',
             [fact("Shipment: " + value, label="Shipment"), fact("Shipment: " + END, label="Shipment")]),
            (f'<p>Label <a href="{href}"><b>{safe}</b></a> confirmed.</p>', [fact(f"Label {value} confirmed.")]),
            (f'<ol><li>{safe}<ul><li>Checked by dispatch</li></ul>{END}</li></ol>',
             [fact(value, list_level=0), fact("Checked by dispatch", list_level=1), fact(END, type="list_continuation")]),
            (f'<table><caption>{safe}</caption><tr><th colspan="2">Status</th></tr><tr><td>Lot</td><td>0042</td></tr></table>',
             [fact(value, type="caption"), fact(rows=[["Status"], ["Lot", "0042"]],
              cell_structure=[{"row": 0, "column": 0, "header": True, "colspan": 2}])]),
            (f'<p>{safe} <img alt="Registry stamp" src="stamp.png"> received</p>', [fact(value + " Registry stamp received")]),
            (f'<p hidden><span>Draft-only location</span></p><section><p>{safe}</p></section>', [fact(value)]),
            (f'<pre><code>{safe}\n  0042 &lt; 0037</code></pre>', [fact(value + "\n  0042 < 0037", type="code")]),
            (f'<p>Route <sup>2</sup> / {safe}</p>', [fact("Route 2 / " + value)]),
            (f'<table><tr><td>Current<br>{safe}</td><td><strong>Accepted</strong></td></tr></table>',
             [fact(rows=[["Current\n" + value, "Accepted"]])]),
            (f'<blockquote><p>{safe}</p></blockquote><p>{END}</p>', [fact(value, quote_depth=1), fact(END)]),
        ]
        raw, facts = cases[feature]
        raw = "<!doctype html><html><head><title>Unprinted registry title</title></head><body>" + raw + "</body></html>"
        if feature == 1:
            marked = [{"text": value, "marks": ["bold"], "href": href}]
        if feature == 7:
            marked = [{"text": "2", "marks": ["superscript"]}]
        absent = ["Unprinted registry title", "Draft-only location"]
    else:
        cases = [
            (f'---\ntitle: Draft-only location\nowner: regional\n---\n\n# {value}\n\n{END}',
             [fact("title: Draft-only location\nowner: regional"), fact(value, type="heading"), fact(END)]),
            (f'Keep **[{value}]({href})** filed.\n\n{END}', [fact(f"Keep {value} filed."), fact(END)]),
            (f'1. {value}\n   - Verified at depot\n\n   {END}',
             [fact(value, list_level=0), fact("Verified at depot", list_level=1), fact(END, type="list_continuation")]),
            (f'| Check | Value |\n| --- | --- |\n| Printed | {value} |\n| Verified | 0042 |',
             [fact(rows=[["Check", "Value"], ["Printed", value], ["Verified", "0042"]])]),
            (f'{value} ![Registry stamp](stamp.png) received', [fact(value + " Registry stamp received")]),
            (f'<!-- Draft-only location -->\n\n## {value}\n\n{END}', [fact(value, type="heading"), fact(END)]),
            (f'~~~~text\n{value}\n  0042 < 0037\n~~~~', [fact(value + "\n  0042 < 0037\n", type="code")]),
            (f'Using {tick}{value}{tick} and ~~old reference~~.\n\n{END}', [fact(f"Using {value} and old reference."), fact(END)]),
            (f'{value}  \n{END}', [fact(value + "\n" + END)]),
            (f'> {value}\n>\n>> Signed at depot\n\n{END}', [fact(value, quote_depth=1), fact("Signed at depot", quote_depth=2), fact(END)]),
        ]
        raw, facts = cases[feature]
        absent = ["Draft-only location"] if feature != 0 else []
        if feature == 1:
            marked = [{"text": value, "marks": ["bold"], "href": href}]
        if feature == 7:
            marked = [{"text": value, "marks": ["code"]}, {"text": "old reference", "marks": ["strikethrough"]}]
    return raw.encode(), ("Shared definition term" if fmt == "HTML" else "Front matter separate from prose",
        "Marked links", "Nested list continuation",
        "Reading order and intact values in a table", "Embedded image alternative", "Unpublished text exclusion",
        "Literal indentation and entities in a code block", "Inline semantic runs", "Authored line breaks",
        "Imported quotation and following text")[feature], f"Authored {fmt} markup", {
        "facts": facts, "marked_runs": marked, "absent": absent, "shared": [value]}


def outline(fmt, feature, variant):
    value = LABELS[variant]
    if fmt == "ORG":
        records = [
            (f'* {value}\n:PROPERTIES:\n:CUSTOM_ID: release-{variant}\n:END:\n\n{END}', [fact(value, anchor=f"release-{variant}"), fact(END)]),
            (f'* {value}\nSCHEDULED: <2026-06-12 Fri>\n\n{END}',
             [fact(value, type="heading"), fact("SCHEDULED: <2026-06-12 Fri>"), fact(END)]),
            (f'* Registry\n- {value}\n  - Subordinate receipt\n\n{END}', [fact(value, list_level=0), fact("Subordinate receipt", list_level=1), fact(END)]),
            (f'| Ledger | Receipt |\n|--------+---------|\n| {value} | 0042 |', [fact(rows=[["Ledger", "Receipt"], [value, "0042"]])]),
            (f'#+begin_src text\n{value}\n  0042\n#+end_src\n\n{END}', [fact(value + "\n  0042", contains=True, type="code"), fact(END)]),
            (f'Register ~{value}~ and =000042=.', [fact(f"Register {value} and 000042.")]),
            (f'# Internal draft text\n\n{value}\n\n{END}', [fact(value), fact(END)]),
            (f'#+BEGIN_QUOTE\n{value}\n#+END_QUOTE\n\n{END}', [fact(value, quote_depth=1), fact(END)]),
            (f'{value}\n\n: 0042\n: Verified', [fact(value), fact("0042\nVerified", type="code", contains=True)]),
            (f'#+title: Private ledger header\n* {value}\n** {END}', [fact(value, level=1), fact(END, level=2)]),
        ]
    else:
        ticks = chr(96) * 2
        records = [
            (f'.. note:: {value}\n\n{END}', [fact(value, admonition="note"), fact(END)]),
            (f'.. important:: {value}\n\n{END}', [fact(value, admonition="important"), fact(END)]),
            (f'- {value}\n\n  - Subordinate receipt\n\n{END}', [fact(value, list_level=0), fact("Subordinate receipt", list_level=1), fact(END)]),
            (f'Intake\n    {value}\n\n{END}', [fact("Intake: " + value, label="Intake"), fact(END)]),
            (f'Approval::\n\n    {value}\n      0042\n\n{END}', [fact(value + "\n  0042", contains=True, type="code"), fact(END)]),
            (f'Register {ticks}{value}{ticks} and {ticks}000042{ticks}.', [fact(f"Register {value} and 000042.")]),
            (f'.. Internal draft text\n\n{value}\n\n{END}', [fact(value), fact(END)]),
            (f'    {value}\n\n{END}', [fact(value, quote_depth=1), fact(END)]),
            (f'{value}\n\n.. code-block:: text\n\n    0042\n    Verified', [fact(value), fact("0042\nVerified", type="code", contains=True)]),
            (f'{value}\n=======================\n\n{END}\n----------------------', [fact(value, level=1), fact(END, level=2)]),
        ]
    raw, labels = records[feature]
    return (raw + "\n").encode(), ("Published outline with a markup attribute", "Planning or admonition content",
        "List owner and nesting", "Tabulated or labelled content", "Literal block with indentation",
        "Inline code and leading zeros", "Internal comment excluded", "Quoted content",
        "Fixed-width receipt", "Two-level published outline")[feature], f"Authored {fmt} source", {
        "facts": labels, "absent": ["Internal draft text"], "shared": [value]}


def rtf(fmt, feature, variant):
    value = LABELS[variant]

    def unicode_text(text):
        return "".join(c if c.isascii() else (r"\u" + str(ord(c)) + "?") for c in text)

    native = unicode_text(value)
    story = []
    marks = []
    subject, body, content = [
        ("Unicode label with an ANSI fallback", native, value),
        ("Paragraph and explicit line break", native + r"\line Reviewed", value + "\nReviewed"),
        ("Literal tab between reference fields", native + r"\tab 00042", value + "\t00042"),
        ("Braced direct formatting", r"{\b " + native + r"}\plain  reviewed", value + " reviewed"),
        ("Visible superscript after a source value", native + r"{\super 2}", value + "2"),
        ("Ignored generator destination", r"{\*\generator draft-only;}" + native, value),
        ("Escaped literal braces", r"\{" + native + r"\}", "{" + value + "}"),
        ("Unicode alternate rather than legacy fallback", r"{\upr{fallback-only}{\*\ud " + native + "}}", value),
        ("Native page header from an independent destination", r"{\header Page header " + native + "}" + native, value),
        ("Native footnote destination before a following record", native + r"{\footnote Witness " + native + "}", value),
    ][feature]
    if feature == 3:
        marks = [{"text": value, "marks": ["bold"]}]
    if feature == 4:
        marks = [{"text": "2", "marks": ["superscript"]}]
    if feature == 8:
        story = [fact("Page header " + value, part="header")]
    if feature == 9:
        story = [fact("Witness " + value, part="footnote")]
    source = r"{\rtf1\ansi\uc1 " + body + r"\par " + END + "}"
    return source.encode("ascii"), subject, "Authored RTF destinations and control words", {
        "facts": [fact(content, part="body"), fact(END, part="body")], "story_facts": story,
        "marked_runs": marks, "absent": ["draft-only", "fallback-only"]}


def notebook(fmt, feature, variant):
    value = LABELS[variant]
    output_code = f"sample = {value!r}\n"
    code = {"cell_type": "code", "id": f"reader-{variant}", "execution_count": variant or None,
            "metadata": {}, "source": [output_code], "outputs": []}
    expected = [item(output_code, notebook_cell=1, part="cell_source", language="python")]
    extra = {}
    kind, text, props = [
        ("stream", value + "\nRetry complete\n", {"name": "stdout"}),
        ("stream", value + "\rRetried\n", {"name": "stderr"}),
        ("error", value, {"ename": "ValueError", "evalue": value, "traceback": [value]}),
        ("display_data", value, {"data": {"text/html": f"<h2>{escape(value)}</h2>", "text/plain": "Fallback-only"}}),
        ("display_data", value, {"data": {"text/markdown": f"**{value}**", "text/plain": "Fallback-only"}}),
        ("display_data", value, {"data": {"text/html": "<span></span>", "text/plain": [value]}}),
        ("execute_result", json.dumps({"posted": value}, ensure_ascii=False), {
            "data": {"application/json": {"posted": value}}, "execution_count": variant}),
        ("display_data", value, {"data": {"text/latex": [value]}}),
        ("display_data", value, {"data": {"application/javascript": [value]}}),
        ("stream", value + "\n", {"name": "stdout"}),
    ][feature]
    if feature == 9:
        code["outputs"].append({"output_type": "stream", "name": "stderr", "text": 42})
        extra = {"status": "partial", "warning": "Malformed saved output"}
    if kind == "stream":
        props["text"] = text.splitlines(keepends=True)
    elif kind != "error":
        props["metadata"] = {}
    code["outputs"].append({"output_type": kind, **props})
    expected.append(item(text, notebook_cell=1, part="cell_output", output_index=len(code["outputs"]), output_type=kind))
    cells = [code, {"cell_type": "markdown", "id": "following", "metadata": {}, "source": [f"## {END}\n"]}]
    book = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"language_info": {"name": "python"}}, "cells": cells}
    expected.append(item(END, notebook_cell=2, part="cell_source", type="heading"))
    return json.dumps(book, ensure_ascii=False).encode(), ("Saved stdout fragments", "Progress updates over stderr",
        "Saved traceback source", "HTML display preference", "Markdown display preference", "Empty rich output fallback",
        "Structured saved output", "Saved LaTeX without execution", "Saved JavaScript as text",
        "Following stream survives malformed saved output")[feature], "Authored Jupyter v4 notebook", {
        **projection(*expected), "absent": ["Fallback-only"], **extra}


def eml(fmt, feature, variant):
    value = LABELS[variant]
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = "receiving@example.invalid"
    message["To"] = "stock@example.invalid"
    message["Subject"] = f"Intake {variant + 1} — {value}"
    message.set_content(value, cte=["base64", "quoted-printable", "8bit", "quoted-printable", "base64"][variant])
    labels = [fact("Subject: " + str(message["Subject"]), contains=True, type="message_headers")]
    labels.append(fact(value, type="paragraph"))
    excluded, extra = [], {}
    if feature == 0:
        message.set_content(f"{value}\n> {END}\n\nValidated at intake.")
        labels += [fact("> " + END, type="quoted_reply"), fact("Validated at intake.", type="paragraph")]
    elif feature == 1:
        message.add_alternative(f"<p><b>{escape(value)}</b></p><p>{END}</p>", subtype="html")
        labels.append(fact(END))
        extra["marked_runs"] = [{"text": value, "marks": ["bold"]}]
    elif feature == 2:
        message.add_alternative("<p>Fallback only</p>", subtype="html")
        excluded.append("Fallback only")
    elif feature == 3:
        name = f"journée {variant + 1} rev 001.txt"
        message.add_attachment(END.encode(), maintype="application", subtype="octet-stream", filename=name)
        labels.append(fact(END, source_path=[name]))
    elif feature == 4:
        attached = EmailMessage(policy=policy.SMTP)
        attached["Subject"] = "Original signed release"
        attached.set_content(END)
        message.add_attachment(attached, filename="original-release.eml")
        labels.append(fact(END, source_path=["original-release.eml"]))
    elif feature == 5:
        message.add_attachment(b"", maintype="application", subtype="octet-stream", filename="removed.txt")
        message.add_attachment(END.encode(), maintype="application", subtype="octet-stream", filename="stored.txt")
        labels.append(fact(END, source_path=["stored.txt"]))
        extra.update(status="partial", warning="removed.txt (empty)")
    elif feature == 6:
        message.set_content(value + "\n\n" + END)
        labels.append(fact(END, type="paragraph"))
    elif feature == 7:
        message.set_content(f"<p>{escape(value)}<br>{END}</p>", subtype="html")
        labels[-1] = fact(value + "\n" + END)
    elif feature == 8:
        message.add_attachment(("Ref,Status\r\n0042," + json.dumps(value, ensure_ascii=False) + "\r\n").encode(),
                               maintype="text", subtype="csv", filename="receipt.csv")
        labels.append(fact(source_path=["receipt.csv"], rows=[["Ref", "Status"], ["0042", value]]))
    else:
        message.add_attachment(("{\"status\":" + json.dumps(value, ensure_ascii=False) + "}").encode(),
                               maintype="application", subtype="json", filename="register.json")
        labels.append(fact("status: " + json.dumps(value, ensure_ascii=False), source_path=["register.json"], pointer="/status"))
    if message.is_multipart():
        message.set_boundary("native-envelope-605")
    return message.as_bytes(), ("Quoted reply and new content", "Rich alternative with formatting", "Plain alternative selection",
        "International attachment name", "Original message as attachment", "Missing attachment recovery",
        "Paragraph divisions in transfer encoding", "HTML-only notice", "Delimited attachment", "Structured JSON attachment"
    )[feature], "Python EmailMessage", {"facts": labels, "absent": excluded, **extra}


def epub(fmt, feature, variant):
    value = LABELS[variant]
    retain = escape(value)
    folder = "publication/chapters"
    first = ["échéance.xhtml", "section 2.xhtml", "章3.xhtml", "amend+edit.xhtml", "notice#15.xhtml"][variant]
    label = [
        item(value, type="heading", level=2),
        item(value, type="paragraph", quote_depth=1),
        item(value, type="caption"),
        item(value + " / " + END),
        item(value, type="list_item", list_level=0),
        item(value, type="code"),
        item(value + " Stamp confirmed"),
        item(value + "\n" + END),
        item(value, type="paragraph"),
        item(value, type="paragraph"),
    ][feature]
    chapter = [
        f"<h2>{retain}</h2>", f"<blockquote><p>{retain}</p></blockquote>",
        f"<figure><figcaption>{retain}</figcaption></figure>",
        f'<p><a href="#witness">{retain}</a> / {END}</p>',
        f"<ol><li>{retain}</li></ol>", f"<pre>{retain}</pre>",
        f'<p>{retain} <img alt="Stamp confirmed" src="stamp.png"/></p>', f"<p>{retain}<br/>{END}</p>",
        f"<p>{retain}</p><p hidden='hidden'>Draft-only chapter section</p>", f"<p>{retain}</p>",
    ][feature]
    nav = "unguided.xhtml"
    manifest = [(first, "first"), ("after.xhtml", "later"), (nav, "unused")]
    spine = ['<itemref idref="first"/>', '<itemref idref="later"/>']
    if feature == 9:
        spine.insert(1, '<itemref idref="first" linear="no"/>')
    items = "".join(f'<item id="{ident}" href="{quote(name)}" media-type="application/xhtml+xml"/>'
                    for name, ident in manifest)
    book = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:local:ledger</dc:identifier>'
            '<dc:title>Receipt journal</dc:title><dc:language>en</dc:language></metadata>'
            f'<manifest>{items}</manifest><spine>{"".join(spine)}</spine></package>')
    container = ('<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles>'
                 f'<rootfile full-path="{folder}/index.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    def xhtml(content):
        return f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Receipt</title></head><body>{content}</body></html>'
    data = archive([
        ("mimetype", b"application/epub+zip", ZIP_STORED),
        ("META-INF/container.xml", container.encode(), ZIP_DEFLATED),
        (f"{folder}/index.opf", book.encode(), ZIP_DEFLATED),
        (f"{folder}/after.xhtml", xhtml("<p>After the visible spine entry</p>").encode(), ZIP_DEFLATED),
        (f"{folder}/{nav}", xhtml("<p>Draft excluded from the spine</p>").encode(), ZIP_DEFLATED),
        (f"{folder}/{first}", xhtml(chapter).encode(), ZIP_DEFLATED),
    ])
    text, fields = label
    labels = [fact(text, part=f"{folder}/{first}", spine_index=1, **fields)]
    if feature == 9:
        labels.append(fact(text, part=f"{folder}/{first}", spine_index=2, **fields))
    labels.append(fact("After the visible spine entry", spine_index=len(spine)))
    return data, ("Heading", "Quoted chapter text", "Figure caption", "Local reference label", "Numbered step", "Literal code",
                  "Image alternative", "Line break", "Hidden section", "Repeated non-linear spine item")[feature] + " in an encoded chapter path", (
        "Authored EPUB package with reversed physical chapter order"), {
        "facts": labels, "absent": ["Draft-only chapter section", "Draft excluded from the spine"], "shared": [value]}


def zip_fixture(fmt, feature, variant):
    from wave_605 import zip_bytes

    value = LABELS[variant]
    member = f"issued/lot {variant + 1:02d} détail.txt"
    leaf_data = value.encode()
    plan = [
        (member, leaf_data, ZIP_STORED),
        ("draft/" + member.rsplit("/", 1)[-1], END.encode(), ZIP_DEFLATED),
    ]
    owner, warning = [member], ""
    fields = {}
    if feature == 1:
        plan.insert(0, ("empty folder/", b"", ZIP_STORED))
    elif feature == 2:
        plan[0] = ("submitted.zip", zip_bytes((member, leaf_data)), ZIP_DEFLATED)
        owner = ["submitted.zip", member]
    elif feature == 3:
        plan.insert(1, ("withdrawn.txt", b"", ZIP_STORED))
        warning = "withdrawn.txt (empty)"
    elif feature == 4:
        plan.reverse()
    elif feature == 5:
        from wave_405 import email_bytes
        name = member.rsplit("/", 1)[-1]
        plan[0] = ("mail.eml", email_bytes(name, leaf_data), ZIP_DEFLATED)
        owner = ["mail.eml", name]
    elif feature == 6:
        plan[0] = ("state.jsonl", (json.dumps(value, ensure_ascii=False) + "\n").encode(), ZIP_DEFLATED)
        owner, value, fields = ["state.jsonl"], json.dumps(value, ensure_ascii=False), {"line": 1}
    elif feature == 7:
        plan[0] = ("state.xml", f"<status id='0042'>{escape(value)}</status>".encode(), ZIP_DEFLATED)
        owner, fields = ["state.xml"], {"xml_path": "/status[1]", "attributes": {"id": "0042"}}
    elif feature == 8:
        plan[0] = ("issued/" + member.rsplit("/", 1)[-1].upper(), leaf_data, ZIP_DEFLATED)
        owner = [plan[0][0]]
    elif feature == 9:
        plan.insert(0, ("prior.txt", b"Previous review", ZIP_DEFLATED))
    data = archive(plan, streamed=feature == 9)
    with ZipFile(BytesIO(data)) as decoded:
        assert decoded.namelist() == [name for name, _, _ in plan]
    labels = [fact(value, source_path=owner, **fields), fact(END, source_path=["draft/" + member.rsplit("/", 1)[-1]])]
    if feature == 4:
        labels.reverse()
    if feature == 9:
        labels.insert(0, fact("Previous review", source_path=["prior.txt"]))
    extra = {"status": "partial", "warning": warning} if warning else {}
    return data, ("Stored and deflated members in same archive", "Directory-only entry excluded", "Nested submitted archive",
        "An unavailable middle member", "Order from the central directory", "Attached email document",
        "JSON Lines type under nested owner", "XML property retained in member", "Uppercase suffix under an international path",
        "Streamed ZIP data descriptors")[feature], "Python ZIP writer and independent directory read", {"facts": labels, **extra}


BUILDERS = {"CSV": delimited, "TSV": delimited, "TXT": plain, "JSON": record, "JSONL": record, "XML": xml,
            "HTML": markup, "MD": markup, "ORG": outline, "RST": outline, "RTF": rtf, "IPYNB": notebook,
            "EML": eml, "EPUB": epub, "ZIP": zip_fixture}
