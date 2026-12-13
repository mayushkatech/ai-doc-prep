"""Numbered document conversion campaign beginning at case 1005."""

import json
from dataclasses import replace
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from hashlib import sha256
from zipfile import ZIP_DEFLATED

import next_wave
from api_cases import FORMATS
from bs4 import BeautifulSoup
from fixtures import Case, PairedCase, archive
from source_facts import offsets
from wave_405 import email_bytes, html_ids, zip_bytes
from wave_405 import native as native_405
from wave_605 import export_text_matches
from wave_605 import native as native_605
from wave_805 import native as native_805

KIND = "campaign-wave"
FIRST, LAST = 1005, 2004
WAVE_SIZE, HOLDOUTS = 200, 40
STARTS = tuple(range(FIRST, LAST + 1, WAVE_SIZE))
PILOT_LAST = 1014
AUTHORED_LAST = LAST
BEFORE = "Intake register starts here."
AFTER = "Intake register closes here."


def planned(start=None):
    numbers = range(FIRST, LAST + 1) if start is None else range(start, start + WAVE_SIZE)
    return tuple(f"{fmt}-{number}" for fmt in FORMATS for number in numbers)


def authored():
    return {f"{fmt}-{number}" for fmt in FORMATS for number in range(FIRST, AUTHORED_LAST + 1)}


def is_holdout(number):
    return FIRST <= number <= LAST and (number - FIRST) % WAVE_SIZE >= WAVE_SIZE - HOLDOUTS


def source(native, path=()):
    data, subject, producer, gold = native
    expected = {"facts": [], "absent": []}
    expected.update({k: v for k, v in gold.items() if k not in {"status", "warning", "large_export"}})
    return {"path": list(path), "subject": subject, "producer": producer,
            "expected": expected, "input_sha256": sha256(data).hexdigest(),
            "status": gold.get("status", "complete"), "warning": gold.get("warning", "")}


def make(key, data, fmt, sources, workflow, *, endpoint="document", name=None, markers=(),
         warning="", preview_count=None, shared=(), absent=(), between=()):
    name = name or f"{key}.{fmt.lower()}"
    status = "partial" if warning or any(s["status"] == "partial" for s in sources) else "complete"
    gold = {"native_format": key.split("-")[0].lower(), "format": fmt.lower(), "source": name,
            "sources": sources, "markers": list(markers), "workflow": workflow,
            "preview_count": preview_count, "shared": list(shared)}
    if absent:
        gold["absent_in_transport"] = list(absent)
    if between:
        gold["between_sources"] = list(between)
    return Case(key, data, KIND, gold, status=status, warning=warning, filename=name, endpoint=endpoint,
                producer=" / ".join(dict.fromkeys(s["producer"] for s in sources)))


def duplicate_mail(attachments):
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = "registry@example.invalid"
    message["Subject"] = "Independent intake copies"
    message.set_content(BEFORE)
    for leaf, data in attachments:
        message.add_attachment(data, maintype="application", subtype="octet-stream", filename=leaf)
    message.set_boundary("campaign-intake-copies")
    raw = message.as_bytes()
    observed = BytesParser(policy=policy.default).parsebytes(raw)
    assert [(p.get_filename(), p.get_payload(decode=True)) for p in observed.iter_attachments()] == attachments
    return raw


def base64_forward(leaf, data):
    from base64 import b64decode

    raw = email_bytes(leaf, data)
    outer = EmailMessage(policy=policy.SMTP)
    outer["From"] = "registry@example.invalid"
    outer.set_content(BEFORE)
    outer.add_attachment(raw, maintype="message", subtype="rfc822", cte="base64", filename="record.eml")
    outer.set_boundary("campaign-forwarded-record")
    wire = outer.as_bytes()
    item, = BytesParser(policy=policy.default).parsebytes(wire).iter_attachments()
    payload, = item.get_payload()
    assert b64decode(payload.get_payload(), validate=False) == raw
    return wire


