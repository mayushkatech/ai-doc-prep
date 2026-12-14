"""Compare the pilot's format-specific source facts without conflating schema fields."""

import re
from datetime import datetime
from email.utils import getaddresses

from bs4 import BeautifulSoup
from openpyxl.utils.cell import get_column_letter


def sheet_checks(case, elements, reference):
    if reference:
        cells = []
        for e in elements:
            meta = e.get("metadata", {})
            sheet = meta.get("page_name")
            html = meta.get("text_as_html")
            if html:
                dom = BeautifulSoup(html, "html.parser")
                for ri, tr in enumerate(dom.find_all("tr"), 1):
                    for ci, td in enumerate(
                        tr.find_all(["td", "th"], recursive=False), 1
                    ):
                        if td.get_text():
                            cells.append(
                                (sheet, f"{get_column_letter(ci)}{ri}", td.get_text())
                            )
            elif e.get("text"):
                cells.append((sheet, None, e["text"]))
        if isinstance(case.gold, dict):
            if "formula" in case.gold:
                texts = [val for _, _, val in cells]
                required = (
                    case.gold["cached"]
                    if case.gold["cached"] is not None
                    else "=" + case.gold["formula"]
                )
                return {"visible cell value": texts == [required]}
            return {
                "elapsed duration": any(
                    val in {"49:30", "49:30:00", "2 days, 1:30:00", "2 days 01:30:00"}
                    for _, _, val in cells
                )
            }
        # The reference is configured to export one unsplit sheet matrix.
        observed = [[s, addr, val] for s, addr, val in cells]
        if case.id == "XLSX-025":
            for row in observed:
                try:
                    row[2] = datetime.fromisoformat(row[2]).isoformat()
                except ValueError:
                    pass
        return {"sheet addresses and values": observed == case.gold}
    cells = [(e.get("sheet"), c) for e in elements for c in e.get("cells", [])]
    if isinstance(case.gold, dict):
        return {
            "typed cell fields": len(cells) == 1
            and all(
                k in {**cells[0][1], "sheet": cells[0][0]}
                and {**cells[0][1], "sheet": cells[0][0]}[k] == v
                for k, v in case.gold.items()
            )
        }
    return {
        "sheet addresses and values": [[s, c["cell"], c.get("value")] for s, c in cells]
        == case.gold
    }


