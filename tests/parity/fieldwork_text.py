"""Recipes for logs, web content, mail, notebooks and packaged text."""

import json
from zipfile import ZIP_DEFLATED, ZIP_STORED

from fieldwork_track import fact, specimen
from fixtures import archive


def build_text(key, fmt, index):
    if fmt in {"CSV", "TSV"}:
        subject, data, facts, options = delimited(fmt, index)
        producer = "Hand-authored delimited export"
    elif fmt == "EML":
        subject, data, facts, options = mail(index)
        producer = "Hand-authored MIME with Python email encoders"
    elif fmt == "EPUB":
        subject, data, facts, options = epub(key, index)
        producer = "EPUB package writer in markup_track_epub"
    elif fmt == "IPYNB":
        subject, data, facts, options = notebook(index)
        producer = "Hand-authored notebook v4 cells serialized with Python json"
    elif fmt == "ZIP":
        subject, data, facts, options = zip_bundle(index)
        producer = "Python zipfile"
    else:
        subject, data, facts, options = documents(fmt, index)
        producer = "Hand-authored " + fmt
    return specimen(key, subject, data, facts, producer=producer, **options)


def delimited(fmt, index):
    if fmt == "CSV":
        recipes = (
            ("Excel delimiter directive with decimal commas", 'sep=;\r\nName;Total\r\nNorth;12,50\r\n',
             [["Name", "Total"], ["North", "12,50"]], ";", {}),
            ("Tolerated quote padding before an incomplete final record", 'Name,Note\nNorth, "Ready" \nSouth,"unfinished',
             [["Name", "Note"], ["North", "Ready"]], ",", {"status": "partial", "warning": "line 3"}),
            ("Quoted cell carries a literal carriage return", 'City,Note\rNorth,"First\rSecond"\r',
             [["City", "Note"], ["North", "First\rSecond"]], ",", {}),
            ("A directive-shaped value inside quotes", '"sep=;",Note\nSouth,Ordinary\n',
             [["sep=;", "Note"], ["South", "Ordinary"]], ",", {"shared": ["Ordinary"]}),
        )
    else:
        recipes = (
            ("Single-column TSV whose values contain commas", 'Region, label\nNorth, east\nSouth, west\n',
             [["Region, label"], ["North, east"], ["South, west"]], "\t", {}),
            ("Ragged TSV retains comma-bearing values and empty fields", 'Region, label\tValue\tCode\nNorth, east\t47\nSouth, west\t\t58\n',
             [["Region, label", "Value", "Code"], ["North, east", "47"], ["South, west", "", "58"]], "\t", {}),
            ("Unicode spreadsheet export with tabs within quoted cells", 'City\tNote\r\nÉvry\t"stage\tconfirmed"\r\n'.encode("utf-16"),
             [["City", "Note"], ["Évry", "stage\tconfirmed"]], "\t", {}),
            ("Mixed line endings followed by a record without terminator", 'Team\tCount\rWest\t0047\nEast\t0058\r\nSouth\t0000',
             [["Team", "Count"], ["West", "0047"], ["East", "0058"], ["South", "0000"]], "\t", {"shared": ["West", "South"]}),
        )
    subject, data, rows, sep, options = recipes[index]
    return subject, data.encode() if isinstance(data, str) else data, [fact(type="table", rows=rows, delimiter=sep)], options


