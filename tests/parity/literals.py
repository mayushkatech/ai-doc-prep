"""Independently labelled passages for the literal-fidelity tracks."""

import csv
import json
import re
import unicodedata
from dataclasses import replace
from email import policy
from email.message import EmailMessage
from html import escape
from io import BytesIO, StringIO
from zipfile import ZIP_STORED

from docx import Document
from fixtures import Case, PairedCase, archive
from odf import draw, opendocument, table, text
from openpyxl import Workbook
from pilot import stable_package
from pptx import Presentation
from pptx.util import Inches

FORMATS = ["TXT", "MD", "HTML", "XML", "JSON", "JSONL", "IPYNB", "EML", "DOCX", "XLSX", "PPTX", "ODT", "ODP", "ODS", "RTF", "ZIP", "CSV", "TSV"]
FIELDS = {
    161: [("Account", "000047"), ("Comparison", "47")],
    162: [("Debit", "−12.50"), ("Credit", "+12.50")],
    163: [("DD/MM/YY", "03/04/05")],
    164: [("ASCII", "A-B"), ("Range", "A–B")],
    165: [("Night shift", "23:59–00:01")],
    166: [("City", "மதுரை"), ("Transliteration", "Madurai")],
    167: [("District", "क्षेत्र"), ("Code", "A047")],
    168: [("Summary", "English report"), ("Arabic", "تقرير 047")],
    169: [("Accented", "Cafe\u0301"), ("Plain", "Cafe")],
    170: [("Typed", "1/2"), ("Printed", "½")],
    171: [("Languages", "C++ / C#")],
    172: [("Price", "₹1,234.50")],
    173: [("Code", "AB-\n01")],
    174: [("Equation", "2 < 3 & 5 > 4")],
    175: [("Low dose", "0.5 mg"), ("High dose", "5 mg")],
    176: [("Fees", "7"), ("Fees", "11"), ("Fees", "19")],
}


def odf_file(fmt, fields, lines):
    constructors = {"ODT": opendocument.OpenDocumentText,
                    "ODS": opendocument.OpenDocumentSpreadsheet,
                    "ODP": opendocument.OpenDocumentPresentation}
    doc = constructors[fmt]()
    def paragraph(value):
        p = text.P()
        for i, line in enumerate(value.split("\n")):
            if i:
                p.addElement(text.LineBreak())
            p.addText(line)
        return p
    if fmt == "ODS":
        grid = table.Table(name="Ledger")
        doc.spreadsheet.addElement(grid)
        for values in fields:
            row = table.TableRow()
            grid.addElement(row)
            for value in values:
                cell = table.TableCell(valuetype="string")
                row.addElement(cell)
                cell.addElement(paragraph(value))
    elif fmt == "ODP":
        page = draw.Page(name="Ledger", masterpagename="Default")
        doc.presentation.addElement(page)
        frame = draw.Frame(width="20cm", height="14cm", x="1cm", y="1cm")
        page.addElement(frame)
        box = draw.TextBox()
        frame.addElement(box)
        for line in lines:
            box.addElement(paragraph(line))
    else:
        for line in lines:
            doc.text.addElement(paragraph(line))
    out = BytesIO()
    doc.save(out)
    # The ODF mimetype member must be first and stored uncompressed.
    from zipfile import ZipFile
    with ZipFile(BytesIO(out.getvalue())) as z:
        return archive([(name, z.read(name), z.getinfo(name).compress_type) for name in z.namelist()])


