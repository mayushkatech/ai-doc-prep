"""Source-authored markup constructs and the semantic facts they must preserve."""
import re
from html import escape

from bs4 import BeautifulSoup
from fixtures import Case
from interactions import build as interact


def block(text, kind=None, **facts):
    return {"text": text, **({"type": kind} if kind else {}), **facts}


def grid(rows, **facts):
    return {"type": "table", "rows": rows, **facts}


def table_html(rows):
    return "<table>" + "".join("<tr>" + "".join("<td>" + escape(c) + "</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def standard(g, v, fmt):
    """The common structure tracks have different native syntax but identical facts."""
    md = fmt == "MD"
    uri = "https://example.org/ledger/" + v
    if g == 10:
        return ((f"## {v}\n\n{v}" if md else f"<h2>{v}</h2><p>{v}</p>"),
                [block(v, "heading", level=2), block(v, "paragraph")])
    if g in (11, 17, 19):
        items = [v, v] if g == 17 else [v, v+" child"] if g == 11 else [v+" start", v]
        levels = [0, int(g == 11)]
        if md:
            src = "\n".join("  "*d+"- "+s for d,s in zip(levels,items))
        elif g == 11:
            src = f"<ul><li>{items[0]}<ul><li>{items[1]}</li></ul></li></ul>"
        else:
            src = "<ul>" + "".join(f"<li>{s}</li>" for s in items) + "</ul>"
        return src, [block(s, "list_item", list_level=d) for s,d in zip(items,levels)]
    if g == 12:
        label = "*" + v + "*"
        return ((f"Value `{label}`" if md else f"<p>Value <code>{label}</code></p>"),
                [block("Value "+label, marks={"code":label})])
    if g == 13:
        return ((f"[{v}]({uri})" if md else f'<p><a href="{uri}">{v}</a></p>'),
                [block(v, links=[[v,uri]])])
    if g == 14:
        code = "first " + v + "\n  last " + v
        return ((f"~~~\n{code}\n~~~\n\nAfter {v}" if md else f"<pre>{code}</pre><p>After {v}</p>"),
                [block(code, "code"),block("After "+v,"paragraph")])
    if g == 15:
        rows = [["A", "B", "C"], ["West", "", v]]
        return (("| A | B | C |\n|---|---|---|\n| West | | "+v+" |" if md else table_html(rows)), [grid(rows)])
    if g == 16:
        return ((f"West {v}\n\n---\n\nEast {v}" if md else f"<p>West {v}</p><hr/><p>East {v}</p>"),
                [block("West "+v),block("East "+v)])
    if g == 18:
        label = "Café "+v
        return ((f"West *{label}* east." if md else f"<p>West <em>{label}</em> east.</p>"),
                [block("West "+label+" east.", marks={"italic": label})])
    raise ValueError(g)


def html_feature(g, v):
    if g >= 10:
        return standard(g,v,"HTML")
    if g == 0:
        return f"<p>Visible {v}</p><script>decoy {v}</script>", [block("Visible "+v)]
    if g == 1:
        return f"<p>{v[:3]}<span>{v[3:]}</span></p>", [block(v)]
    if g == 2:
        return (f'<table><tr><td rowspan="2">Owner</td><td>West</td></tr><tr><td>{v}</td></tr></table>',
                [grid([["Owner","West"],[v]], spans=[[0,0,2,1]])])
    if g == 3:
        return (f"<table><tr><td>Before <table><tr><td>{v}</td></tr></table> After</td></tr></table>",
                [grid([[f"Before {v} After"]], nested=[{"row":0,"column":0,"rows":[[v]]}])])
    if g == 4:
        s = "   " + v + "\n  next"
        return f"<pre>{s}</pre>", [block(s,"code")]
    if g == 5:
        return f"<p>{v}<span hidden='hidden'>{v}</span></p>", [block(v)]
    if g == 6:
        return f"<p>{v} &amp;&#x3A9;</p>", [block(v+" &Ω")]
    if g == 7:
        return f'<p>Before {v}</p><img alt="Map {v}" src="map.png"/><p>After {v}</p>', [
            block("Before "+v), block("Map "+v), block("After "+v)]
    if g == 8:
        return f"<table><tr><td>West<td>{v}<tr><td>East<td>END</table>", [grid([["West",v],["East","END"]])]
    return (f'<p><strong>A<span style="font-weight:normal">{v}</span>B</strong></p>',
            [block("A"+v+"B", marks={"bold":"AB"})])


def md_feature(g, v):
    if g >= 10:
        return standard(g,v,"MD")
    uri = "https://example.org/ledger/" + v
    if g == 0:
        return f"````\n{v}\n```\nEnd\n````", [block(v+"\n```\nEnd","code")]
    if g == 1:
        return f"{v}\n===\n\n---", [block(v,"heading", level=1)]
    if g == 2:
        return f"| A | B |\n|---|---|\n| X\\|Y | {v} |", [grid([["A","B"],["X|Y",v]])]
    if g == 3:
        return f"[{v}][ref-{v}]\n\n[ref-{v}]: {uri}", [block(v,links=[[v,uri]])]
    if g == 4:
        return f"Code ``{v}`x``", [block("Code "+v+"`x",marks={"code":v+"`x"})]
    if g == 5:
        return f"West ~~{v}~~ east", [block("West "+v+" east",marks={"strikethrough":v})]
    if g == 6:
        return f'<a href="{uri}"><img src="badge.png" alt="Badge"/></a>\n\n## {v}', [block("Badge"),block(v,"heading",level=2)]
    if g == 7:
        return f"> - {v}\n>   - Sub {v}", [block(v,"list_item",list_level=0),block("Sub "+v,"list_item",list_level=1)]
    if g == 8:
        return f"1. Item {v}\n   continuation {v}", [block(f"Item {v} continuation {v}","list_item",list_level=0)]
    return f"West {v}  \nEast {v}", [block(f"West {v}\nEast {v}")]


def boundary(n, fmt):
    md = fmt == "MD"
    uri = "https://example.org/source"
    if n in (177,183):
        code = "</pre>" if n == 177 else "amount = 47\n- literal"
        return (("~~~\n"+code+"\n~~~" if md else "<pre>"+escape(code)+"</pre>"),[block(code,"code")])
    if n == 178:
        return (("# An *important* heading" if md else "<h1>An <em>important</em> heading</h1>"),
                [block("An important heading","heading",level=1,marks={"italic":"important"})])
    if n == 179:
        return (("> Visit [Ledger]("+uri+")" if md else f'<blockquote><p>Visit <a href="{uri}">Ledger</a></p></blockquote>'),
                [block("Visit Ledger",links=[["Ledger",uri]], quote=True)])
    if n == 180:
        return (("[Café][source] then Café.\n\n[source]: "+uri if md else f'<p><a href="{uri}">Café</a> then Café.</p>'),
                [block("Café then Café.",links=[["Café",uri]])])
    if n == 181:
        val = "x"*4096+"END"
        rows = [["A","B"],["1","West"],["2",val]]
        return (("| A | B |\n|---|---|\n| 1 | West |\n| 2 | "+val+" |" if md else table_html(rows)),[grid(rows)])
    if n == 182:
        # An HTML figure is also valid raw Markdown.
        return ('<figure><img alt="Map North47" src="map.png"/><figcaption>Map North47</figcaption></figure>',
                [block("Map North47",image_alt=True),block("Map North47","caption")])
    if n == 184:
        return (("# Parent\n\n---\n\n## Child" if md else "<h1>Parent</h1><hr/><h2>Child</h2>"),
                [block("Parent","heading",level=1),block("Child","heading",level=2)])
    raise ValueError(n)


def ids():
    from markup_holdouts import LABELS
    from markup_track_ppt import ids as ppt_ids
    return ({f"{fmt}-{n:03}" for fmt in ("HTML","MD") for n in (*range(1,161),*range(177,185))} |
            {f"EPUB-{n:03}" for n in (*range(1,185),191,192)} |
            {f"RTF-{n:03}" for n in (*range(1,161),*range(177,185))} |
            {f"{fmt}-{n:03}" for fmt in ("ORG","RST") for n in (*range(1,185),191,192)} | set(LABELS) | ppt_ids())


def build(key):
    fmt, number = key.split("-")
    n = int(number)
    if fmt == "PPT":
        from markup_track_ppt import build as ppt
        return ppt(key,n)
    if n>=193:
        from markup_holdouts import build as unseen
        return unseen(key)
    if fmt == "RTF":
        from markup_track_rtf import build as rich_text
        return rich_text(key,n)
    if fmt in {"ORG","RST"}:
        from markup_track_outline import build as outline
        return outline(key,n)
    if fmt == "EPUB":
        from markup_track_epub import build as epub
        return epub(key,n)
    group = (n-1)//8
    def writer(units, alternate=False):
        pieces, facts = [], []
        for target, val in units:
            if target:
                src, expected = boundary(n,fmt) if n >= 177 else (md_feature if fmt == "MD" else html_feature)(group,val)
            elif fmt == "MD":
                src, expected = val, [block(val)]
            else:
                src, expected = f"<p>{val}</p>", [block(val)]
            pieces.append(src)
            facts.extend(expected)
        if fmt == "HTML":
            markup = "<!doctype html><html><head><meta charset='utf-8'></head><body>" + "\n".join(pieces) + "</body></html>"
            if alternate:
                # Browser-tag syntax permits uppercase tag names and single or double quotes.
                markup = re.sub(r"(</?)(\w+)", lambda m:m[1]+m[2].upper(),markup).replace("'", '"')
            data = markup.encode()
        else:
            text = "\n\n".join(pieces)
            if alternate:
                # An independent Windows exporter escapes ordinary letters with character
                # references in prose anchors. Feature syntax remains explicit in its own block.
                text = text.replace("BEFORE ledger","BEFORE &#108;edger").replace("AFTER ledger","AFTER &#108;edger")
                text = text.replace("\n","\r\n")
            data = text.encode()
        return Case(key,data,"markup-blocks",facts)
    return writer([(True,"North47")]) if n>=177 else interact(key,writer)


def check(case, elements, reference):
    if case.kind=="markup-ppt":
        from markup_track_ppt import check as check_deck
        return check_deck(case,elements,reference)
    if case.kind=="markup-heldout":
        from markup_holdouts import check as unseen
        return unseen(case,elements,reference)
    expected = case.gold
    observed = [e for e in elements if e.get("type") not in {"PageBreak"}]
    results = {"block count": len(observed) == len(expected)}
    roles = {"heading":{"Title"},"paragraph":{"Text","NarrativeText","UncategorizedText"},
             "code":{"CodeSnippet"},"table":{"Table"},"list_item":{"ListItem"},
             "caption":{"FigureCaption"}}
    targets = {g["note_key"]: "#"+e.get("note_id","") for g,e in zip(expected,observed) if g.get("note_body")}
    for i,(gold,e) in enumerate(zip(expected,observed)):
        prefix = f"block {i+1} "
        meta = e.get("metadata",{}) if reference else e
        if "type" in gold:
            results[prefix+"role"] = e["type"] in (roles.get(gold["type"],set()) if reference else {gold["type"]})
        if "text" in gold:
            actual = e.get("text","").replace("\r\n","\n")
            if gold.get("note_ref"):
                actual = re.sub(r"(?<= )\d+(?=\.$)", "{note}", actual)
            if gold.get("type") == "code":
                actual = actual.removesuffix("\n")
            results[prefix+"text"] = actual == gold["text"]
        if "level" in gold or "list_level" in gold:
            if "level" in gold:
                value = meta.get("category_depth", -1)+1 if reference else e.get("level")
                results[prefix+"heading level"] = value == gold["level"]
            else:
                results[prefix+"list depth"] = meta.get("category_depth" if reference else "list_level") == gold["list_level"]
        if "part" in gold and not reference:
            results[prefix+"source part"] = e.get("part") == gold["part"]
        if gold.get("quote"):
            results[prefix+"quoted paragraph"] = meta.get("quote_depth",0) >= 1
        for key in ("properties","checked","admonition","note_ref","note_body","list_id"):
            if key in gold:
                results[prefix+key] = meta.get(key) == gold[key]
        if gold.get("note_ref"):
            results[prefix+"note target"] = meta.get("note_targets",[]) == [targets.get(gold["note_key"])]
        if gold.get("image_alt"):
            results[prefix+"authored image description"] = bool(meta.get("image_alt")) if not reference else e.get("type") == "Image"
        if "links" in gold:
            links = (list(zip(meta.get("link_texts") or [],meta.get("link_urls") or [])) if reference else
                     [(r["text"],r["href"]) for r in e.get("runs",[]) if r.get("href")])
            results[prefix+"links"] = [list(pair) for pair in links] == gold["links"]
        for mark,val in gold.get("marks",{}).items():
            if reference:
                tags = {"italic":"i","bold":"b","strikethrough":"s","code":"code"}
                styled = "".join(s for s,t in zip(meta.get("emphasized_text_contents") or [],meta.get("emphasized_text_tags") or []) if t == tags[mark])
            else:
                styled = "".join(r["text"] for r in e.get("runs",[]) if mark in r.get("marks",[]))
            results[prefix+mark] = styled == val
        if "rows" in gold:
            if reference:
                dom = BeautifulSoup(meta.get("text_as_html",""), "html.parser")
                table = dom.find("table")
                trs = [r for r in dom.find_all("tr") if r.find_parent("table") is table]
                rows, spans, nested = [], [], []
                for ri,tr in enumerate(trs):
                    cells = tr.find_all(["td","th"],recursive=False)
                    rows.append([c.get_text() for c in cells])
                    for ci,c in enumerate(cells):
                        if c.has_attr("rowspan") or c.has_attr("colspan"):
                            spans.append([ri,ci,int(c.get("rowspan",1)),int(c.get("colspan",1))])
                        for sub in c.find_all("table"):
                            nested.append({"row":ri,"column":ci,"rows":[[x.get_text() for x in r.find_all(["td","th"],recursive=False)] for r in sub.find_all("tr")]})
            else:
                rows = e.get("rows",[])
                spans = [[s["row"],s["column"],s.get("rowspan",1),s.get("colspan",1)] for s in e.get("cell_structure",[]) if "rowspan" in s or "colspan" in s]
                nested = e.get("nested_tables",[])
            results[prefix+"cell matrix"] = rows == gold["rows"]
            if "spans" in gold:
                results[prefix+"cell spans"] = spans == gold["spans"]
            if "nested" in gold:
                results[prefix+"nested tables"] = nested == gold["nested"]
    return results