def mail(index):
    from mail_track_native import entity, filepart, multipart, textpart

    headers = b"From: reports@example.org\r\nTo: desk@example.org\r\nSubject: Field report\r\nMIME-Version: 1.0\r\n"
    if index == 0:
        inner = b"From: shop@example.org\r\nSubject: Landed parcel\r\n" + textpart("Warehouse accepted the parcel.")
        forwarded = filepart("notice.eml", inner, mime="message/rfc822")
        data = multipart("mixed", "shipment", [textpart("Forwarded shipment report."), forwarded, filepart("end.txt", b"Close shipping ticket")])
        return "Base64-encoded attached message followed by a sibling", headers + data, [
            fact(type="message_headers", headers={"From": "shop@example.org", "Subject": "Landed parcel"}, source_path=["notice.eml"]),
            fact("Warehouse accepted the parcel.", source_path=["notice.eml"]),
            fact("Close shipping ticket", source_path=["end.txt"])], {}
    if index == 1:
        alternative = multipart("alternative", "versions", [textpart("Cancel shipment."), textpart("<p><strong>Hold shipment.</strong></p>", "html")])
        data = multipart("mixed", "review", [alternative, filepart("approval.txt", b"Approved by depot")])
        return "Rich alternative with a document attached outside the alternative", headers + data, [
            fact("Hold shipment."), fact("Approved by depot", source_path=["approval.txt"])], {"absent": ["Cancel shipment."]}
    if index == 2:
        data = multipart("mixed", "duplicate", [textpart("Paired ledger exports."), filepart("résumé 47.txt", b"First export"),
                                                  filepart("résumé 47.txt", b"Second export")])
        return "Two Unicode-named attachments with the same name", headers + data, [
            fact("First export", source_path=["résumé 47.txt"]), fact("Second export", source_path=["résumé 47.txt"])], {}
    data = entity(["Content-Type: text/plain; charset=x-warehouse", "Content-Transfer-Encoding: quoted-printable"],
                  b"Price =809 pending.\r\n\r\n> Prior quote expired.\r\n")
    return "Unknown declared charset with recoverable Western-European quote", headers + data, [
        fact("Price €9 pending.", type="paragraph"), fact("> Prior quote expired.", type="quoted_reply")], {"warning": "fallback encoding"}


def epub(key, index):
    from markup_track_epub import book, xhtml

    recipes = (
        ("Percent-encoded Unicode spine path", [("Part 1/Été.xhtml", "<h1>Summer schedule</h1>")],
         [fact("Summer schedule", part="OEBPS/library/Part 1/Été.xhtml", spine_index=1)], {}, {}),
        ("Broken middle chapter retains the original spine indices", [("start.xhtml", "<p>First chapter</p>"),
         ("unavailable.xhtml", None), ("end.xhtml", "<p>Final chapter</p>")],
         [fact("First chapter", spine_index=1), fact("Final chapter", spine_index=3)], {"missing": True}, {}),
        ("Navigation resource outside the reading spine", [("main.xhtml", "<h1>Warehouse handbook</h1>")],
         [fact("Warehouse handbook", type="heading")],
         {"resources": [("nav.xhtml", xhtml("<nav><p>Navigation only</p></nav>"), "application/xhtml+xml", "nav")]},
         {"absent": ["Navigation only"], "shared": ["Warehouse handbook"]}),
        ("Figure description and caption remain distinct", [("route.xhtml", '<figure><img src="route.svg" alt="Delivery route map"/><figcaption>Depot route</figcaption></figure>')],
         [fact("Delivery route map", image_alt=True), fact("Depot route", type="caption")], {}, {}),
    )
    subject, chapters, facts, writer, opts = recipes[index]
    case = book(key, [(path, markup, []) for path, markup in chapters], **writer)
    return subject, case.data, facts, {**opts, "status": case.status, "warning": case.warning}


def notebook(index):
    def code(source, outputs, execution_count=7):
        return {"id": "compute", "cell_type": "code", "metadata": {}, "source": source,
                "execution_count": execution_count, "outputs": outputs}

    def prose(source, kind="markdown", **extra):
        return {"id": "guide", "cell_type": kind, "metadata": {}, "source": source, **extra}

    def display(data):
        return {"output_type": "display_data", "data": data, "metadata": {}}

    recipes = (
        ("Different kernel streams in sequential outputs", [code(["dispatch()\n"], [
            {"output_type": "stream", "name": "stdout", "text": ["Sent ", "47"]},
            {"output_type": "stream", "name": "stderr", "text": "Lookup warning"}])],
         [fact("dispatch()\n", part="cell_source", language="python", cell_id="compute"),
          fact("Sent 47", stream="stdout", output_index=1), fact("Lookup warning", stream="stderr", output_index=2)], {}),
        ("Broken rich representation falls back to a saved text value", [code("result", [display({
            "text/html": [None], "text/plain": "Saved fallback"})]), prose("# Next analysis")],
         [fact("Saved fallback", mime_type="text/plain", notebook_cell=1), fact("Next analysis", notebook_cell=2)],
         {"status": "partial", "warning": "Unreadable text/html"}),
        ("Unexecuted code beside a raw publishing directive", [prose(".. raw:: latex\n\n   \\newpage", "raw"), code("raise SystemExit()", [], None)],
         [fact(".. raw:: latex\n\n   \\newpage", cell_type="raw"), fact("raise SystemExit()", part="cell_source")], {}),
        ("Error without traceback before a later saved result", [code("check_order()", [
            {"output_type": "error", "ename": "ValueError", "evalue": "missing order", "traceback": []},
            {"output_type": "execute_result", "execution_count": 7, "data": {"application/json": {"order": "0047"}}, "metadata": {}}])],
         [fact("ValueError: missing order", output_index=1, error_name="ValueError"),
          fact('{"order": "0047"}', output_index=2, execution_count=7)], {}),
    )
    subject, cells, facts, options = recipes[index]
    payload = {"nbformat": 4, "nbformat_minor": 5, "cells": cells, "metadata": {"language_info": {"name": "python"}}}
    return subject, json.dumps(payload).encode(), facts, options


