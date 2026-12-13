"""Typed JSON and NDJSON cases. Gold lists preserve object order, duplicates and numeric tokens."""

import json
from decimal import Decimal

from fixtures import Case
from interactions import build


def dump(value):
    return json.dumps(value, ensure_ascii=False)


def typed(raw):
    def shape(obj):
        if isinstance(obj, dict):
            return ("object", [(k, shape(v)) for k,v in obj.items()])
        if isinstance(obj, list):
            return ("array", [shape(v) for v in obj])
        return type(obj).__name__, obj
    return shape(json.loads(raw, parse_float=Decimal, parse_int=Decimal))


def common(group, value):
    tail = value[-2:]
    return {
        10: {"east": value, "west": value}, 11: {"Name":value, "name":"A"+value},
        12: {"note":value+r"\nend"}, 13: {"note":value+"\nend"},
        14: {"id":"0000"+tail}, 15: {"note":"<value>"+value+"</value>"},
        16: {"long":"x"*(4096-len(value))+value,"short":value[-1]},
        17: {"zed":value,"alpha":"A"+value,"middle":"M"+value},
        18: {"west":"A "+value,"east":"A\u00a0"+value},
        19: {"label":value,"nested":{"label":"A"+value}},
    }[group]


def record_items(g, v):
    if g >= 10:
        return [(k, dump(x)) for k,x in common(g,v).items()]
    if g == 0:
        return [("rate/region~"+v,dump(v))]
    if g == 1:
        return [("rate", "1.23456789012345678901234"+v[-2:])]
    if g == 2:
        return [("approved", "false"),("unreported","null"),("owner",dump(v))]
    if g == 3:
        return [("object","{}"),("array","[]"),("owner",dump(v))]
    if g == 6:
        return [("glyph",'"'+v+r'\ud83d\ude80"')]
    if g == 8:
        return [("literal",dump("a,{"+v+"},z"))]
    if g == 9:
        return [("magnitude","1."+v[-2:]+"e+407")]
    raise ValueError(g)


def json_case(n):
    key, group = f"JSON-{n:03}", (n-1)//8
    def writer(units, alternate=False):
        records, shape = [], "object"
        if group == 4:
            shape = "scalar"
            # Keep the required scalar root. Each line is a labelled position within that one string.
            records = [["",dump("\n".join(v for _,v in units))]]
        elif group in (5,7):
            shape = "array"
            values = []
            for target,v in units:
                if group == 7:
                    values.append({"type":"Title" if target else "NarrativeText","text":v})
                elif target:
                    values.extend([int(v[-2:]), {"owner":v}, "value "+v])
                else:
                    values.append(v)
            records = [[str(i),dump(x)] for i,x in enumerate(values)]
        else:
            for i,(target, v) in enumerate(units):
                if not target:
                    records.append([f"anchor {i}", dump(v)])
                    continue
                for name,raw in record_items(group,v):
                    records.append([name if len(units)==1 else f"{i}.{name}",raw])
        sep = ",\r\n" if alternate else ","
        if shape == "scalar":
            raw = records[0][1]
        elif shape == "array":
            raw = "[" + sep.join(x for _,x in records) + "]"
        else:
            raw = "{" + sep.join(dump(k)+":"+x for k,x in records) + "}"
        # Independent streaming writer represents Unicode with explicit encoding and a BOM.
        data = raw.encode("utf-16") if alternate else raw.encode()
        return Case(key,data,"typed-json",{"shape":shape, "items":records, "rehydrate":group==7})
    if n <= 160:
        return build(key,writer)
    if n == 177:
        return Case(key,b'{"lost":1',"error",[422,"damaged"],"failed")
    if n == 178:
        return Case(key,b'{"account":17,"account":18}',"typed-json",
                    {"shape":"object","items":[["account","17"],["account","18"]],"duplicate":True})
    values = boundary(n)
    records = [[str(i),dump(v)] for i,v in enumerate(values)]
    return Case(key,("["+",".join(v for _,v in records)+"]").encode(),"typed-json",{"shape":"array","items":records})


