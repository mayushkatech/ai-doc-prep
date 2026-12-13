"""Frozen external specimens. Labels are read from source before either benchmark parser."""
import json
from pathlib import Path

from bs4 import BeautifulSoup
from fetch_holdouts import read_input
from fixtures import Case
from source_facts import matches, offsets

MANIFEST = Path(__file__).with_name("markup_holdout_sources.json")
LABELS = json.loads(MANIFEST.read_bytes())


def build(key):
    info = LABELS[key]
    data = read_input(key, info)
    fmt = key.split("-")[0]
    gold = {"specimen": {k: v for k, v in info.items() if k != "anchors"},
            "anchors": info["anchors"], "boundary": key[-3:]}
    if key.endswith("-200"):
        gold["conditions"]={"HTML":[97,105],"MD":[105,113],"ORG":[41,105],"RST":[73,97],
                            "RTF":[1,41],"EPUB":[25,33]}[fmt.upper()]
    partial = key=="RTF-193"
    return Case(key,data,"markup-heldout",gold,"partial" if partial else "complete",
                "Embedded RTF pictures" if partial else "")


def check(case,elements,reference):
    roles={"Title":"heading","NarrativeText":"paragraph","Text":"paragraph","UncategorizedText":"paragraph",
           "ListItem":"list_item","Table":"table","CodeSnippet":"code"}
    observations=[]
    clean=lambda s:" ".join(s.split())
    for el in elements:
        text=clean(el.get("text",""))
        meta=el.get("metadata",{}) if reference else el
        if reference:
            links=meta.get("link_urls") or []
            level=meta.get("category_depth",-1)+1
        else:
            links=[r.get("href") for r in el.get("runs",[])]
            level=el.get("level")
        observations.append((el,text,meta,links,level))
    cursor=(-1,-1)
    result={}
    for i,anchor in enumerate(case.gold["anchors"]):
        want = anchor["text"]
        if isinstance(want, str):  # Frozen local runs can contain the original text.
            want = clean(want)
        found = []
        for idx,(el,text,meta,links,level) in enumerate(observations):
            if anchor.get("first") and idx!=0 or anchor.get("last") and idx!=len(elements)-1:
                continue
            if "type" in anchor and (roles.get(el["type"],el["type"]) if reference else el["type"])!=anchor["type"]:
                continue
            if "level" in anchor and level!=anchor["level"] or "href" in anchor and anchor["href"] not in links:
                continue
            if "part" in anchor and meta.get("part",meta.get("filename") if reference else None)!=anchor["part"]:
                continue
            if "property" in anchor:
                name, val = anchor["property"]
                stored = meta.get("properties",{}).get(name)
                if name == "id" and stored is None:
                    stored = meta.get("anchor")
                if not matches(stored, val):
                    continue
            if "inline_code" in anchor and not any(
                    "code" in r.get("marks", []) and next(offsets(r["text"], anchor["inline_code"]), None) is not None
                    for r in el.get("runs", [])):
                continue
            if "marked" in anchor and not any(
                    anchor["marked"] in r.get("marks", []) and next(offsets(r["text"], want), None) is not None
                    for r in el.get("runs", [])):
                continue
            if anchor.get("cell"):
                if reference:
                    cells=BeautifulSoup(meta.get("text_as_html",""),"html.parser").find_all(["td","th"])
                    values=[clean(c.get_text()) for c in cells]
                else:
                    values=[clean(c) for row in el.get("rows",[]) for c in row]
                if not any(matches(value, want) for value in values):
                    continue
            elif not anchor.get("contains") and not matches(text, want):
                continue
            if idx < cursor[0]:
                continue
            start = cursor[1] + 1 if idx == cursor[0] else 0
            position = next(offsets(text, want, start), None)
            if position is not None:
                found.append((idx, position))
                break
        result[f"anchor {i+1} archived source and order"] = bool(found)
        if found:
            cursor = found[0]
    return result