def zip_bundle(index):
    def packed(entries):
        return archive([(name, value, ZIP_DEFLATED) for name, value in entries])

    if index == 0:
        data = archive([("report.txt", b"Original export", ZIP_STORED), ("report.txt", b"Reissued export", ZIP_STORED)])
        return "Duplicate ZIP directory entries use their own payloads", data, [
            fact("Original export", source_path=["report.txt"]), fact("Reissued export", source_path=["report.txt"])], {}
    if index == 1:
        data = packed([("sub/pack.zip", packed([("report.txt", b"Nested dispatch")])), ("report.txt", b"Outer dispatch")])
        return "Archive member below a directory carries the whole nested chain", data, [
            fact("Nested dispatch", source_path=["sub/pack.zip", "report.txt"]), fact("Outer dispatch", source_path=["report.txt"])], {}
    if index == 2:
        data = packed([("日報/注文.ndjson", b'{"order":"0047"}\ninvalid\n{"order":"0058"}'), ("readme.txt", b"End of bundle")])
        return "Nested Unicode-named record feed recovers after one malformed line", data, [
            fact('{"order":"0047"}', line=1, source_path=["日報/注文.ndjson"]),
            fact('{"order":"0058"}', line=3, source_path=["日報/注文.ndjson"]), fact("End of bundle", source_path=["readme.txt"])], {
                "status": "partial", "warning": "日報/注文.ndjson: Skipped invalid JSON on source line 2"}
    data = packed([("control.csv", b'"Region","Code"\n"South","0047"\n'), ("preview.log", b"Order received\fOrder signed")])
    return "Mixed member types retain format ownership and order", data, [
        fact(rows=[["Region", "Code"], ["South", "0047"]], source_format="csv"),
        fact("Order received", source_format="txt"), fact("Order signed", source_format="txt")], {}


