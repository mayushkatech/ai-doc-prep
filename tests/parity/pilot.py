"""Public-API pilot inputs with independent assertions about their source documents."""

from datetime import datetime, timedelta
from email import policy
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from openpyxl import Workbook
from openpyxl.utils.datetime import MAC_EPOCH
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[2]
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
CTYPE = "http://schemas.openxmlformats.org/package/2006/content-types"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def stable_package(data, edits=None):
    """Fix archive timestamps and mutable producer metadata before hashing a fixture."""
    target = BytesIO()
    with ZipFile(BytesIO(data)) as original:
        parts = {name: original.read(name) for name in original.namelist()}
    if edits:
        edits(parts)
    if "docProps/core.xml" in parts:
        # Retain prefixes used by QName-valued attributes such as xsi:type.
        # ElementTree can rename the declaration without rewriting the value.
        from lxml import etree
        root = etree.fromstring(parts["docProps/core.xml"])
        for node in root:
            if node.tag.rsplit("}", 1)[-1] in ("created", "modified"):
                node.text = "2020-01-01T00:00:00Z"
        parts["docProps/core.xml"] = etree.tostring(root)
    with ZipFile(target, "w") as out:
        for name, payload in parts.items():
            out.writestr(
                ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0)),
                payload,
                compress_type=ZIP_DEFLATED,
            )
    return target.getvalue()


def edit_xml(parts, path, action):
    root = ET.fromstring(parts[path])
    action(root)
    ET.register_namespace("", root.tag[1:].split("}")[0])
    parts[path] = ET.tostring(root, encoding="utf-8")


def shared_strings(parts):
    def replace(cellroot):
        cell = cellroot.find(".//{*}c[@r='B1']")
        cell.clear()
        cell.attrib.update(r="B1", t="s")
        ET.SubElement(cell, f"{{{MAIN}}}v").text = "0"

    edit_xml(parts, "xl/worksheets/sheet1.xml", replace)
    edit_xml(
        parts,
        "[Content_Types].xml",
        lambda r: ET.SubElement(
            r,
            f"{{{CTYPE}}}Override",
            {
                "PartName": "/xl/sharedStrings.xml",
                "ContentType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml",
            },
        ),
    )
    edit_xml(
        parts,
        "xl/_rels/workbook.xml.rels",
        lambda r: ET.SubElement(
            r,
            f"{{{PKG}}}Relationship",
            {
                "Id": "rIdStrings",
                "Type": OFFICE + "/sharedStrings",
                "Target": "sharedStrings.xml",
            },
        ),
    )
    parts["xl/sharedStrings.xml"] = (
        f'<sst xmlns="{MAIN}" count="1" uniqueCount="1"><si><t>Shared</t></si></sst>'.encode()
    )


def workbook_cases(Case):
    cases = []
    for n in [1, 9, 17, 25, 33, 81, 89, 161]:
        wb = Workbook()
        ws = wb.active
        ws.title = "Ledger"
        edits = None
        if n == 1:
            ws.append(["Inline", "Shared"])
            edits = shared_strings
            gold = [["Ledger", "A1", "Inline"], ["Ledger", "B1", "Shared"]]
        elif n in (9, 17):
            ws["A1"] = "=2+5"
            if n == 9:

                def edits(parts):
                    edit_xml(
                        parts,
                        "xl/worksheets/sheet1.xml",
                        lambda r: setattr(r.find(".//{*}v"), "text", "7"),
                    )

            gold = {
                "sheet": "Ledger",
                "cell": "A1",
                "formula": "2+5",
                "cached": "7" if n == 9 else None,
            }
        elif n == 25:
            wb.epoch = MAC_EPOCH
            ws["A1"] = datetime(2020, 2, 29)
            gold = [["Ledger", "A1", "2020-02-29T00:00:00"]]
        elif n == 33:
            ws["A1"] = timedelta(hours=49, minutes=30)
            ws["A1"].number_format = "[h]:mm"
            gold = {"sheet": "Ledger", "cell": "A1", "duration_seconds": 178200}
        elif n == 81:
            ws["A1"], ws["D1"] = "Left", "Right"
            gold = [["Ledger", "A1", "Left"], ["Ledger", "D1", "Right"]]
        elif n == 89:
            ws.append(["Total", 11])
            wb.create_sheet("Other").append(["Total", 29])
            gold = [
                ["Ledger", "A1", "Total"],
                ["Ledger", "B1", "11"],
                ["Other", "A1", "Total"],
                ["Other", "B1", "29"],
            ]
        else:
            ws.append(["000047", 47])
            gold = [["Ledger", "A1", "000047"], ["Ledger", "B1", "47"]]
        out = BytesIO()
        wb.save(out)
        cases.append(
            Case(f"XLSX-{n:03}", stable_package(out.getvalue(), edits), "cells", gold)
        )
    cases.append(
        Case(
            "XLSX-177",
            (ROOT / "tests/fixtures/tika/encrypted.xlsx").read_bytes(),
            "error",
            [422, "encrypted"],
            "failed",
        )
    )
    return cases


