"""Separately authored holdout source families used by the follow-on waves."""

import json
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
from functools import lru_cache
from html import escape
from io import BytesIO

from fieldwork_track import fact
from wave_405 import zip_bytes


@dataclass(frozen=True)
class Record:
    title: str
    first: str
    last: str
    gap: int
    profile: int


def record(wave, profile):
    families = (
        ("Treasury registry", "Document released to custodian", "Counter copy retained"),
        ("Depot acceptance", "Shelf number 0007", "Signed transfer received"),
        ("Library intake", "Book returns inspected", "Arrival and filing complete"),
        ("Water test register", "Station sample received", "Laboratory seal verified"),
        ("Permit docket", "Application received on paper", "Certified copy issued"),
        ("Archive accession", "First parcel inspected", "Catalogue reference assigned"),
        ("Wholesale dispatch", "Original invoice accounted for", "Receipt matched to docket"),
        ("Court inventory", "Exhibit statement retained", "Recorder confirms closing seal"),
    )
    title, first, last = families[profile]
    wave_tag = ("Prima", "Review", "Archive", "Transfer", "Filed")[wave]
    return Record(f"{title} {wave_tag}", first, last, (1, 4, 7, 9, 11, 18, 29, 31)[profile], profile)


def text_source(fmt, r):
    from next_wave_delimited import encode
    from wave_405_text import item, projection

    codec = ("utf-8", "utf-16", "utf-32", "utf-8-sig")[r.profile % 4]
    facts = [fact(r.title), fact(r.first), fact(r.last)]
    if fmt in {"CSV", "TSV"}:
        sep = (",", ";", "|")[r.profile % 3] if fmt == "CSV" else "\t"
        rows = [["Source", f"Code{sep}literal", "Disposition"], [r.title, "-0007", r.first], [r.last, "0007", ""]]
        if r.profile % 2:
            rows[1][2] += '\nReviewed by "continuity desk"'
        data = encode(rows, sep, "\r\n", codec, fmt == "CSV", True)
        return data, "Independent delimited exporter", {"matrices": [rows], "facts": [fact(delimiter=sep)]}
    if fmt == "TXT":
        separator = ("\n\n", "\r\r", "\r\n\r\n", "\f")[r.profile % 4]
        return separator.join((r.title, r.first, r.last)).encode(codec), "Independent printed text register", {"facts": facts}
    if fmt in {"JSON", "JSONL"}:
        names = ("header~name", "row/accepted", "end packet")
        values = [json.dumps(value, ensure_ascii=False) for value in (r.title, r.first, r.last)]
        if fmt == "JSONL":
            lines = [f'{{"{name}": {value}}}' for name, value in zip(names, values)]
            if r.profile % 2:
                lines.insert(1, "")
            return "\r\n".join(lines).encode(codec), "Independent JSON Lines log", projection(*[
                item(line, type="record", line=i) for i, line in enumerate(lines, 1) if line])
        raw = "{" + ",".join(f'{json.dumps(name)}:{value}' for name, value in zip(names, values)) + "}"
        return raw.encode(codec), "Independent JSON record exporter", projection(*[
            item(f"{name}: {value}", type="record", pointer="/" + name.replace("~", "~0").replace("/", "~1"))
            for name, value in zip(names, values)])
    if fmt == "XML":
        raw = f'<log><title>{r.title}</title><note>{r.first}</note><note state="closed">{r.last}</note></log>'
        return raw.encode("utf-8"), "Independent XML register", {"facts": [
            fact(r.title, xml_path="/log[1]/title[1]"), fact(r.first, xml_path="/log[1]/note[1]"),
            fact(r.last, xml_path="/log[1]/note[2]")]}
    plain = {
        "HTML": f"<html><body><h2>{r.title}</h2><p><strong>{r.first}</strong></p><p>{r.last}</p></body></html>",
        "MD": f"## {r.title}\n\n**{r.first}**\n\n{r.last}\n",
        "ORG": f"** {r.title}\n\n*{r.first}*\n\n{r.last}\n",
        "RST": f"{r.title}\n{'=' * len(r.title)}\n\n**{r.first}**\n\n{r.last}\n",
        "RTF": r'{\rtf1\ansi ' + r.title + r'\par {\b ' + r.first + r'}\par ' + r.last + "}",
    }
    if fmt in plain:
        return plain[fmt].encode(), "Independent document handoff manuscript", {"facts": facts,
                 "marked_runs": [{"text": r.first, "marks": ["bold"]}]}
    if fmt == "IPYNB":
        payload = {"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": [
            {"cell_type": "markdown", "source": f"## {r.title}\n\n{r.first}", "metadata": {}, "id": "source"},
            {"cell_type": "raw", "source": r.last, "metadata": {}, "id": "note"}]}
        return json.dumps(payload).encode(), "Independent saved notebook", {"facts": [
            fact(r.title, notebook_cell=1), fact(r.first, notebook_cell=1), fact(r.last, notebook_cell=2)]}
    if fmt == "EPUB":
        chapter = f'<html xmlns="http://www.w3.org/1999/xhtml"><body><h2>{r.title}</h2><p>{r.first}</p></body></html>'.encode()
        final = f'<html xmlns="http://www.w3.org/1999/xhtml"><body><p>{r.last}</p></body></html>'.encode()
        container = b'<container><rootfiles><rootfile full-path="book/package.opf"/></rootfiles></container>'
        opf = (b'<package><manifest><item id="start" href="start.xhtml" media-type="application/xhtml+xml"/>'
               b'<item id="last" href="last.xhtml" media-type="application/xhtml+xml"/></manifest>'
               b'<spine><itemref idref="start"/><itemref idref="last"/></spine></package>')
        from zipfile import ZIP_DEFLATED, ZIP_STORED

        from fixtures import archive

        data = archive([("mimetype", b"application/epub+zip", ZIP_STORED),
                        ("META-INF/container.xml", container, ZIP_DEFLATED),
                        ("book/package.opf", opf, ZIP_DEFLATED), ("book/last.xhtml", final, ZIP_DEFLATED),
                        ("book/start.xhtml", chapter, ZIP_DEFLATED)])
        return data, "Independent reverse-storage EPUB manuscript", {"facts": [
            fact(r.title, part="book/start.xhtml"), fact(r.first, part="book/start.xhtml"),
            fact(r.last, part="book/last.xhtml")]}
    if fmt == "EML":
        msg = EmailMessage(policy=policy.SMTP)
        msg["From"], msg["Subject"] = "circle@example.invalid", r.title
        msg.set_content(r.first)
        msg.add_attachment(r.last.encode(codec), maintype="application", subtype="octet-stream", filename="seal.txt")
        msg.set_boundary("reserved-register-mail")
        return msg.as_bytes(), "Independent RFC 5322 register mail", {"facts": [
            fact(r.title, contains=True, type="message_headers"), fact(r.first), fact(r.last, source_path=["seal.txt"])]}
    if fmt == "ZIP":
        data = zip_bytes(("Document/title.txt", r.title.encode(codec)), ("Forward/first.txt", r.first.encode(codec)),
                         ("Forward/final.txt", r.last.encode(codec)))
        return data, "Independent retained records archive", {"facts": [
            fact(r.title, source_path=["Document/title.txt"]), fact(r.first, source_path=["Forward/first.txt"]),
            fact(r.last, source_path=["Forward/final.txt"])]}
    raise ValueError(f"No independent text source for {fmt}")