def documents(fmt, index):
    recipes = {
        "TXT": (
            ("Classic Mac blank line separates two paragraphs", "First dispatch\rContinued note\r\rSecond dispatch\r",
             [fact("First dispatch\rContinued note"), fact("Second dispatch")], {}),
            ("UTF-32 big-endian export and printer page separator", b"\0\0\xfe\xff" + "État envoyé\fÉtape suivante".encode("utf-32-be"),
             [fact("État envoyé"), fact("Étape suivante")], {}),
            ("Indented lines and a space-only separator in a change log", "  START\n    Run check\n \t \n  END  \n",
             [fact("  START\n    Run check"), fact("  END  ")], {}),
            ("Punctuation and a soft hyphen in a Windows export", b"Status \x96 in\xadvoyage\r\n\r\nRate \x8012.50",
             [fact("Status – in\xadvoyage"), fact("Rate €12.50")], {}),
        ),
        "JSON": (
            ("Scalar response exported by a JSON endpoint", '"Approved dispatch"\n', [fact('"Approved dispatch"', pointer="")], {}),
            ("Webhook properties with slash and tilde in the same name", '{"/route~2":"east","":"unset"}',
             [fact('/route~2: "east"', pointer="/~1route~02"), fact(': "unset"', pointer="/")], {}),
            ("Duplicate members at two different object depths", '{"entry":{"code":"1","code":"2"},"entry":false}',
             [fact('entry: {"code": "1", "code": "2"}', pointer="/entry"), fact("entry: false", pointer="/entry")], {}),
            ("Numeric JSON carries signed zero and scientific notation", '[-0,1.000e+08,123456789012345678901234567890]',
             [fact("0: -0", pointer="/0"), fact("1: 1.000e+08", pointer="/1"), fact("2: 123456789012345678901234567890", pointer="/2")], {}),
        ),
        "JSONL": (
            ("Unicode line separator inside a single record value", '{"note":"first\u2028second"}\n{"done":true}',
             [fact('{"note":"first\u2028second"}', line=1), fact('{"done":true}', line=2)], {}),
            ("Malformed line after blank input with mixed newline conventions", '\r\n{"ok":1}\rinvalid\n\t\n{"ok":2}',
             [fact('{"ok":1}', line=2), fact('{"ok":2}', line=5)], {"status": "partial", "warning": "source line 3"}),
            ("UTF-16 feed carries scalar values without a terminal newline", 'null\r\nfalse\r\n"café"'.encode("utf-16"),
             [fact("null", line=1), fact("false", line=2), fact('"café"', line=3)], {}),
            ("Nonstandard NaN is skipped without changing the adjacent number token", '{"rate":10.00}\n{"rate":NaN}\n{"rate":-0}',
             [fact('{"rate":10.00}', line=1), fact('{"rate":-0}', line=3)], {"status": "partial", "warning": "source line 2"}),
        ),
        "XML": (
            ("UTF-32 BOM with an explicit XML encoding declaration", '<?xml version="1.0" encoding="UTF-32"?><batch><name>Ålesund</name></batch>'.encode("utf-32"),
             [fact("Ålesund", xml_path="/batch[1]/name[1]")], {}),
            ("Two namespaces assign independent ordinal paths to identical local names", '<batch xmlns:x="urn:east" xmlns:y="urn:west"><x:id>0047</x:id><y:id>0048</y:id><x:id>0049</x:id></batch>',
             [fact("0047", xml_path="/batch[1]/{urn:east}id[1]"), fact("0048", xml_path="/batch[1]/{urn:west}id[1]"),
              fact("0049", xml_path="/batch[1]/{urn:east}id[2]")], {}),
            ("CDATA angle brackets and significant tails in mixed XML", '<memo xml:space="preserve"><![CDATA[  <Hold>]]><id>0047</id> \t </memo>',
             [fact("  <Hold>", xml_content="text"), fact("0047", xml_content="text"), fact(" \t ", xml_content="tail")], {}),
            ("Legal UTF-8 BOM and entity text beside an empty field", b'\xef\xbb\xbf<order id="0"><item>A &amp; B</item><reserve/></order>',
             [fact("A & B", xml_path="/order[1]/item[1]"), fact("", xml_content="empty", xml_path="/order[1]/reserve[1]")], {}),
        ),
        "HTML": (
            ("HTML5 details summary and nested body preserve separate paragraphs", '<!doctype html><details open><summary>Pickup instructions</summary><p>Use door seven.</p></details>',
             [fact("Pickup instructions"), fact("Use door seven.")], {"shared": ["Pickup instructions", "Use door seven."]}),
            ("Browser-hidden subtree alongside visible template placeholders", '<!doctype html><div hidden><p>Hidden draft</p></div><template><p>Template draft</p></template><p>Published notice</p>',
             [fact("Published notice", type="paragraph")], {"absent": ["Hidden draft", "Template draft"], "shared": ["Published notice"]}),
            ("Figure with an image description and caption", '<!doctype html><figure><img alt="Valve diagram" src="valve.png"><figcaption>Turn clockwise</figcaption></figure>',
             [fact("Valve diagram", image_alt=True), fact("Turn clockwise", type="caption")], {"shared": ["Turn clockwise"]}),
            ("Nested ordered list continues after its inner items", '<!doctype html><ol><li>Depot<ul><li>Outer gate</li></ul>Closing time</li></ol>',
             [fact("Depot", list_level=0), fact("Outer gate", list_level=1), fact("Closing time", type="list_continuation")],
             {"shared": ["Depot", "Outer gate", "Closing time"]}),
        ),
        "MD": (
            ("Fenced log containing markup source", '## Deploy log\n\n~~~~text\n# Literal heading\n| This is a log |\n~~~~\n\nDeploy complete.\n',
             [fact("Deploy log", type="heading"), fact("# Literal heading\n| This is a log |\n", type="code"), fact("Deploy complete.")],
             {"shared": ["Deploy log", "Deploy complete."]}),
            ("Escaped pipe keeps a GFM table cell intact", '| Route | Choice |\n| --- | --- |\n| East | A \\| B |\n',
             [fact(rows=[["Route", "Choice"], ["East", "A | B"]])], {}),
            ("Setext section and hard line break inside prose", 'Field notes\n===========\n\nMeet at gate.  \nBring the key.\n',
             [fact("Field notes", type="heading", level=1), fact("Meet at gate.\nBring the key.")], {"shared": ["Field notes", "Bring the key."]}),
            ("Quoted nested lists carry their quote and list depth", '> 1. Crate\n>    - Handle\n\nOutside the quote.\n',
             [fact("Crate", quote_depth=1, list_level=0), fact("Handle", quote_depth=1, list_level=1), fact("Outside the quote.")],
             {"shared": ["Crate", "Handle", "Outside the quote."]}),
        ),
        "ORG": (
            ("Planning with properties and consecutive dated statuses", '* Pickup\nSCHEDULED: <2026-12-05 Sat> DEADLINE: <2026-12-07 Mon>\n:PROPERTIES:\n:CUSTOM_ID: dock-pickup\n:END:\nBring the docket.\n',
             [fact("Pickup", anchor="dock-pickup"), fact("SCHEDULED: <2026-12-05 Sat> DEADLINE: <2026-12-07 Mon>"), fact("Bring the docket.")], {}),
            ("Source example starts with characters that look like Org markup", '* Build recipe\n#+BEGIN_EXAMPLE\n* Keep literal\n| no table |\n#+END_EXAMPLE\n',
             [fact("Build recipe", type="heading"), fact("* Keep literal\n| no table |\n", type="code")], {"shared": ["Build recipe", "Keep literal"]}),
            ("Link label with visible non-ASCII punctuation", '* Dispatch\n[[https://example.org/report][Résumé – édition]]\n',
             [fact("Dispatch", type="heading"), fact("Résumé – édition", runs=[{"text": "Résumé – édition", "href": "https://example.org/report"}])],
             {"shared": ["Dispatch", "Résumé – édition"]}),
            ("Named uncaptioned Org table below a paragraph", '* Rates\nWarehouse tariff.\n\n#+NAME: totals\n| Zone | Rate |\n|------+------|\n| West | 0047 |\n',
             [fact("Warehouse tariff."), fact(rows=[["Zone", "Rate"], ["West", "0047"]])], {}),
        ),
        "RST": (
            ("Named admonition followed by regular prose", 'Release notes\n=============\n\n.. warning::\n\n   Keep the old key.\n\nRestart the service.\n',
             [fact("Release notes", type="heading"), fact("Keep the old key.", admonition="warning"), fact("Restart the service.")],
             {"shared": ["Keep the old key.", "Restart the service."]}),
            ("Literal block with double-colon lead-in", 'Run this command::\n\n    echo --no-cache\n\nAfter the example.\n',
             [fact("Run this command:"), fact("echo --no-cache", type="code", contains=True), fact("After the example.")],
             {"shared": ["Run this command", "After the example."]}),
            ("Grid cell preserves the content of an empty interior column", '+------+-------+-------+\n| West |       | 0047  |\n+------+-------+-------+\n',
             [fact(rows=[["West", "", "0047"]])], {}),
            ("One definition term with two wrapped source lines", 'Depot code\n    Use the local code\n    next to the loading bay.\n',
             [fact("Depot code: Use the local code next to the loading bay.", label="Depot code", type="field")],
             {"shared": ["Depot code", "Use the local code"]}),
        ),
        "RTF": (
            ("Transport-added BOM and whitespace before the RTF signature", b'\xef\xbb\xbf \r\n{\\rtf1\\ansi Field maintenance log.\\par Replacement complete.}',
             [fact("Field maintenance log."), fact("Replacement complete.")], {}),
            ("Windows codepage hex escapes with an inline bold segment", rb'{\rtf1\ansi\ansicpg1252 Price {\b \'80 47}.}',
             [fact("Price € 47.")], {"shared": ["Price", "47"]}),
            ("Unicode fallback bytes skip at the declared character count", rb'{\rtf1\ansi\uc2 By caf\u233??.\par Verify proof.}',
             [fact("By café."), fact("Verify proof.")], {"shared": ["By café.", "Verify proof."]}),
            ("One manual break within a paragraph and one paragraph boundary", rb'{\rtf1\ansi Address 47\line Loading depot\par Next notice}',
             [fact("Address 47\nLoading depot"), fact("Next notice")], {"shared": ["Address 47", "Next notice"]}),
        ),
    }
    subject, data, facts, options = recipes[fmt][index]
    return subject, data.encode() if isinstance(data, str) else data, facts, options