def word_element(name, **attrs):
    node = OxmlElement("w:" + name)
    for k, v in attrs.items():
        node.set(qn("w:" + k), v)
    return node


def docx_cases(Case):
    cases = []
    for n in [1, 9, 17, 25, 33, 81, 89, 161, 177]:
        doc = Document()
        edits = None
        status, warning = "complete", ""
        if n == 1:
            p = doc.add_paragraph()
            for i, (kind, text) in enumerate([("del", "Obsolete"), ("ins", "Current")]):
                wrapper = word_element(kind, id=str(i + 1), author="Editor")
                run = word_element("r")
                leaf = word_element("delText" if i == 0 else "t")
                leaf.text = text
                run.append(leaf)
                wrapper.append(run)
                p._p.append(wrapper)
            gold = {
                "texts": ["ObsoleteCurrent"],
                "marks": {"Obsolete": "deletion", "Current": "insertion"},
            }
        elif n == 9:
            cell = doc.add_table(rows=1, cols=1).cell(0, 0)
            cell.text = "Before"
            inner = cell.add_table(1, 1)
            inner.cell(0, 0).text = "Inside"
            ctrl, content = word_element("sdt"), word_element("sdtContent")
            inner._tbl.addprevious(ctrl)
            ctrl.append(content)
            content.append(inner._tbl)
            cell.paragraphs[-1].text = "After"
            gold = {"texts": ["Before", "Inside", "After"], "depths": [0, 1, 0]}
        elif n == 17:
            section = doc.sections[0]
            section.different_first_page_header_footer = True
            section.first_page_header.paragraphs[0].text = "First banner"
            section.header.paragraphs[0].text = "Default banner"
            doc.add_paragraph("Page one")
            doc.add_page_break()
            doc.add_paragraph("Page two")
            gold = {"headers": {"First banner": "first", "Default banner": "default"}}
        elif n == 25:
            first = doc.add_paragraph().add_run("Starts here")
            last = doc.add_paragraph().add_run("Ends here")
            comment = doc.add_comment(
                runs=[first, last], text="Check passage", author="Editor", initials="E"
            )
            comment._element.set(qn("w:date"), "2020-01-01T00:00:00Z")
            gold = {
                "comment": {
                    "id": "0",
                    "texts": ["Starts here", "Ends here"],
                    "body": "Check passage",
                }
            }
        elif n == 33:
            style = doc.styles["Normal"]
            style.font.bold = True
            p = doc.add_paragraph()
            p.add_run("Bold")
            p.add_run("Plain").bold = False
            gold = {"texts": ["BoldPlain"], "marks": {"Bold": "bold", "Plain": "!bold"}}
        elif n == 81:
            for level, text in [
                (1, "Book"),
                (2, "North"),
                (3, "Summary"),
                (2, "South"),
                (3, "Summary"),
            ]:
                doc.add_heading(text, level)
            gold = {
                "headings": [
                    [1, "Book"],
                    [2, "North"],
                    [3, "Summary"],
                    [2, "South"],
                    [3, "Summary"],
                ]
            }
        elif n == 89:
            for i, heading in enumerate(["North", "South"]):
                doc.add_heading(heading, 1)
                num = doc.part.numbering_part.element.add_num(7)
                num.add_lvlOverride(0).add_startOverride(1)
                for text in ["First", "Second"]:
                    p = doc.add_paragraph(text)
                    props = p._p.get_or_add_pPr().get_or_add_numPr()
                    props.get_or_add_numId().val = num.numId
                    props.get_or_add_ilvl().val = 0
            gold = {
                "lists": [
                    ["heading", "North"],
                    ["list_item", "First"],
                    ["list_item", "Second"],
                    ["heading", "South"],
                    ["list_item", "First"],
                    ["list_item", "Second"],
                ]
            }
        elif n == 161:
            doc.add_paragraph("Account 000047 beside 47")
            gold = {"texts": ["Account 000047 beside 47"]}
        else:
            doc.add_paragraph("Before")
            node = word_element("altChunk")
            node.set(qn("r:id"), "rMissing")
            doc.add_paragraph("After")._p.addprevious(node)

            def edits(parts):
                edit_xml(
                    parts,
                    "word/_rels/document.xml.rels",
                    lambda r: ET.SubElement(
                        r,
                        f"{{{PKG}}}Relationship",
                        {
                            "Id": "rMissing",
                            "Type": OFFICE + "/aFChunk",
                            "Target": "absent.html",
                        },
                    ),
                )

            status, warning = "partial", "absent.html"
            gold = {"texts": ["Before", "After"]}
        out = BytesIO()
        doc.save(out)
        cases.append(
            Case(
                f"DOCX-{n:03}",
                stable_package(out.getvalue(), edits),
                "word",
                gold,
                status,
                warning,
            )
        )
    return cases


