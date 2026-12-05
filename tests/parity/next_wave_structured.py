"""Source-authored JSON, line-delimited JSON, XML and plain-text fixtures."""

import json
from dataclasses import replace
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED

from fixtures import PairedCase, archive


def quoted(value):
    return json.dumps(value, ensure_ascii=False)


def member(name, raw, expected=None):
    pointer = "/" + name.replace("~", "~0").replace("/", "~1")
    label = {"type": "record", "pointer": pointer,
             "text": f"{name}: {raw if expected is None else expected}"}
    return f"{quoted(name)}:{raw}", label


def json_units(group, marker):
    if group == 0:
        return [member("", '{"slot":"West"}', '{"slot": "West"}'),
                member("route", '{"slot":"East"}', '{"slot": "East"}')]
    if group == 1:
        token = "9223372036854775847"
        return [member("numeric", token), member("literal", quoted(token))]
    if group == 2:
        return [member("calibrated", "-1.2300E+007"), member("rounded", "-12300000.0")]
    if group == 3:
        return [member("Caf\u00e9", quoted("Precomposed")),
                member("Cafe\u0301", quoted("Combining"))]
    if group == 4:
        return [member("revision", '{"previous":{"approved":false}}', '{"previous": {"approved": false}}'),
                member("revision", quoted("Current approval"))]
    if group == 5:
        return [member("pct%2F/~key", quoted(marker)), member("pct//~key", quoted("Alternate"))]
    if group == 6:
        return [member("1", quoted("Object member")),
                member("list", '[null,"Array slot"]', '[null, "Array slot"]')]
    if group == 7:
        return [member("form", r'"\f"', quoted("\f")),
                member("backspace", r'"\b"', quoted("\b")), member("literal", quoted(r"\f"))]
    if group == 8:
        return [member("reported", quoted("Inside\ufeffHere")), member("after", quoted(marker))]
    if group == 9:
        return [member("printed", quoted('{"mode":"quoted"}')), member("record", '{"mode":"object"}', '{"mode": "object"}')]
    if group == 10:
        return [member("west", "1234567890123456789012345678947"),
                member("east", "1234567890123456789012345678948")]
    return [member("export", '{"type":"Title","text":"Printed title"}', '{"type": "Title", "text": "Printed title"}'),
            member("following", quoted(marker))]


def json_source(group, variant, marker, *, alternate=False):
    units = json_units(group, marker)
    if group == 9 and variant == 0:
        raw = quoted('{"mode":"quoted"}')
        return raw.encode(), [{"type": "record", "pointer": "", "text": raw}]
    groups = [
        units,
        [units[0], member("near", quoted("Dispatch A41")), *units[1:]],
        [*units, units[-1], member("after", quoted(marker))],
        units,
        [*units, member("after", quoted(marker)), member("final", "false")],
        [member("preview", quoted("Ignore a differently owned label")), *units],
        [member("padding", quoted("A" * 4093)), *units, member("after", quoted(marker))],
        [member("first/label", quoted("A47")), *units, member("second~label", quoted("A48"))],
    ]
    seq = groups[variant]
    source = "{" + (",\n " if alternate else ",").join(raw for raw, _ in seq) + "}"
    encoding = "utf-16-be" if group == 8 else "utf-8"
    data = source.encode(encoding)
    if group == 8:
        data = b"\xfe\xff" + data
    return data, [expected for _, expected in seq]


def jsonl_source(group, variant, marker, *, alternate=False):
    regular = quoted(marker)
    invalid = frozenset({"{", "broken:", "NaN"})
    if group == 0:
        records = [regular, "{", '{"item":"47"}', "broken:", '{"item":"48"}', "NaN"]
    elif group == 1:
        records = [regular, "  \t  ", "[]", '{"after":true}']
    elif group == 2:
        records = ["null", "false", "0", '""', regular]
    elif group == 3:
        records = ["{", regular, regular, '{"end":true}']
    elif group == 4:
        records = [regular, '"After \U0001f642"']
    elif group == 5:
        invalid |= {'{"one":true} {"two":true}'}
        records = [regular, '{"one":true} {"two":true}', '{"next":false}']
    elif group == 6:
        records = ['{"ref":[null,null,"third"]}', "{}", '"third"']
    elif group == 7:
        records = [r'"One\r\nTwo"', r'"Three\u2028Four"', regular]
    elif group == 8:
        invalid |= {"{bad1", "{bad2"}
        records = [regular, "{bad1", '{"slot":"47"}', "{bad2", '{"slot":"48"}']
    elif group == 9:
        records = [regular] + [""] * 36 + ['{"number":1234567890123456789012.34567,"flag":"A"}']
    elif group == 10:
        records = ['{"zone":"West","zone":"East"}', '{"zone":"North"}', regular]
    else:
        records = ["{", '{"slot":"A"}', '{"slot":"B"}', regular]

    if variant == 1:
        records[1:1] = ['{"note":"Dispatch A41"}']
    elif variant == 2:
        records.extend([regular, regular])
    elif variant == 4:
        records.extend(["", '{"phase":' + quoted(marker) + '}'])
    elif variant == 5:
        records.insert(0, '{"old":"Draft line"}')
    elif variant == 6:
        records[-1:-1] = [quoted("X" * 4120), '"Boundary line"']
    elif variant == 7:
        records = ['{"first":{"slot":"47"}}', *records, '{"last":{"slot":"49"}}']
    ending = "\r\n" if alternate else "\n"
    source = ending.join(records)
    if group != 4:
        source += ending
    data = b"\xfe\xff" + source.encode("utf-16-be") if group == 4 else source.encode()
    expected = [{"type": "record", "line": i, "text": row}
                for i, row in enumerate(records, 1) if row.strip() and row not in invalid]
    skipped = [i for i, row in enumerate(records, 1) if row in invalid]
    return data, expected, skipped


