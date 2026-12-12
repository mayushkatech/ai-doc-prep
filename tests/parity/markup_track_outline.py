"""Source-written Org and reStructuredText specimens and their independent labels."""
from dataclasses import replace

from fixtures import Case, PairedCase
from interactions import build as interact
from literals import FIELDS
from markup_track import block, grid


def section(s, mark="="):
    return s+"\n"+mark*len(s)


def rst_table(rows):
    widths = [max(len(c) for c in col) for col in zip(*rows)]
    border = "+"+"+".join("-"*(w+2) for w in widths)+"+"
    lines=[border]
    for row in rows:
        lines.extend(["|"+"|".join(" "+c.ljust(w)+" " for c,w in zip(row,widths))+"|",border])
    return "\n".join(lines)


def native(fmt,g,v,i):
    org=fmt=="ORG"
    uri="https://example.org/ledger/"+v
    if g==0:
        title="TODO [#A] "+v if org else v
        return ("* "+title if org else "="*len(v)+"\n"+section(v), [block(title,"heading",level=1)])
    if g==1:
        if org:
            return f"* Ledger {v}\n:PROPERTIES:\n:OWNER: {v}\n:END:\n\nBody {v}", [
                block("Ledger "+v,"heading",properties={"owner":v}),block("Body "+v)]
        return section("Ledger "+v)+"\n\n"+section(v,"-"), [block("Ledger "+v,"heading",level=1),block(v,"heading",level=2)]
    if g==2:
        if org:
            return "#+BEGIN_SRC text\n,* "+v+"\n#+END_SRC", [block("* "+v,"code")]
        return "Example::\n\n    first "+v+"\n      tail", [block("Example:"),block("first "+v+"\n  tail","code")]
    if g==3:
        if org:
            return f"* Tasks {v}\n- [X] Done {v}\n- [ ] Open {v}", [
                block("Tasks "+v,"heading"),block("Done "+v,"list_item",checked=True),block("Open "+v,"list_item",checked=False)]
        name = f"alias{i}"
        return f"Visit |{name}|.\n\n.. |{name}| replace:: {v}",[block("Visit "+v+".")]
    if g==4:
        if org:
            return f"| Item | ID |\n|------+----|\n| Row | {v} |",[grid([["Item","ID"],["Row",v]])]
        return f"`{v} <target{i}_>`_\n\n.. _target{i}: {uri}",[block(v,links=[[v,uri]])]
    if g==5:
        if org:
            return f"[[{uri}][{v}]]",[block(v,links=[[v,uri]])]
        return f"Before {v}\n\n.. note::\n\n   Ledger {v}\n\nAfter {v}",[block("Before "+v),block("Note"),block("Ledger "+v,admonition="note"),block("After "+v)]
    if g==6:
        if org:
            return f"Authority {v} [fn:n{i}].\n\n[fn:n{i}] Note {v}.", [
                block(f"Authority {v} {{note}}.", note_ref=True,note_key=i),block(f"Note {v}.",note_body=True,note_key=i)]
        span = "+-----------------+\n| Combined header |\n+--------+--------+\n| "+v+"| Amount |\n+--------+--------+"
        return span,[grid([["Combined header"],[v,"Amount"]],spans=[[0,0,1,2]])]
    if g==7:
        if org:
            return f"* Task {v}\nSCHEDULED: <2024-03-07 Thu>",[block("Task "+v,"heading"),block("SCHEDULED: <2024-03-07 Thu>")]
        return f":Owner: First {v}\n        Second {v}",[block(f"Owner: First {v} Second {v}")]
    if g==8:
        if org:
            return f"- Term {v} :: Value {v}",[block(f"Term {v}: Value {v}")]
        return f"1. Item {v}\n\n   Continuation {v}",[block(f"Item {v} Continuation {v}","list_item")]
    if g==9:
        if org:
            return f"#+BEGIN_EXAMPLE\n*{v}*\n#+END_EXAMPLE",[block("*"+v+"*","code")]
        return f"Use ``{v}`x`` here",[block(f"Use {v}`x here",marks={"code":v+"`x"})]
    if g==10:
        return ("* "+v if org else section(v))+"\n\n"+v,[block(v,"heading",level=1),block(v,"paragraph")]
    if g==11:
        return "- "+v+"\n\n  - child "+v,[block(v,"list_item",list_level=0),block("child "+v,"list_item",list_level=1)]
    if g==12:
        marker="=" if org else "``"
        return f"Value {marker}*{v}*{marker} east.",[block(f"Value *{v}* east.",marks={"code":"*"+v+"*"})]
    if g==13:
        return (f"Link [[{uri}][{v}]]" if org else f"Link `{v} <{uri}>`__"),[block("Link "+v,links=[[v,uri]])]
    if g==14:
        code=f"first {v}\n  last {v}"
        if org:
            return "#+BEGIN_EXAMPLE\n"+code+"\n#+END_EXAMPLE\n\nAfter "+v,[block(code,"code"),block("After "+v)]
        return ".. code:: text\n\n    "+code.replace("\n","\n    ")+"\n\nAfter "+v,[block(code,"code"),block("After "+v)]
    if g==15:
        rows=[["A","B","C"],["West","",v]]
        return ("| A | B | C |\n|---+---+---|\n| West | | "+v+" |" if org else rst_table(rows)),[grid(rows)]
    if g==16:
        return f"Before {v}\n\n-----\n\nAfter {v}",[block("Before "+v),block("After "+v)]
    if g in (17,19):
        first=v if g==17 else "Start "+v
        return f"- {first}\n- {v}",[block(first,"list_item"),block(v,"list_item")]
    marker="/" if org else "*"
    return f"West {marker}Café {v}{marker} east.",[block(f"West Café {v} east.",marks={"italic":"Café "+v})]