def mail_cases(Case):
    cases = []
    for n in [1, 9, 17, 25, 33, 81, 89, 161, 177]:
        m = EmailMessage(policy=policy.SMTP)
        subject = "Re: Re: Budget" if n == 177 else "Pilot topic"
        m["Subject"] = subject
        m["From"] = "Author <sender@example.org>"
        m["To"] = (
            "Lee <one@example.org>, Lee <two@example.org>"
            if n == 89
            else "recv@example.org"
        )
        body = "Account 000047 beside 47" if n == 161 else "Visible passage"
        m.set_content(body)
        gold = {"subject": subject, "body": body}
        if n == 9:
            m.add_alternative("<p>Visible <b>passage</b></p>", subtype="html")
            m.set_boundary("alternative-pilot")
        elif n == 25:
            m.add_attachment(
                b"Attachment payload",
                maintype="application",
                subtype="octet-stream",
                filename="label.txt",
            )
            m.set_boundary("attachment-pilot")
            gold["attachment"] = ["label.txt", "Attachment payload"]
        elif n == 33:
            img = Image.new("RGB", (500, 100), "white")
            ImageDraw.Draw(img).text(
                (10, 10),
                "Inline label",
                font=ImageFont.truetype("arial.ttf", 48),
                fill="black",
            )
            out = BytesIO()
            img.save(out, format="PNG")
            m.set_content('<p>Visible passage</p><img src="cid:panel">', subtype="html")
            m.add_related(
                out.getvalue(),
                maintype="image",
                subtype="png",
                cid="<panel>",
                filename="panel.png",
                disposition="inline",
            )
            m.set_boundary("related-pilot")
            gold["attachment"] = ["panel.png", "Inline label"]
        elif n == 89:
            gold["recipients"] = ["one@example.org", "two@example.org"]
        raw = m.as_bytes()
        if n == 1:
            raw = raw.replace(
                b"Subject: Pilot topic",
                b"Subject: =?UTF-8?Q?Budget_?=\r\n =?UTF-8?Q?review?=",
            )
            gold["subject"] = "Budget review"
        elif n == 17:
            raw = raw.replace(b"7bit", b"quoted-printable").replace(
                b"Visible passage", b"Visi=\r\nble passage"
            )
        elif n == 25:
            raw = raw.replace(
                b"QXR0YWNobWVudCBwYXlsb2Fk", b"QXR0\r\nYWNobWVu\r\ndCBwYXlsb2Fk"
            )
        cases.append(Case(f"EML-{n:03}", raw, "mail", gold))
    return cases