def xml_units(group, marker):
    def leaf(path, text, **fields):
        return {"type": "field", "xml_path": path, "text": text, **fields}

    base = "/report[1]/unit[1]"
    x, y = "urn:warehouse:north", "urn:warehouse:south"
    if group == 0:
        raw = f'<item xmlns:a="{x}" a:code="47">North</item><item xmlns:a="{y}" a:code="48">South</item>'
        wanted = [leaf(base + "/item[1]", "North", attributes={"{"+x+"}code": "47"}),
                  leaf(base + "/item[2]", "South", attributes={"{"+y+"}code": "48"})]
    elif group == 1:
        uri = "https://example.invalid/warehouse/slot"
        raw = f'<a:item xmlns:a="{uri}" a:code="47">Stock</a:item>'
        wanted = [leaf(base + "/{" + uri + "}item[1]", "Stock", attributes={"{"+uri+"}code":"47"})]
    elif group == 2:
        raw = '<item xml:space="preserve">  <keep>  A </keep><drop xml:space="default">  <id>47</id>  </drop></item>'
        space = "{http://www.w3.org/XML/1998/namespace}space"
        wanted = [leaf(base + "/item[1]", "  ", xml_content="text"),
                  leaf(base + "/item[1]/keep[1]", "  A "),
                  leaf(base + "/item[1]/drop[1]", json.dumps({space: "default"}),
                       xml_content="attributes", attributes={space: "default"}),
                  leaf(base + "/item[1]/drop[1]/id[1]", "47")]
    elif group == 3:
        raw = '<item><![CDATA[Depot </>]]> &amp; gate<id>47</id> / exit</item>'
        wanted = [leaf(base + "/item[1]", "Depot </> & gate"), leaf(base + "/item[1]/id[1]", "47"),
                  {"type": "paragraph", "xml_path": base + "/item[1]", "xml_content": "tail", "text": " / exit"}]
    elif group == 4:
        raw = f'<a:item xmlns:a="{x}">47</a:item><a:item xmlns:a="{x}/">48</a:item>'
        wanted = [leaf(base + "/{" + x + "}item[1]", "47"), leaf(base + "/{" + x + "/}item[1]", "48")]
    elif group == 5:
        raw = '<item flag="A&#x9;B&#xA;C\nD">Route</item>'
        wanted = [leaf(base + "/item[1]", "Route", attributes={"flag":"A\tB\nC D"})]
    elif group == 6:
        raw = '<Entr\u00e9e>R\u00e9gion de Montr\u00e9al</Entr\u00e9e>'
        wanted = [leaf(base + "/Entr\u00e9e[1]", "R\u00e9gion de Montr\u00e9al")]
    elif group == 7:
        raw = f'<item xmlns="{x}" xmlns:n="{x}" code="47" n:code="48">Region</item>'
        wanted = [leaf(base + "/{" + x + "}item[1]", "Region", attributes={"code":"47","{"+x+"}code":"48"})]
    elif group == 8:
        raw = '<item/><item>47</item><item> </item><item>47</item>'
        wanted = [leaf(base + f"/item[{i}]", text) for i, text in enumerate(["", "47", "", "47"], 1)]
    elif group == 9:
        raw = '<item code="0047"><code>47</code></item>'
        wanted = [leaf(base + "/item[1]", '{"code": "0047"}', xml_content="attributes"),
                  leaf(base + "/item[1]/code[1]", "47")]
    elif group == 10:
        raw = '<item>Before<?collector phase=final?> &amp; after</item>'
        wanted = [leaf(base + "/item[1]", "Before & after")]
    else:
        raw = '<item incomplete="true">Expected controlled failure'
        wanted = []
    return raw, wanted


