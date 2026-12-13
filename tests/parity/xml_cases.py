"""XML source locations are declared with each hand-authored markup fragment."""

from xml.dom.minidom import parseString

from fixtures import Case
from interactions import build


def feature(g, v):
    # Each labelled item names its path below <entry>, lexical role and value.
    def node(path, value, role="text", attrs=None):
        return [path, role, value, attrs or {}]
    a, b = "West " + v, "East " + v
    namespace = 'xmlns:a="urn:west" xmlns:b="urn:east"'
    if g == 0:
        return f'<part {namespace}><a:id>{a}</a:id><b:id>{b}</b:id></part>', [
            node("/part[1]/{urn:west}id[1]", a), node("/part[1]/{urn:east}id[1]", b)]
    if g in (1, 2, 9):
        inner = "<blank/>" if g == 2 else f"<child>{v}</child>"
        tail = f"&#x3A9;{b}" if g == 9 else b
        return a + inner + tail, [node("", a),
            node("/blank[1]", "", "empty") if g == 2 else node("/child[1]", v),
            node("", "Ω" + b if g == 9 else b, "tail")]
    if g == 3:
        return f'<part code="{a}">{b}</part>', [node("/part[1]", b, attrs={"code": a})]
    if g == 4:
        return f'<part xml:space="preserve">  {a} <child>{v}</child> {b}  </part>', [
            node("/part[1]", "  " + a + " ", attrs={"{http://www.w3.org/XML/1998/namespace}space":"preserve"}),
            node("/part[1]/child[1]", v), node("/part[1]", " " + b + "  ", "tail")]
    if g == 5:
        return f"<![CDATA[<tag>{v}</tag>]]>", [node("", f"<tag>{v}</tag>")]
    if g == 6:
        return f'<part xmlns="urn:west">{a}<id xmlns="">{b}</id></part>', [
            node("/{urn:west}part[1]", a), node("/{urn:west}part[1]/id[1]", b)]
    if g == 7:
        return f'<part xmlns:x="urn:ledger" xmlns:y="urn:ledger"><x:id>{a}</x:id><y:id>{b}</y:id></part>', [
            node("/part[1]/{urn:ledger}id[1]", a), node("/part[1]/{urn:ledger}id[2]", b)]
    if g == 8:
        return f"<first>{a}</first><?audit DECOY?><last>{b}</last>", [node("/first[1]", a), node("/last[1]", b)]
    if g == 19:
        return f"<label>{a}<nested><label>{b}</label></nested></label>", [
            node("/label[1]", a), node("/label[1]/nested[1]/label[1]", b)]
    fields = {
        10: [("north", v), ("south", v)], 11: [("code", a), ("Code", b)],
        12: [("value", v + r"\nEnd")], 13: [("value", v + "\nEnd")],
        14: [("value", '"000' + v[-2:] + '"')], 15: [("value", "<node>" + v + "</node>")],
        16: [("long", "x" * (4096-len(v)) + v), ("short", v[-1])],
        17: [("Z", a), ("A", v), ("M", b)],
        18: [("regular", "A " + v), ("nonbreaking", "A\u00a0" + v)],
    }[g]
    from xml.sax.saxutils import escape
    return "".join(f"<{k}>{escape(s)}</{k}>" for k,s in fields), [node(f"/{k}[1]",s) for k,s in fields]


def xml_case(n):
    key, group = f"XML-{n:03}", (n-1)//8
    def writer(units, alternate=False):
        pieces, facts = [], []
        for i,(target, value) in enumerate(units, 1):
            frag, items = feature(group, value) if target else (value, [["", "text", value, {}]])
            pieces.append("<entry>" + frag + "</entry>")
            facts.extend([[f"/ledger[1]/entry[{i}]" + path, role, s, attrs] for path,role,s,attrs in items])
        xml = "<ledger>" + "".join(pieces) + "</ledger>"
        data = parseString(xml).toxml(encoding="utf-16") if alternate else xml.encode()
        return Case(key, data, "xml-facts", facts)
    if n <= 160:
        return build(key, writer)
    if n == 177:
        return Case(key, b"<ledger><bad></ledger>", "error", [422, "damaged"], "failed")
    if n == 178:
        return Case(key, b'<ledger xmlns:a="urn:a" xmlns:b="urn:b"><a:id b:id="A047">B048</a:id></ledger>',
                    "xml-facts", [["/ledger[1]/{urn:a}id[1]", "text", "B048", {"{urn:b}id": "A047"}]])
    if n == 180:
        return Case(key, b"<ledger><empty/><end>Tail</end></ledger>", "xml-facts",
                    [["/ledger[1]/empty[1]", "empty", "", {}], ["/ledger[1]/end[1]", "text", "Tail", {}]])
    if n == 179:
        return Case(key, "<ledger><A>Latin</A><Α>Greek</Α></ledger>".encode(), "xml-facts",
                    [["/ledger[1]/A[1]", "text", "Latin", {}], ["/ledger[1]/Α[1]", "text", "Greek", {}]])
    values = {182: ["AB\u200d01"], 183: ["000" + "1234567890" * 5], 184: ['{"nested": "literal"}']}
    entries = [f"Anchor {i}" for i in range(1,10002)] if n == 181 else values[n]
    return writer([(False, s) for s in entries])


def check(case, elements, reference):
    if not reference:
        observed = [[e.get("xml_path"), e.get("xml_content"), e["text"], e.get("attributes", {})] for e in elements]
        return {"ordered XML roles, paths, text and attributes": observed == case.gold}
    result = {"ordered XML values": [e["text"] for e in elements] == [r[2] for r in case.gold]}
    # Local node names, namespace identity and attribute ownership require structural evidence.
    group = (int(case.id[-3:])-1)//8
    if group in {0, 3, 6, 7, 10, 11, 19} or case.id in {"XML-178","XML-179","XML-180"}:
        result["XML owner paths"] = [e.get("metadata", {}).get("xml_path") for e in elements] == [r[0] for r in case.gold]
    return result