def word_checks(case, elements, reference):
    g = case.gold
    texts = [e["text"] for e in elements if e["text"]]
    types = {"Title": "heading", "ListItem": "list_item"} if reference else {}
    result = {}
    if not reference and set(g.get("marks", {}).values()) == {"deletion", "insertion"}:
        # The source labels include only original characters. Check the
        # generated separator separately and require an exact source replay.
        labels = {mark: text for text, mark in g["marks"].items()}
        runs = [r for e in elements for r in e.get("runs", [])]
        result["ordered text"] = ["".join(r["text"] for r in runs if r.get("role") != "revision_boundary")] == g["texts"]
        result["visible revision boundary"] = (texts == [labels["deletion"] + " → " + labels["insertion"]]
                                                and len(runs) == 3
                                                and runs[1] == {"role": "revision_boundary", "text": " → "})
    elif "texts" in g:
        result["ordered text"] = texts == g["texts"]
    if reference and case.id == "DOCX-033":
        bold = [
            text
            for e in elements
            for text, tag in zip(
                e["metadata"].get("emphasized_text_contents") or [],
                e["metadata"].get("emphasized_text_tags") or [],
            )
            if tag == "b"
        ]
        result["effective bold span"] = bold == ["Bold"]
    if "marks" in g and not reference:
        runs = [r for e in elements for r in e.get("runs", [])]
        for text, mark in g["marks"].items():
            matching = [r for r in runs if r["text"] == text]
            result["mark on " + text] = len(matching) == 1 and (
                (mark.lstrip("!") in matching[0].get("marks", []))
                != mark.startswith("!")
            )
    if "depths" in g and not reference:
        result["nested table depths"] = [
            e.get("table_depth", 0) for e in elements
        ] == g["depths"]
    if "headers" in g:
        if reference:
            observed = {
                e["text"]: e["metadata"].get("header_footer_type")
                for e in elements
                if e["type"] == "Header"
            }
            result["header variants"] = {
                k: ("default" if v == "primary" else v) for k, v in observed.items()
            } == {
                k: ("first_page" if v == "first" else v)
                for k, v in g["headers"].items()
            }
        else:
            # Header paths are resolved from the actual fixture relationships.
            from io import BytesIO
            from xml.etree import ElementTree as ET
            from zipfile import ZipFile

            with ZipFile(BytesIO(case.data)) as z:
                rels = {
                    r.get("Id"): "word/" + r.get("Target")
                    for r in ET.fromstring(z.read("word/_rels/document.xml.rels"))
                }
                variants = {
                    rels[
                        next(v for k, v in n.attrib.items() if k.endswith("}id"))
                    ]: next(v for k, v in n.attrib.items() if k.endswith("}type"))
                    for n in ET.fromstring(z.read("word/document.xml")).findall(
                        ".//{*}headerReference"
                    )
                }
            result["header variants"] = {
                e["text"]: variants[e["part"]]
                for e in elements
                if e.get("part") in variants
            } == g["headers"]
    if "headings" in g:
        if reference:
            headings = [
                [(e["metadata"].get("category_depth", 0) + 1), e["text"]]
                for e in elements
                if e["type"] == "Title"
            ]
        else:
            headings = [
                [e.get("level"), e["text"]] for e in elements if e["type"] == "heading"
            ]
        result["ordered heading levels"] = headings == g["headings"]
    if "lists" in g:
        observed = []
        ordinal = []
        for e in elements:
            kind = types.get(e["type"], e["type"])
            text = e["text"]
            if kind == "list_item" and reference:
                number = re.match(r"^(\d+)\. (.+)$", text)
                if number:
                    ordinal.append(int(number[1]))
                    text = number[2]
            observed.append([kind, text])
        result["list groups and items"] = observed == g["lists"]
        if reference:
            result["restart"] = ordinal == [1, 2, 1, 2]
        else:
            ids = [e.get("list_id") for e in elements if e["type"] == "list_item"]
            result["distinct numbering instances"] = (
                len(ids) == 4
                and all(ids)
                and ids[0] == ids[1]
                and ids[2] == ids[3]
                and ids[1] != ids[2]
            )
    if "comment" in g:
        c = g["comment"]
        if reference:
            result["commented body passages"] = [
                t for t in texts if t != c["body"]
            ] == c["texts"]
        else:
            result["comment identity across paragraphs"] = [
                r["text"]
                for e in elements
                for r in e.get("runs", [])
                if c["id"] in r.get("comment_ids", [])
            ] == c["texts"]
            result["comment body"] = [
                e["text"] for e in elements if e.get("comment_id") == c["id"]
            ] == [c["body"]]
    return result


def mail_checks(case, elements, reference):
    g = case.gold
    if reference:
        owners = [
            e.get("metadata", {})
            for e in elements
            if not e.get("metadata", {}).get("attached_to_filename")
        ]
        subjects = {m["subject"] for m in owners if m.get("subject")}
        addresses = {v for m in owners for v in (m.get("sent_to") or [])}
        attached = [
            (e.get("metadata", {}).get("filename"), e["text"])
            for e in elements
            if e.get("metadata", {}).get("attached_to_filename")
        ]
        body = [
            e["text"]
            for e in elements
            if not e.get("metadata", {}).get("attached_to_filename")
        ]
    else:
        headers = [e["headers"] for e in elements if "headers" in e]
        subjects = {h["Subject"] for h in headers}
        addresses = {
            addr for h in headers for _, addr in getaddresses([h.get("To", "")])
        }
        body = [
            e["text"]
            for e in elements
            if "headers" not in e and not e.get("source_path")
        ]
        attached = [
            (e["source_path"][-1], e["text"]) for e in elements if e.get("source_path")
        ]
    result = {
        "subject ownership": subjects == {g["subject"]},
        "body occurrence": sum(t.count(g["body"]) for t in body) == 1,
    }
    if "recipients" in g:
        result["recipient addresses"] = set(g["recipients"]) == {
            a for _, a in getaddresses(list(addresses))
        }
    if "attachment" in g:
        result["attachment identity and payload"] = attached == [tuple(g["attachment"])]
    return result