def xml_source(group, variant, marker, *, alternate=False):
    raw, expected = xml_units(group, marker)
    wrapper_open, wrapper_close = "<unit>", "</unit>"
    if variant == 1:
        raw += "<near>Dispatch A41</near>"
        expected.append({"type":"field", "xml_path":"/report[1]/unit[1]/near[1]", "text":"Dispatch A41"})
    elif variant == 2:
        duplicate = [dict(label, xml_path=label["xml_path"].replace("/unit[1]", "/unit[2]")) for label in expected]
        raw += wrapper_close + wrapper_open + raw
        expected.extend(duplicate)
    elif variant == 4:
        raw += "<following>After scope</following>"
        expected.append({"type":"field", "xml_path":"/report[1]/unit[1]/following[1]", "text":"After scope"})
    elif variant == 5:
        raw = "<!-- Archived label -->" + raw
    elif variant == 6:
        raw = "<!--" + "A" * 4093 + "-->" + raw
    elif variant == 7:
        raw += "</unit><unit><near>Other owner</near>"
        expected.append({"type":"field", "xml_path":"/report[1]/unit[2]/near[1]", "text":"Other owner"})
    if group != 11:
        raw += f"<sentinel>{escape(marker)}</sentinel>"
        owner = 2 if variant in {2, 7} else 1
        expected.append({"type":"field", "xml_path":f"/report[1]/unit[{owner}]/sentinel[1]", "text":marker})
    encoding = "ISO-8859-1" if group == 6 else "UTF-8"
    if alternate:
        encoding = "UTF-16"
    source = f'<?xml version="1.0" encoding="{encoding}"?><report>{wrapper_open}{raw}{wrapper_close}</report>'
    return source.encode(encoding), expected


def txt_source(group, variant, marker, *, alternate=False):
    blocks = [
        [f"Transport note\n{marker}\ufeffinside", "Footer"],
        ["One\u2028Two\u2029Three", marker],
        ["L" * 512 + "\t\nShort", marker],
        ["Opening label", marker],
        ["Stage A\rStage A\rStage C", marker],
        ["Symbol \u2764\ufe0f", "Separate accent e\u0301", marker],
        ["\u200f\u0627\u0644\u0645\u062e\u0632\u0646 A47", marker],
        ['{"status":"Printed text"}\nLiteral heading text', marker],
        ["Written label\n\u202f\n  Indented payload", marker],
        ["G" * 8191 + "\u00e9tude", marker],
        ["Warehouse register\nNorth route", "Warehouse register\nSouth route", marker],
        [f"Approved by {marker}", "Signature\nJose\u0301"],
    ][group]
    if variant == 1:
        blocks[1:1] = ["Dispatch A41"]
    elif variant == 2:
        blocks.append(blocks[0])
    elif variant == 4:
        blocks.extend(["End of selected scope", "Remaining text"])
    elif variant == 5:
        blocks.insert(0, "An ordinary source note mentioning a rejected draft")
    elif variant == 6:
        blocks.insert(0, "A" * 4094 + "\u00e9")
    elif variant == 7:
        blocks = ["First section\nIssue 47", *blocks, "Second section\nIssue 48"]
    source = ("\r\n\r\n" if alternate else "\n\n").join(blocks)
    if group == 3:
        source = "\f" + source
    encoding = "utf-8-sig" if group == 0 else "utf-8"
    if alternate:
        encoding = "utf-16"
    return source.encode(encoding), [{"type": "paragraph", "text": value} for value in blocks]


SOURCES = {"JSON": json_source, "JSONL": jsonl_source, "XML": xml_source, "TXT": txt_source}


def build(key):
    from next_wave import specimen

    fmt, number = key.split("-")
    number = int(number)
    group, probe = divmod(number - 205, 8)
    application = group >= 12
    group %= 12
    source = SOURCES[fmt]
    subject = f"{fmt} checklist {205 + group * 8} group"
    invalid_xml = fmt == "XML" and group == 11

    def prepare(*, alternate=False, marker="Dispatch A47"):
        variant = 4 if application else probe
        data, projection, *recovery = source(group, variant, marker, alternate=alternate)
        options = {"projection": projection}
        if invalid_xml:
            options = {"error": [422, "damaged"]}
        elif not (recovery and recovery[0]):
            if fmt in {"XML", "TXT"}:
                options["shared"] = [marker]
            elif fmt == "JSON":
                tokens = ["West", "literal", "calibrated", "Combining", "Current approval",
                          "Alternate", "Array slot", "backspace", "Inside", "mode", "west", "Printed title"]
                options["shared"] = [tokens[group]]
            else:
                tokens = {1: marker, 2: marker, 4: "After", 6: "third", 7: marker,
                          9: "flag", 10: "North"}
                options["shared"] = [tokens[group]]
        case = specimen(key, data, subject, f"Independently labelled {fmt} source", **options)
        if invalid_xml:
            return replace(case, status="failed")
        if recovery and recovery[0]:
            diagnostics = [f"Skipped invalid JSON on source line {line}." for line in recovery[0]]
            case.gold["warnings"] = diagnostics
            return replace(case, status="partial")
        return case

    primary = prepare()
    if application:
        return workflow(key, fmt.lower(), probe, primary, prepare)
    if probe == 3:
        return PairedCase(key, {"original": primary, "alternate": prepare(alternate=True)})
    return primary