def make(fmt, key, fields):
    fields = [list(pair) for pair in fields]
    lines = [f"{label}: {value}" for label, value in fields]
    text_body = "\n\n".join(lines)
    records = [{"label": label, "value": value} for label, value in fields]
    kind, gold = "literal", lines
    out = BytesIO()
    if fmt == "TXT":
        data = text_body.encode()
    elif fmt == "MD":
        data = ("\n\n".join("**" + escape(k) + "**: " + escape(v).replace("\n", "  \n") for k, v in fields)).encode()
    elif fmt == "HTML":
        data = ("<html><head><meta charset='utf-8'></head><body>" + "".join(
            "<p>" + escape(line).replace("\n", "<br/>") + "</p>" for line in lines) + "</body></html>").encode()
    elif fmt == "XML":
        data = ("<ledger>" + "".join("<entry>" + escape(line) + "</entry>" for line in lines) + "</ledger>").encode()
    elif fmt in {"JSON", "JSONL"}:
        kind, gold = "labelled-records", records
        data = (json.dumps(records, ensure_ascii=False) if fmt == "JSON" else
                "\n".join(json.dumps(r, ensure_ascii=False) for r in records)).encode()
    elif fmt == "IPYNB":
        data = json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {},
                           "cells": [{"cell_type": "raw", "metadata": {}, "id": f"entry-{i}", "source": line}
                                     for i, line in enumerate(lines, 1)]}).encode()
    elif fmt == "EML":
        mail = EmailMessage(policy=policy.SMTP)
        mail["From"], mail["To"], mail["Subject"] = "ledger@example.org", "office@example.org", "Ledger"
        mail.set_content(text_body)
        data = mail.as_bytes()
    elif fmt == "DOCX":
        doc = Document()
        for line in lines:
            doc.add_paragraph(line)
        doc.save(out)
        data = stable_package(out.getvalue())
    elif fmt == "PPTX":
        doc = Presentation()
        slide = doc.slides.add_slide(doc.slide_layouts[6])
        for i, line in enumerate(lines):
            if i and i % 8 == 0:
                slide = doc.slides.add_slide(doc.slide_layouts[6])
            box = slide.shapes.add_textbox(Inches(1), Inches(.4 + .72 * (i % 8)), Inches(8), Inches(.7))
            box.text_frame.paragraphs[0].text = line.replace("\n", "\v")
        doc.save(out)
        data = stable_package(out.getvalue())
    elif fmt == "XLSX":
        doc = Workbook()
        sheet = doc.active
        sheet.title = "Ledger"
        for row in fields:
            sheet.append(row)
        doc.save(out)
        data = stable_package(out.getvalue())
        kind, gold = "cells", [["Ledger", f"{col}{i}", val] for i, row in enumerate(fields, 1)
                               for col, val in zip("AB", row)]
    elif fmt in {"ODT", "ODS", "ODP"}:
        data = odf_file(fmt, fields, lines)
        if fmt == "ODS":
            kind, gold = "cells", [["Ledger", f"{col}{i}", val] for i, row in enumerate(fields, 1)
                                   for col, val in zip("AB", row)]
    elif fmt == "RTF":
        def quote(char):
            if char in "{}\\":
                return "\\" + char
            if char == "\n":
                return r"\line "
            n = ord(char)
            return char if n < 128 else r"\u" + str(n if n < 32768 else n-65536) + "?"
        data = (r"{\rtf1\ansi\uc1 " + r"\par ".join("".join(map(quote, line)) for line in lines) + "}").encode("ascii")
    elif fmt == "ZIP":
        entries = [(f"entries/{i:03}.txt", line) for i, line in enumerate(lines, 1)]
        data = archive([(name, line.encode(), ZIP_STORED) for name, line in entries])
        kind, gold = "children", [list(e) for e in entries]
    elif fmt in {"CSV", "TSV"}:
        sio = StringIO(newline="")
        csv.writer(sio, delimiter="," if fmt == "CSV" else "\t").writerows(fields)
        data, kind, gold = sio.getvalue().encode(), "table", fields
    else:
        raise ValueError(fmt)
    return Case(key, data, kind, gold)


def check(case, elements, reference):
    fmt, number = case.id.split("-")
    if case.kind == "labelled-records":
        actual = []
        for i, e in enumerate(elements):
            raw = e["text"]
            if not reference and fmt == "JSON":
                prefix = f"{i}: "
                if e.get("pointer") != f"/{i}" or not raw.startswith(prefix):
                    return {"ordered JSON records and source locations": False}
                raw = raw[len(prefix):]
            if not reference and fmt == "JSONL" and e.get("line") != i + 1:
                return {"ordered JSON records and source locations": False}
            try:
                actual.append(json.loads(raw))
            except ValueError:
                return {"ordered JSON records and source locations": False}
        return {"ordered JSON records and source locations": actual == case.gold}
    body = [e for e in elements if not (fmt == "EML" and e["type"] == "message_headers")]
    def normalize(line):
        line = unicodedata.normalize("NFC", line.replace("\r\n", "\n"))
        if number == "173":
            line = re.sub(r"(?<=AB-)[\n\v ]+(?=01)", "", line)
        return line
    actual = [normalize(e["text"]) for e in body if e.get("text")]
    wanted = [normalize(line) for line in case.gold]
    result = {"ordered labelled passages": actual == wanted}
    if fmt == "IPYNB":
        result["source cell ownership"] = [(e.get("notebook_cell"), e.get("part")) for e in body] == [
            (i, "cell_source") for i in range(1, len(wanted)+1)]
    if fmt in {"PPTX", "ODP"}:
        slides = [e.get("metadata", {}).get("page_number") if reference else e.get("slide") for e in body]
        result["slide ownership"] = slides == [1 + (i // 8 if fmt == "PPTX" else 0) for i in range(len(wanted))]
    if fmt == "XML" and not reference:
        result["node ownership"] = [e.get("xml_path") for e in body] == [f"/ledger[1]/entry[{i}]" for i in range(1, len(wanted)+1)]
    return result


def export_case(key):
    fmt, n = key.split("-")
    filename = "ledger." + fmt.lower()
    if n == "191":
        return PairedCase(key, {label: replace(make(fmt, key, [("Entry", val)]), filename=filename)
                                for label, val in [("first", "North 47"), ("second", "South 58")]})
    rows = [(f"Entry {i:03}", f"Amount {i:03}") for i in range(1, 126)]
    if fmt == "ZIP":
        # The documented member ceiling is 100. Store many paragraphs per member.
        lines = [f"{k}: {v}" for k, v in rows]
        data = archive([("ledger.txt", "\n\n".join(lines).encode(), ZIP_STORED)])
        doc = Case(key, data, "children", [["ledger.txt", line] for line in lines])
    else:
        doc = make(fmt, key, rows)
    return PairedCase(key, {"canonical": replace(doc, filename=filename),
                            "preview": replace(doc, filename=filename, endpoint="convert")})