def pdf_cases(Case):
    cases = []
    for n in [1, 17, 25, 33, 81, 89, 161, 177]:
        out = BytesIO()
        opts = {"encrypt": StandardEncryption("pilot-password")} if n == 177 else {}
        c = Canvas(out, pagesize=(400, 500), invariant=1, **opts)
        c.setFont("Helvetica", 18)
        if n == 1:
            image = Image.new("RGB", (520, 90), "white")
            ImageDraw.Draw(image).text(
                (0, 0),
                "Invoice 32",
                font=ImageFont.truetype("arial.ttf", 48),
                fill="black",
            )
            c.drawImage(ImageReader(image), 40, 400, width=195, height=34)
            t = c.beginText(40, 417)
            t.setTextRenderMode(3)
            t.textOut("Invoice 32")
            c.drawText(t)
            gold = {"pages": [[1, "Invoice 32"]]}
        elif n == 17:
            c.setPageRotation(90)
            c.setCropBox((20, 30, 460, 370))
            c.saveState()
            c.translate(130, 100)
            c.rotate(90)
            c.drawString(0, 0, "Rotated 59")
            c.restoreState()
            # PDF /Rotate 90 maps source (x,y) into displayed (y,x).
            # Full rotated media coordinates as used by AIDocPrep's PDF boxes.
            # Independent rendered ink bounds at 2x are (143,194,315,221).
            # Undo the crop offset (+30,+20) to express them on the rotated media.
            gold = {"pages": [[1, "Rotated 59"]], "region": [101.5, 117, 187.5, 130.5]}
        elif n in (25, 89):
            matrices = [[["Item", "Unit", "Amount"], ["A", "", "12"]]]
            if n == 25:
                matrices.append([["Item", "Unit", "Amount"], ["B", "kg", "29"]])
            for matrix in matrices:
                for i in range(4):
                    c.line(40 + 100 * i, 350, 40 + 100 * i, 430)
                for i in range(3):
                    c.line(40, 350 + 40 * i, 340, 350 + 40 * i)
                for ri, row in enumerate(matrix):
                    for ci, value in enumerate(row):
                        c.drawString(46 + ci * 100, 405 - ri * 40, value)
                c.showPage()
            gold = {"tables": matrices}
        elif n == 33:
            t = c.beginText(40, 420)
            t.setFont("Helvetica", 18)
            t.setCharSpace(-0.2)
            for ch in "Kerning 92":
                t.textOut(ch)
            c.drawText(t)
            gold = {"pages": [[1, "Kerning 92"]]}
        elif n == 81:
            for x, y, s in [
                (100, 440, "Annual overview"),
                (38, 380, "Left first"),
                (38, 340, "Left last"),
                (240, 380, "Right first"),
                (240, 340, "Right last"),
            ]:
                c.drawString(x, y, s)
            gold = {
                "pages": [
                    [1, v]
                    for v in (
                        "Annual overview",
                        "Left first",
                        "Left last",
                        "Right first",
                        "Right last",
                    )
                ]
            }
        elif n == 161:
            c.drawString(40, 420, "Account 000047 beside 47")
            gold = {"pages": [[1, "Account 000047 beside 47"]]}
        else:
            c.drawString(40, 420, "Protected 17")
            gold = [422, "encrypted"]
        c.save()
        cases.append(
            Case(
                f"PDF-{n:03}",
                out.getvalue(),
                "error" if n == 177 else "pdf",
                gold,
                "failed" if n == 177 else "complete",
            )
        )
    return cases