def zip_projection(key, children, *, prelude=(), workspace_check=None):
    from next_wave import specimen

    payloads, expected, warnings = [], [], []
    if prelude:
        payloads.append(("body.txt", "\n\n".join(prelude).encode(), ZIP_DEFLATED))
        expected.extend({"type": "paragraph", "text": text, "source_path": ["body.txt"]} for text in prelude)
    for path, case in children:
        payloads.append((path, case.data, ZIP_DEFLATED))
        expected.extend(dict(label, source_path=[path]) for label in case.gold.get("projection", []))
        warnings.extend(f"{path}: {detail}" for detail in case.gold.get("warnings", []))
        if case.status == "failed":
            cause = "The file is empty." if "empty" == case.gold["error"][1] else "Unable to read xml content (ParseError)."
            warnings.append(f"{path} ({case.gold['error'][1]}): {cause}")
    if prelude:
        close = "CONFIRMED-FINAL"
        payloads.append(("acknowledgment.txt", close.encode(), ZIP_DEFLATED))
        expected.append({"type": "paragraph", "text": close, "source_path": ["acknowledgment.txt"]})
    options = {"projection": expected, "format": "zip", "warnings": warnings}
    if workspace_check:
        options["workspace"] = dict(workspace_check, element_count=len(expected))
    case = specimen(key, archive(payloads), "Structured workflow with archive-local ownership",
                    "Python zipfile and independent structured bytes", **options)
    return replace(case, filename=key + ".zip", status="partial" if warnings else "complete",
                   endpoint="workspace" if workspace_check else "document")


def workflow(key, extension, probe, primary, make):
    from next_wave import specimen

    child = "delivery/report." + extension
    invalid = primary.status == "failed"
    valid_xml = specimen(key, b"<report><signed>Dispatch A47</signed></report>", "Complete independent witness",
                         "Literal XML",
                         projection=[{"type": "field", "text": "Dispatch A47", "xml_path": "/report[1]/signed[1]"}])
    alternate = make(marker="Dispatch A48")
    if probe == 0:
        nested = zip_projection(key, [(child, primary), ("archive/report." + extension, valid_xml if invalid else alternate)])
        return PairedCase(key, {"direct": primary, "nested": nested})
    if probe == 1:
        rejected = specimen(key, b"", "Empty initial member", "Explicit empty upload", error=[422, "empty"])
        return zip_projection(key, [("omitted.txt", replace(rejected, status="failed")), (child, primary),
                                    ("completed.xml", valid_xml)] if invalid else
                              [("omitted.txt", replace(rejected, status="failed")), (child, primary)],
                              prelude=["Ordinary archive cover"])
    if probe == 2:
        preview = replace(make(), endpoint="convert")
        preview.gold["shared"] = []
        if not invalid:
            preview.gold["html_visible"] = [preview.gold["projection"][-1]["text"]]
        return PairedCase(key, {"canonical": primary, "convert": preview})
    if probe in {3, 4}:
        if probe == 3:
            prelude = [f"Checklist section {i:03}" for i in range(1, 121)]
            preview_count = 120
        else:
            prelude = ["Opening notice", "A" * (256 * 1024), "Prior completed entry"]
            preview_count = 1
        children = [(child, primary)]
        if invalid:
            children.append(("completion.xml", valid_xml))
        late = "Dispatch A47" if invalid else "CONFIRMED-FINAL"
        return zip_projection(key, children, prelude=prelude, workspace_check={
            "preview_count": preview_count, "included": [prelude[0]], "late": [late],
        })
    if probe == 5:
        alias = replace(make(), filename="Approved Export." + extension.upper())
        if not invalid:
            alias.gold["source"] = alias.filename
        return PairedCase(key, {"original": primary, "alias": alias})
    if probe == 6:
        second = valid_xml if invalid else alternate
        return PairedCase(key, {"first": primary, "second": replace(second, filename=primary.name)})
    if invalid:
        return PairedCase(key, {"rejected": primary, "next": replace(valid_xml, filename=primary.name)})
    rejected = specimen(key, b"", "Empty upload before complete input", "Explicit empty upload", error=[422, "empty"])
    return PairedCase(key, {"rejected": replace(rejected, status="failed"), "next": primary})


RECIPES = {f"{fmt}-{number}": build for fmt in SOURCES for number in range(205, 397)}