def build(key,n):
    fmt=key.split("-")[0]
    def writer(units,alternate=False):
        parts, facts = [],[]
        definitions=[]
        for i,(target,v) in enumerate(units,1):
            sample,expected = native(fmt,(n-1)//8,v,i) if target else (v,[block(v)])
            if fmt=="ORG" and target and 49<=n<=56:
                sample, definition=sample.split("\n\n",1)
                definitions.append(definition)
            parts.append(sample)
            facts.extend(expected)
        # Footnote definitions are rendered together at the end of a document.
        facts = [f for f in facts if not f.get("note_body")] + [f for f in facts if f.get("note_body")]
        src="\n\n".join(parts+definitions)
        if alternate:
            # A separately serialized source uses CRLF and native format comments.
            comment = "# Exported ledger" if fmt=="ORG" else ".. Exported ledger"
            src=(comment+"\n\n"+src).replace("\n","\r\n")
        return Case(key,src.encode(),"markup-blocks",facts)
    if n<=160:
        return interact(key,writer)
    if 161<=n<=176:
        lines = [k+": "+v for k,v in FIELDS[n]]
        # An explicit line break is needed for the wrapped code; the source
        # anchor keeps its final hyphen and continuation in the same field.
        if n==173:
            src = "#+BEGIN_EXAMPLE\n"+lines[0]+"\n#+END_EXAMPLE" if fmt=="ORG" else ".. code:: text\n\n    "+lines[0].replace("\n","\n    ")
            return Case(key,src.encode(),"markup-blocks",[block(lines[0],"code")])
        return writer([(False,v) for v in lines])
    if n in (191,192):
        filename="ledger."+fmt.lower()
        if n==191:
            return PairedCase(key,{p:replace(writer([(False,val)]),filename=filename)
                                   for p,val in [("first","North 47"),("second","South 58")]})
        doc=writer([(False,f"Entry {i:03} amount {i:03}") for i in range(1,126)])
        return PairedCase(key,{"canonical":replace(doc, filename=filename),"preview":replace(doc, filename=filename,endpoint="convert")})
    if 177<=n<=184:
        org=fmt=="ORG"
        url="https://example.org/ledger"
        if n in (177,183):
            val="</pre>" if n==177 else "Total\n- literal"
            src="#+BEGIN_EXAMPLE\n"+val+"\n#+END_EXAMPLE" if org else ".. code:: text\n\n    "+val.replace("\n","\n    ")
            facts=[block(val,"code")]
        elif n==178:
            src="* An /important/ heading" if org else section("An *important* heading")
            facts=[block("An important heading","heading",level=1,marks={"italic":"important"})]
        elif n==179:
            src=f"#+BEGIN_QUOTE\nVisit [[{url}][Ledger]].\n#+END_QUOTE" if org else f"    Visit `Ledger <{url}>`__."
            facts=[block("Visit Ledger.",links=[["Ledger",url]],quote=True)]
        elif n==180:
            src=f"[[{url}][Café]] and Café." if org else f"`Café <{url}>`__ and Café."
            facts=[block("Café and Café.",links=[["Café",url]])]
        elif n==181:
            rows=[["A","B"],["West","17"],["East","x"*4096+"END"]]
            src=("\n".join("| "+" | ".join(row)+" |" for row in rows) if org else rst_table(rows))
            facts=[grid(rows)]
        elif n==182:
            src=("#+CAPTION: Map Ledger\n#+ATTR_HTML: :alt Map Ledger\n[[file:map.png]]" if org else
                 ".. figure:: map.png\n   :alt: Map Ledger\n\n   Map Ledger")
            facts=[block("Map Ledger",image_alt=True),block("Map Ledger","caption")]
        else:
            src="* Parent\n\n-----\n\n** Child" if org else section("Parent")+"\n\n-----\n\n"+section("Child","-")
            facts=[block("Parent","heading",level=1),block("Child","heading",level=2)]
        return Case(key,src.encode(),"markup-blocks",facts)
    raise ValueError(key)