def build(key):
    fmt, suffix_number = key.split("-")
    number = int(suffix_number)
    if number >= STARTS[-1]:
        from campaign_export import build as build_export

        return build_export(key)
    if number >= STARTS[1]:
        from campaign_composition import build as build_composition

        start = STARTS[(number - FIRST) // WAVE_SIZE]
        return build_composition(key, start)
    if number > PILOT_LAST:
        from campaign_intake import build as build_intake

        return build_intake(key)
    index = number - FIRST
    suffix = fmt.lower()
    leaf = f"register.{suffix}"
    if index == 0:
        native = native_405(fmt, 0, 0)
        direct = make(key, native[0], fmt, [source(native)], "JSON and HTML projection agree",
                      shared=native[3].get("shared", ()))
        return PairedCase(key, {"canonical": direct, "convert": replace(direct, endpoint="convert")})
    if index == 1:
        native = native_605(fmt, 2, 1)
        direct = make(key, native[0], fmt, [source(native)], "Standalone and workspace full JSON agree",
                      shared=native[3].get("shared", ()))
        export_only = {**direct.gold, "shared": []}
        return PairedCase(key, {"canonical": direct, "workspace": replace(direct, endpoint="workspace", gold=export_only)})

    native = native_805(fmt, index, 0)
    data = native[0]
    if index == 2:
        paths = [f"original/{leaf}", f"certified/{leaf}"]
        return make(key, zip_bytes(*[(p, data) for p in paths]), "ZIP", [source(native, [p]) for p in paths],
                    "Identical native copies under distinct archive owners")
    if index == 3:
        paths = [f"Révision/{leaf}", f"Re\u0301vision/{leaf}"]
        return make(key, zip_bytes(*[(p, data) for p in paths]), "ZIP", [source(native, [p]) for p in paths],
                    "Distinct Unicode archive names survive the workspace", endpoint="workspace")
    if index == 4:
        first, last = f"signed.{suffix}", f"retained.{suffix}"
        wire = duplicate_mail([(first, data), ("unavailable.txt", b""), (last, data)])
        return make(key, wire, "EML", [source(native, [first]), source(native, [last])],
                    "Both attached copies survive an empty MIME sibling", warning="unavailable.txt (empty)")
    if index == 5:
        wire = zip_bytes(("mailed.eml", email_bytes(leaf, data)), (f"filed/{leaf}", data))
        return make(key, wire, "ZIP", [source(native, ["mailed.eml", leaf]), source(native, [f"filed/{leaf}"])],
                    "Peer native documents arrive by MIME and ZIP in one workspace", endpoint="workspace")
    if index == 6:
        return make(key, base64_forward(leaf, data), "EML", [source(native, ["record.eml", leaf])],
                    "Binary transfer encoding on a forwarded message")
    if index == 7:
        streamed = archive([("open.txt", BEFORE.encode(), ZIP_DEFLATED), (leaf, data, ZIP_DEFLATED),
                            ("close.txt", AFTER.encode(), ZIP_DEFLATED)], streamed=True)
        return make(key, duplicate_mail([("transmission.zip", streamed)]), "EML",
                    [source(native, ["transmission.zip", leaf])], "Streamed archive in a MIME attachment",
                    markers=[(["transmission.zip", "open.txt"], BEFORE, "before"),
                             (["transmission.zip", "close.txt"], AFTER, "after")])
    if index == 8:
        other = native_605(fmt, 0, 1)
        first, last = f"received/{leaf}", f"posted/{leaf}"
        return make(key, zip_bytes((first, data), (last, other[0])), "ZIP",
                    [source(native, [first]), source(other, [last])],
                    "Different native documents use the same leaf name", endpoint="convert")
    leading = "\n\n".join(f"Register line {i:03d}" for i in range(1, 120)).encode()
    prelude_name = "numbered-prelude.txt" if leaf == "register.txt" else "register.txt"
    return make(key, zip_bytes((prelude_name, leading), ("appendix.txt", ("é" * (128 * 1024)).encode()), (leaf, data)),
                "ZIP", [source(native, [leaf])], "Byte cutoff precedes the element cutoff by one record",
                endpoint="workspace", preview_count=119, markers=[([prelude_name], "Register line 119", "before")])


def check(case, result, reference=False):
    gold = case.gold
    if reference:
        comparable = replace(case, gold={"shared": gold["shared"]})
        return next_wave.check(comparable, result, True)

    elements = result.get("elements", [])
    checks = {"source name": result.get("source") == gold["source"]}
    previous = -1
    source_positions = []
    ranges = []
    for index, labelled in enumerate(gold["sources"], 1):
        path = labelled["path"]
        matching = [(position, element) for position, element in enumerate(elements)
                    if element.get("source_path", [])[:len(path)] == path]
        positions = [position for position, _ in matching]
        owned = []
        for _, element in matching:
            record = dict(element)
            child = record.pop("source_path", [])[len(path):]
            if child:
                record["source_path"] = child
            owned.append(record)
        expected = replace(case, gold=labelled["expected"])
        checks[f"source {index} has elements in its owner and order"] = bool(positions) and positions[0] > previous
        if positions:
            previous = positions[-1]
            source_positions.extend(positions)
            ranges.append((positions[0], positions[-1]))
        warning_owner = ": ".join(path) + ": " if path else ""
        warnings = [w[len(warning_owner):] for w in result.get("warnings", []) if w.startswith(warning_owner)]
        checks.update({f"source {index} {name}": valid for name, valid in
                       next_wave.check(expected, {"elements": owned, "warnings": warnings}).items()})
        for number, marker in enumerate(labelled["expected"].get("at_least", []), 1):
            checks[f"source {index} retains landmark {number}"] = any(
                e["type"] == marker["type"] and next(offsets(e["text"], marker["text"]), None) is not None
                for e in owned)
        if warning := labelled["warning"]:
            prefix = ": ".join([*path, warning])
            checks[f"source {index} warning retains its owner"] = any(
                prefix in item for item in result.get("warnings", []))
    for path, text, location in gold["markers"]:
        matches = [i for i, e in enumerate(elements) if e.get("source_path", []) == path and e["text"] == text]
        checks[f"ordered transport marker: {text}"] = (len(matches) == 1 and bool(source_positions) and
            (matches[0] < min(source_positions) if location == "before" else matches[0] > max(source_positions)))
    for path, text in gold.get("between_sources", []):
        matches = [i for i, e in enumerate(elements) if e.get("source_path", []) == path and e["text"] == text]
        checks[f"transport marker separates both documents: {text}"] = (
            len(matches) == 1 and len(ranges) == 2 and ranges[0][1] < matches[0] < ranges[1][0])
    for text in gold.get("absent_in_transport", []):
        checks[f"transport excludes {text}"] = all(text not in e["text"] for e in elements)
    if case.endpoint in {"workspace", "convert"}:
        workspace = result.get("workspace", {})
        markup = workspace.get("html", "") if case.endpoint == "workspace" else result.get("document_html", "")
        checks["full HTML preserves native text, table cells and owners"] = export_text_matches(markup, elements)
        nodes = BeautifulSoup(markup, "html.parser").select("body [data-id]")
        attrs = ("page", "sheet", "slide", "cell", "part", "line")
        checks["full HTML preserves source coordinates"] = len(nodes) == len(elements) and all(
            node.get(f"data-{attr}") == str(e[attr]) for node, e in zip(nodes, elements) for attr in attrs if attr in e)
        if "export_fields" in gold:
            from campaign_export import check as check_export

            checks.update(check_export(result, markup, gold["export_fields"]))
        if case.endpoint == "workspace":
            count = gold["preview_count"]
            if count == "bounded":
                count = bounded_preview_count(elements)
            prefix = elements if count is None else elements[:count]
            preview = workspace.get("preview", {})
            checks["preview is the bounded canonical prefix"] = (preview.get("elements") == prefix and
                preview.get("element_count") == len(elements))
            checks["preview HTML preserves only the expected element IDs"] = (
                html_ids(preview.get("document_html", "")) == [e["id"] for e in prefix])
    return checks


def bounded_preview_count(elements):
    delivered = len(b'{"elements":[\n')
    for index, element in enumerate(elements[:120]):
        delivered += len(json.dumps(element, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "backslashreplace"))
        if index:
            delivered += 2
        if delivered > 256 * 1024:
            return index
    return min(120, len(elements))


def native_transport_agrees(case, direct, transported):
    path = case.gold["sources"][0]["path"]
    # Only the IDs change with the surrounding elements. Reconstruct the
    # expected owner, retaining any path and format already inside the source.
    expected = []
    for element in direct.get("elements", []):
        record = {k: v for k, v in element.items() if k != "id"}
        record["source_path"] = [*path, *element.get("source_path", [])]
        record.setdefault("source_format", direct.get("format"))
        expected.append(record)
    actual = [{k: v for k, v in element.items() if k != "id"}
              for element in transported.get("elements", [])
              if element.get("source_path", [])[:len(path)] == path]
    return bool(actual) and actual == expected