def boundary(n):
    if n == 181:
        return list(range(10000)) + ["Final 10001"]
    return {179: [{"A":"Latin","Α":"Greek"}], 180:[{"exists":""}, {}],
            182:["a\u200db"],183:["000"+"1234567890"*5],184:['{"inner":47}']}[n]


def ndjson_case(n):
    key, g = f"JSONL-{n:03}", (n-1)//8
    def encode(records, alt, trailing=True):
        facts, warnings, encoded = [], [], []
        for i,raw in enumerate(records,1):
            if raw is None:
                warnings.append(i)
                raw = '{"unfinished":'
            elif raw.strip():
                facts.append([i,raw])
            encoded.append(raw)
        text = "".join(raw + (("\r\n" if (g == 3 and i%2==0) or alt else "\n")
                      if i < len(encoded)-1 or trailing else "") for i,raw in enumerate(encoded))
        return Case(key,text.encode("utf-8-sig" if alt else "utf-8"),"ndjson-lines",
                    {"items":facts,"skipped":warnings}, "partial" if warnings else "complete",
                    filename=key+(".ndjson" if g==2 else ".jsonl"))
    def writer(units, alternate=False):
        lines = ["",""] if g==7 else []
        for target,v in units:
            if not target:
                lines.append(dump(v) if g==2 else dump({"anchor":v}))
            elif g>=10:
                lines.append(dump(common(g,v)))
            elif g in (0,1,3,7):
                lines.append(dump({"first":v}))
                if g in (0,1):
                    lines.append(None if g==0 else "")
                lines.append(dump({"last":v}))
            elif g==2:
                lines.extend([dump(v),v[-2:],"false"])
            elif g==4:
                lines.append(dump(v+"\ncontinued"))
            elif g in (5,9):
                lines.append(dump({"label":v}))
            elif g==6:
                lines.append('{"rate":12.123456789012345678901'+v[-2:]+'}')
            else:
                lines.extend([dump({"type":"Title","text":v}),dump({"caption":v})])
        if g==9:
            lines.append(None)
        return encode(lines,alternate,trailing=g not in (5,9))
    if n<=160:
        return build(key,writer)
    if n==177:
        return Case(key,b"invalid\n{broken","jsonl-error",{"lines":[1,2]},"failed")
    if n==178:
        return encode(["",None,"",dump({"last":"valid"})],False)
    return encode([dump(v) for v in boundary(n)],False)


def check(case,elements,reference):
    g = case.gold
    if case.kind=="ndjson-lines":
        wanted = g["items"]
        if reference:
            try:
                values = [typed(e["text"]) for e in elements]
            except (TypeError,ValueError):
                return {"decoded lines":False}
            return {"decoded lines":values==[typed(v) for _,v in wanted]}
        return {"physical lines and exact JSON source": [[e.get("line"),e["text"]] for e in elements]==wanted}
    shape = g["shape"]
    items = g["items"]
    if reference:
        if g.get("rehydrate"):
            return {"rehydrated roles and text": [[e["type"],e["text"]] for e in elements]==[
                [v["type"],v["text"]] for _,raw in items for v in [json.loads(raw)]]}
        if shape=="object":
            # JSON consumers commonly expose the last duplicate value.
            wanted = "{" + ",".join(dump(k)+":"+v for k,v in items) + "}"
        elif shape=="array":
            wanted = "["+",".join(v for _,v in items)+"]"
        else:
            wanted = items[0][1]
        try:
            if shape=="array" and all(v.startswith("{") for _,v in items):
                return {"typed array in source order": [typed(e["text"]) for e in elements]==[typed(v) for _,v in items]}
            return {"typed document":len(elements)==1 and typed(elements[0]["text"])==typed(wanted)}
        except (ValueError,TypeError):
            return {"typed document":False}
    actual = []
    for e,(k,raw) in zip(elements,items):
        prefix = k+": " if shape!="scalar" else ""
        pointer = "/"+k.replace("~","~0").replace("/","~1") if shape!="scalar" else ""
        try:
            actual.append(e.get("pointer")==pointer and e["text"].startswith(prefix) and
                          typed(e["text"][len(prefix):])==typed(raw))
        except (ValueError,TypeError):
            actual.append(False)
    return {"ordered pointers, value types and precision":len(elements)==len(items) and all(actual)}