def office_source(fmt, r):
    facts = [fact(r.title), fact(r.first), fact(r.last)]
    if fmt in {"XLS", "XLSB", "XLSX", "ODS"}:
        from office_track_sheets import Grid, legacy_encoder, ods, xlsx

        book = Grid()
        book.cell("Incoming", 1, 1, r.title)
        book.cell("Incoming", 2, r.gap + 1, r.first)
        book.cell("Filed", r.gap, 2, r.last)
        holdout_writer = {"XLSX": xlsx, "ODS": ods}.get(fmt)
        data = holdout_writer(book, True) if holdout_writer else legacy_encoder(book, fmt, True)
        return data, f"Independent {fmt} sparse register exporter", {"grid": book.facts(fmt)}
    if fmt == "MSG":
        from office_track_msg import message

        data = message(r.title, r.first, attachments=[("separate.txt", r.last.encode())], verify=True)
        return data, "Independent signed MAPI handoff", {"facts": [fact(r.title, headers={"Subject": r.title}),
            fact(r.first, part="body"), fact(r.last, source_path=["separate.txt"])]}
    if fmt == "WPD":
        from wp_structure_track import Document

        doc = Document()
        doc.heading(r.title, 2)
        doc.paragraph(r.first)
        doc.paragraph(r.last)
        return doc.finish(), "Independent WordPerfect WP6 filing document", {"facts": facts}
    if fmt == "ODT":
        from odf_track import package, para

        heading = f'<text:h text:outline-level="2">{escape(r.title)}</text:h>'
        data = package("ODT", heading + para(escape(r.first)) + para(escape(r.last)), "", {})
        return data, "Independent OASIS text schedule", {"facts": facts}
    if fmt == "ODP":
        from odf_track import frame, package, para, textbox

        first_slide = f'<draw:page draw:name="Intake">{frame(textbox(para(r.title)))}{frame(textbox(para(r.first)))}</draw:page>'
        last_slide = f'<draw:page draw:name="Closeout">{frame(textbox(para(r.last)))}</draw:page>'
        return package("ODP", first_slide + last_slide, "", {}), "Independent OASIS presentation schedule", {"facts": [
            fact(r.title, slide=1), fact(r.first, slide=1), fact(r.last, slide=2)]}
    if fmt in {"DOC", "DOCX"}:
        from docx import Document
        from next_wave_office import save_docx
        from office_track_export import libreoffice_export

        doc = Document()
        doc.add_heading(r.title, level=2)
        doc.add_paragraph(r.first)
        doc.add_paragraph(r.last)
        data = save_docx(doc)
        if fmt == "DOC":
            data = libreoffice_export(data, "docx", "doc")
        return data, "Independent Writer register", {"facts": facts}
    if fmt == "PPT":
        from markup_track_ppt import b64, encode

        source = "\n".join(("slide", "title\t" + b64(r.title), "p\t" + b64(r.first), "slide", "p\t" + b64(r.last)))
        return encode(source), "Independent HSLF docket presentation", {"facts": [
            fact(r.title, slide=1), fact(r.first, slide=1), fact(r.last, slide=2)]}
    if fmt == "PPTX":
        from pilot import stable_package
        from pptx import Presentation
        from pptx.util import Inches

        deck = Presentation()
        slide, last = [deck.slides.add_slide(deck.slide_layouts[6]) for _ in range(2)]
        for owner, text, top in ((slide, r.title, 1), (slide, r.first, 2), (last, r.last, 1)):
            owner.shapes.add_textbox(Inches(1), Inches(top), Inches(7), Inches(1)).text = text
        output = BytesIO()
        deck.save(output)
        return stable_package(output.getvalue()), "Independent DrawingML docket presentation", {"facts": [
            fact(r.title, slide=1), fact(r.first, slide=1), fact(r.last, slide=2)]}
    raise ValueError(f"No independent Office source for {fmt}")


