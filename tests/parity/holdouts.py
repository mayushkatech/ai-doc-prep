"""Fetch pinned, independently authored sources and score their frozen annotations."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from api_cases import ROOT
from fixtures import Case


def annotations():
    result = {}
    for manifest in sorted(Path(__file__).parent.glob("heldout_*.json")):
        result.update(json.loads(manifest.read_text(encoding="utf-8")))
    return result


def build(key, meta):
    digest = meta["sha256"]
    cache = ROOT / ".runtime/parity/heldout-inputs" / digest
    if cache.exists():
        data = cache.read_bytes()
    else:
        with urlopen(meta["url"], timeout=45) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Held-out fixture changed for {key}")
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
    return Case(key, data, meta.get("kind", "heldout-table"), meta,
                meta.get("status","complete"),filename=meta["name"])


def table_check(meta, matrices):
    if len(matrices)!=1:
        return {"single logical table":False}
    rows = matrices[0]
    return {"logical record count":len(rows)==meta["row_count"],
            "annotated row widths":all(int(i)<len(rows) and len(rows[int(i)])==w for i,w in meta["row_widths"].items()),
            "source values at frozen coordinates":all(i<len(rows) and j<len(rows[i]) and rows[i][j]==v for i,j,v in meta["anchors"])}


def workbook_check(meta, elements, reference):
    from bs4 import BeautifulSoup
    from openpyxl.utils import coordinate_to_tuple, get_column_letter

    cells, notes = [], []
    for element in elements:
        if reference:
            metadata = element.get("metadata", {})
            sheet = metadata.get("page_name")
            if element["type"] != "Table":
                continue
            table = BeautifulSoup(metadata.get("text_as_html") or "", "html.parser")
            for r, tr in enumerate(table.select("tr"), 1):
                for c, td in enumerate(tr.find_all(["td", "th"], recursive=False), 1):
                    if td.get_text():
                        cells.append((sheet, get_column_letter(c) + str(r), td.get_text(), {}))
        else:
            sheet = element.get("sheet")
            for cell in element.get("cells", []):
                if cell.get("value") not in (None, ""):
                    cells.append((sheet, cell["cell"], str(cell["value"]), {
                        **cell, "repeated_rows": element.get("repeated_rows", 1)
                    }))
            if element["type"] == "comment":
                notes.append([sheet, element.get("cell"), element.get("author"), element["text"]])

    tests, positions = {}, []
    def contains(start, props, row, col):
        top, left = coordinate_to_tuple(start)
        return (top <= row < top + props.get("repeated_rows", 1)
                and left <= col < left + props.get("repeated_columns", 1))
    for sheet, address, value in meta["anchors"]:
        row, col = coordinate_to_tuple(address)
        hits = [i for i, (s, a, v, props) in enumerate(cells)
                if s == sheet and v == value and contains(a, props, row, col)]
        tests[f"{sheet}!{address} exact value and ownership"] = len(hits) == 1
        positions.append((hits[0] if len(hits) == 1 else -1, row, col))
    tests["source order"] = all(i >= 0 for i, _, _ in positions) and positions == sorted(positions)
    if meta.get("first"):
        tests["first populated cell"] = positions[0][0] == 0
    if meta.get("last"):
        tests["two final populated cells"] = [i for i, _, _ in positions[-2:]] == [len(cells)-2, len(cells)-1]
    for sheet, address, raw in meta.get("cached", []):
        tests[f"{sheet}!{address} stored value"] = any(
            s == sheet and a == address and props.get("cached") == raw for s, a, _, props in cells)
    if "note" in meta:
        tests["author, note and cell"] = notes.count(meta["note"]) == 1
    return tests


def anchor_check(case, elements, reference):
    """Each assertion names its native owner and a preselected source value."""
    fmt = case.id.split("-")[0]
    meta = case.gold
    tests = {}
    # The reference attaches envelope fields to body records. AIDocPrep emits a
    # separate header element. Body positions count the same units on both.
    envelope_elements = elements
    mail_subjects = {}
    if fmt == "EML":
        current_subjects = {}
        for e in elements:
            path = tuple(e.get("source_path", []))
            if "headers" in e:
                current_subjects[path] = e["headers"].get("Subject")
            mail_subjects[id(e)] = (e.get("metadata", {}).get("subject") if reference
                                    else current_subjects.get(path))
    if fmt == "EML" and not any("header" in a for a in meta["anchors"]):
        elements = [e for e in elements if e.get("type") != "message_headers"]
    if fmt in {"JSON", "JSONL"}:
        from decimal import Decimal
        def decode(raw):
            return json.loads(raw, parse_float=Decimal)
        try:
            if fmt == "JSONL":
                root = [decode(e["text"]) for e in elements]
                if not reference:
                    tests["source line numbering"] = [e.get("line") for e in elements] == meta["lines"]
            elif reference:
                if meta["root"] == "array" and meta["object_rows"]:
                    root = [decode(e["text"]) for e in elements]
                else:
                    if len(elements)!=1:
                        return {"one root JSON value":False}
                    root = decode(elements[0]["text"])
            else:
                root = {} if meta["root"]=="object" else []
                for i,e in enumerate(elements):
                    p = e["pointer"]
                    k = p[1:].replace("~1","/").replace("~0","~")
                    if not p.startswith("/") or not e["text"].startswith(k+": "):
                        return {"pointer and rendered owner agree":False}
                    val=decode(e["text"][len(k)+2:])
                    if isinstance(root,list):
                        if k!=str(i):
                            return {"source array order":False}
                        root.append(val)
                    else:
                        root[k]=val
            for path,expected in meta["anchors"]:
                value=root
                for k in path:
                    value=value[k]
                tests[str(path)] = value == decode(expected)
            for index, keys in meta.get("member_order", []):
                tests[f"member order in record {index + 1}"] = list(root[index]) == keys
        except (ValueError,KeyError,TypeError,IndexError):
            tests["source value and location available"]=False
        return tests
    ordered_anchors = meta["anchors"]
    previous = -1
    last_offset = -1
    for i,a in enumerate([*ordered_anchors, *meta.get("independent_anchors", [])]):
        if i >= len(ordered_anchors):
            previous, last_offset = -1, -1
        hits=[]
        for idx,e in enumerate(elements):
            text=e.get("text","")
            if fmt == "EML":
                header = a.get("header")
                if header:
                    if reference:
                        field = {"Subject": "subject", "Date": "sent_date"}[header]
                        text = e.get("metadata", {}).get(field, "")
                    else:
                        text = e.get("headers", {}).get(header, "")
                elif e.get("type") == "message_headers":
                    continue
                if "quoted" in a:
                    quoted = text.lstrip().startswith(">") if reference else e.get("type") == "quoted_reply"
                    if quoted != a["quoted"]:
                        continue
            if a.get("layout_spaces"):
                text = " ".join(text.split())
            if not (a["text"] in text if a.get("contains") else text==a["text"]):
                continue
            if "owner" in a:
                actual = dict(e)
                if reference:
                    metadata = e.get("metadata", {})
                    actual.update(slide=metadata.get("page_number"), author=metadata.get("author"),
                                  level=metadata.get("category_depth", -1) + 1)
                    actual["type"] = {"Title": "heading", "NarrativeText": "paragraph",
                                      "ListItem": "list_item", "Table": "table"}.get(e["type"], e["type"])
                elif fmt in {"PPT", "PPTX"} and actual.get("slide_role") == "title":
                    actual["type"] = "heading"
                if any(actual.get(k) != v for k, v in a["owner"].items()):
                    continue
            if fmt=="TXT" and not reference and a["index"]!=idx:
                continue
            if fmt=="XML" and not reference and (a["path"]!=e.get("xml_path") or a.get("role","text")!=e.get("xml_content")):
                continue
            if a.get("attr") and any(e.get("attributes",{}).get(k)!=v for k,v in a["attr"].items()):
                continue
            if fmt=="IPYNB" and (e.get("notebook_cell")!=a["cell"] or e.get("part")!=a["part"] or
                                  ("count" in a and e.get("execution_count")!=a["count"])):
                continue
            if fmt=="IPYNB" and any(e.get(k)!=v for k,v in a.get("fields",{}).items()):
                continue
            if fmt=="ZIP" and (e.get("source_path")!=a["path"] or ("role" in a and e.get("type")!=a["role"])):
                continue
            if "cells" in a:
                rows=e.get("rows",[])
                if not all(r<len(rows) and c<len(rows[r]) and rows[r][c]==v for r,c,v in a["cells"]):
                    continue
            if fmt=="EML":
                path=e.get("source_path",[])
                if reference:
                    m=e.get("metadata",{})
                    path=[m.get("filename")] if m.get("attached_to_filename") else []
                if "nested" in a:
                    if bool(path) != a["nested"]:
                        continue
                elif path!=a.get("path",[]):
                    continue
                if "owner_subject" in a and mail_subjects[id(e)] != a["owner_subject"]:
                    continue
            start=text.find(a["text"],last_offset+1 if a.get("same_element") and idx==previous else 0)
            if start>=0:
                hits.append((idx,start))
        after=[(j,pos) for j,pos in hits if j>previous or (a.get("same_element") and j==previous)]
        tests[f"anchor {i+1} in source order and location"] = bool(after)
        if "occurrences" in a:
            tests[f"anchor {i+1} matching elements"] = len(hits)==a["occurrences"]
        if "position" in a:
            positions = range(len(elements))
            owner = a.get("owner", {})
            if fmt in {"DOC", "DOCX", "WPD", "ODT"} and owner.get("part") == "body":
                positions = [j for j,e in enumerate(elements)
                             if e.get("part","body") == "body" and e.get("type") not in {"Header","Footer","PageBreak"}]
            if fmt in {"PPT", "PPTX"} and "slide" in owner:
                # Slide-body anchors count visible content on the owning slide.
                # Master text, annotations and notes are separate source stories.
                ancillary = {"slide_master", "speaker_notes", "comment"}
                part = owner.get("part")
                positions = [j for j, e in enumerate(elements)
                             if (e.get("metadata", {}).get("page_number") if reference else e.get("slide")) == owner["slide"]
                             and e.get("text") and e.get("type") != "PageBreak"
                             and (e.get("part") == part if part else e.get("part") not in ancillary
                                  and e.get("type") not in {"Comment", "SpeakerNotes", "comment", "speaker_notes"})]
            position = a["position"]
            tests[f"anchor {i+1} at expected position"] = (
                -len(positions) <= position < len(positions) and any(j == positions[position] for j, _ in after)
            )
        if after:
            previous,last_offset=after[0]
    if "no_directory_records" in meta:
        tests["directories do not emit records"]=not any(str(c).endswith("/") for e in elements for c in e.get("source_path",[]))
    if "subject" in meta:
        if reference:
            subjects={e.get("metadata",{}).get("subject") for e in envelope_elements if not e.get("metadata",{}).get("attached_to_filename")}
        else:
            subjects={e["headers"].get("Subject") for e in envelope_elements if "headers" in e and not e.get("source_path")}
        tests["outer message subject"]=subjects=={meta["subject"]}
    return tests