def visual_source(fmt, r):
    from PIL import Image, ImageDraw, ImageFont

    words = r.title.upper()
    font = ImageFont.truetype("arialbd.ttf", 36)
    left = r.gap + 24
    output = BytesIO()
    if fmt == "PDF":
        from reportlab.pdfgen.canvas import Canvas

        pdf = Canvas(output, invariant=1)
        pdf.setFont("Helvetica", 20)
        pdf.drawString(left, 740, words)
        pdf.showPage()
        pdf.setFont("Helvetica", 20)
        pdf.drawString(left, 740, r.last)
        pdf.save()
        return output.getvalue(), "Independent two-page printed register", {"facts": [fact(words, page=1), fact(r.last, page=2)]}
    paper = (245, 234, 205) if r.profile == 4 else (255, 255, 255)
    two_frames = r.profile == 7 and fmt in {"GIF", "TIFF", "WEBP"}
    width = max(730, left + font.getbbox(r.last.upper())[2] + 24) if two_frames else 730
    image = Image.new("RGB", (width, 200), paper)
    draw = ImageDraw.Draw(image)
    if r.profile == 1:
        draw.line((12, 24, 717, 24), fill=(55, 55, 55), width=2)
        draw.line((12, 174, 717, 174), fill=(55, 55, 55), width=2)
    if r.profile == 2:
        left = round((image.width - draw.textlength(words, font=font)) / 2)
    draw.text((left, 45), words, font=font, fill="black")
    pages = [[1, words]]
    if r.profile == 3:
        image = image.crop((12, 20, 698, 180))
    if r.profile in {5, 7}:
        tail = r.last.upper()
        if two_frames:
            following = Image.new("RGB", image.size, "white")
            ImageDraw.Draw(following).text((left, 45), tail, font=font, fill="black")
            options = {"save_all": True, "append_images": [following]}
            if fmt != "TIFF":
                options.update(duration=150, loop=0)
            image.save(output, fmt, **options)
            return output.getvalue(), "Independent two-frame register scan", {"page_text": [[1, words], [2, tail]]}
        draw.text((left, 108), tail, font=ImageFont.truetype("arialbd.ttf", 29), fill="black")
        pages[0][1] += " " + tail
    if r.profile == 6 and fmt in {"PNG", "WEBP"}:
        from PIL import ImageOps

        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        layer.putalpha(ImageOps.invert(image.convert("L")))
        image = layer
    if fmt == "HEIC":
        from pillow_heif import from_pillow

        from_pillow(image).save(output, quality=94)
    else:
        image.save(output, fmt)
    return output.getvalue(), "Independent print scan from a separately composed register", {"page_text": pages}


@lru_cache(maxsize=32)
def native(fmt, wave, profile):
    r = record(wave, profile)
    if fmt in {"BMP", "GIF", "HEIC", "JPEG", "PDF", "PNG", "TIFF", "WEBP"}:
        data, producer, gold = visual_source(fmt, r)
    elif fmt in {"DOC", "DOCX", "MSG", "ODP", "ODS", "ODT", "PPT", "PPTX", "WPD", "XLS", "XLSB", "XLSX"}:
        data, producer, gold = office_source(fmt, r)
    else:
        data, producer, gold = text_source(fmt, r)
    return data, r.title, producer, {**gold, "provenance": {"role": "independent holdout", "family": r.title}}
