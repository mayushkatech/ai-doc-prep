"""Native HTML features and notebook cell/representation ownership."""

import json

from fieldwork_track import fact
from fixtures import PairedCase


def html_recipe(group, marker, alternate):
    decorated = "<em>" + marker + "</em>" if alternate else marker
    if group == 0:
        return (f'<p aria-hidden="{"false" if alternate else "true"}">{marker}</p><p>{marker}</p>',
                [fact(marker, count=2)], [], {})
    if group == 1:
        return ((f"<table><caption>{decorated}</caption><thead><tr><th>Route</th><th>Total</th></tr></thead>"
                "<tbody><tr><td>South</td><td>18</td></tr></tbody><tbody><tr><td>North</td><td>11</td></tr></tbody>"
                "<tfoot><tr><th>All rows</th><td>29</td></tr></tfoot></table>"),
                [fact(marker, type="caption"), fact(rows=[["Route", "Total"], ["South", "18"], ["North", "11"], ["All rows", "29"]])],
                [], {})
    if group == 2:
        return ((f"<dl><dt>Evening desk</dt><dt>{decorated}</dt><dd>Contact the attendant</dd>"
                "<dt>Late desk</dt><dd>Leave a call-back number</dd></dl>"),
                [fact("Evening desk", type="definition_term"),
                 fact(marker + ": Contact the attendant", type="field", label=marker),
                 fact("Late desk: Leave a call-back number", type="field", label="Late desk")], [], {})
    if group == 3:
        literal = "&#60;slot&#62;" if alternate else "&lt;slot&gt;"
        return (f"<p><code>{literal}</code> &amp; {marker}</p>",
                [fact("<slot> & " + marker)], [], {"marked_runs": [{"text": "<slot>", "marks": ["code"]}]})
    if group == 4:
        return (f"<p><ruby>East<rp>(</rp><rt>east branch</rt><rp>)</rp></ruby> {decorated} 07 June</p>",
                [fact("East " + marker + " 07 June")], [], {})
    if group == 5:
        return (('<p><time datetime="2024-06-07">Friday</time> '
                f'<abbr title="Destination Management Office">DMO</abbr> {decorated}</p>'),
                [fact("Friday DMO " + marker)], ["2024-06-07", "Destination Management Office"], {})
    if group == 6:
        return (f'<iframe title="Cedar schedule"><p>{decorated}</p><p>Inactive frame note</p></iframe><p>{marker}</p>',
                [fact(marker)], ["Cedar schedule", "Inactive frame note", "<p>"], {})
    if group == 7:
        return ((f'<ol start="{9 if alternate else 7}"><li>Unloading</li><li value="13">{decorated}</li>'
                '<li>Handover<ul><li>Wheel inspection</li></ul></li></ol>'),
                [fact("Unloading", type="list_item", list_kind="ol", list_level=0),
                 fact(marker, type="list_item", list_kind="ol", list_level=0),
                 fact("Handover", type="list_item", list_kind="ol", list_level=0),
                 fact("Wheel inspection", type="list_item", list_kind="ul", list_level=1)], [], {})
    if group == 8:
        bidi = f'<bdi dir="ltr">{decorated}</bdi>'
        return (f'<p dir="rtl">\u0627\u0644\u0645\u062e\u0632\u0646 {bidi} \u0645\u0641\u062a\u0648\u062d</p>',
                [fact("\u0627\u0644\u0645\u062e\u0632\u0646 " + marker + " \u0645\u0641\u062a\u0648\u062d")], [], {})
    if group == 9:
        return ((f"<article><p>{decorated} confirms:</p><blockquote><p>Verified at noon</p></blockquote>"
                "<p>Depot clerk confirms:</p><blockquote><p>Verified at noon</p></blockquote></article>"),
                [fact(marker + " confirms:"), fact("Verified at noon", count=2, quote_depth=1),
                 fact("Depot clerk confirms:"), fact("Verified at noon", count=2, quote_depth=1)], [], {})
    if group == 10:
        indent = "    " if alternate else "  "
        return (f"<p><textarea>{indent}{marker}</textarea></p><pre>{indent}{marker}</pre>",
                [fact(marker, type="paragraph"), fact(indent + marker, type="code")], [], {})
    return (f"<template><h1>{marker}</h1><p>Retired template content</p></template><h1>{decorated}</h1>",
            [fact(marker, type="heading", level=1)], ["Retired template content"], {})


def html_case(key, group, probe, alternate, marker="Cedar manifest 47"):
    from next_wave import specimen

    target, wanted, absent, extras = html_recipe(group, marker, alternate)
    prefix = suffix = ""
    before, after = [], []
    if probe == 1:
        prefix = "<p>Cedar manifest 41</p>"
        before = [fact("Cedar manifest 41", type="paragraph")]
    elif probe == 2:
        # Repetition retains distinct paragraph and role, even for cases with
        # equal visible labels inside the native construct.
        prefix = suffix = "<p>Published control text</p>"
        before = after = [fact("Published control text", count=2, type="paragraph")]
    elif probe == 4:
        suffix = "<p>Ordinary text after the element</p>"
        after = [fact("Ordinary text after the element")]
    elif probe == 5:
        prefix = '<template><p>Withdrawn certificate</p></template>'
        absent.append("Withdrawn certificate")
    elif probe == 6:
        prefix = "<!-- " + "x" * 4090 + " -->"
        suffix = "<p>Boundary neighbour</p>"
        after = [fact("Boundary neighbour")]
    elif probe == 7:
        prefix, suffix = "<p>Right owner 41</p><section>", "</section><p>Right owner 42</p>"
        before, after = [fact("Right owner 41")], [fact("Right owner 42")]
    markup = "<!doctype html><html><body>" + prefix + target + suffix + "</body></html>"
    return specimen(key, markup.encode(), "HTML checklist group " + str(group + 1),
                    "Independently labelled HTML source", facts=[*before, *wanted, *after],
                    absent=absent, shared=[marker], **extras)


def cell(kind, name, source, **data):
    return {"id": name, "cell_type": kind, "source": source, "metadata": {}, **data}


def code(name, source, *outputs, count=1):
    return cell("code", name, source, outputs=list(outputs), execution_count=count)


def stream(value):
    return {"output_type": "stream", "name": "stdout", "text": value}


def display(**representations):
    return {"output_type": "display_data", "metadata": {}, "data": representations}


def notebook_case(key, group, probe, alternate, marker="Cedar manifest 47"):
    from next_wave import specimen

    cells, labels, absent = [], [], []

    def add(item, *facts):
        cells.append(item)
        for text, part, fields in facts:
            labels.append(fact(text, notebook_cell=len(cells), part="cell_" + part, **fields))

    def source(text, **fields):
        return text, "source", fields

    def output(text, **fields):
        return text, "output", fields

    if probe in {1, 6, 7}:
        text = {1: "Cedar manifest 41", 6: "N" * 4100, 7: "Initial owner references"}[probe]
        add(cell("raw", "prior", text), source(text, cell_id="prior"))
    if group == 0:
        data = display(**{"text/plain": marker})
        data["transient"] = {"display_id": "table-A"}
        add(code("table-a", "saved_result", data),
            output(marker, output_index=1, cell_id="table-a", mime_type="text/plain"))
        second = cell("raw", "reference", "Current record still shown")
        second["metadata"]["display_id"] = "table-B" if alternate else "table-A"
        add(second, source("Current record still shown", cell_id="reference"))
    elif group == 1:
        for i, value in enumerate((marker, "Next author's attachment"), 1):
            item = cell("markdown", f"document-{i}", "[Saved note](attachment:note.txt)",
                        attachments={"note.txt": {"text/plain": value}})
            add(item, (value, "attachment", {"attachment": "note.txt", "cell_id": f"document-{i}"}))
    elif group == 2:
        add(code("counter", "", count=7), source("", execution_count=7))
        item = code("saved-no-count", "ordinary_source", stream(marker))
        item.pop("execution_count")
        add(item, output(marker, stream="stdout", cell_id="saved-no-count"))
    elif group == 3:
        add(code("same-id", "first_value", stream(marker)), output(marker, cell_id="same-id"))
        add(code("same-id", "second_value", stream("Next independently saved value")),
            output("Next independently saved value", cell_id="same-id"))
    elif group == 4:
        raw = r"\text{" + marker + "}"
        item = cell("raw", "raw-tex", raw)
        item["metadata"]["raw_mimetype"] = "text/latex"
        add(item, source(raw, cell_type="raw"))
    elif group == 5:
        error = {"output_type": "error", "ename": "ValueError", "evalue": "Invalid plotted sample", "traceback": []}
        add(code("error-next", "saved_render", error, display(**{"text/html": "<p>" + marker + "</p>"})),
            output("ValueError: Invalid plotted sample", output_index=1, error_name="ValueError"),
            output(marker, output_index=2, mime_type="text/html"))
    elif group == 6:
        item = display(**{"text/html": "<p>" + marker + "</p>", "text/markdown": "**Withdrawn result**"})
        add(code("bundle", "prior_render", item), output(marker, mime_type="text/html"))
        absent.append("Withdrawn result")
    elif group == 7:
        worksheets = [{"name": f"Worksheet {i}", "cells": [{"cell_type": "heading", "source": "Field results", "level": 1},
                       {"cell_type": "code", "input": "record", "outputs": [{"output_type": "stream", "stream": "stdout",
                       "text": name}]}]} for i, name in enumerate((marker, "Second saved result"), 1)]
        if probe == 1:
            worksheets[0]["cells"][1]["outputs"].append({"output_type": "stream", "stream": "stdout",
                                                          "text": "Cedar manifest 41"})
        elif probe == 2:
            worksheets[0]["cells"].append({"cell_type": "raw", "source": marker})
        elif probe == 4:
            worksheets.append({"name": "End", "cells": [{"cell_type": "raw", "source": "After final result"}]})
        elif probe == 5:
            worksheets[0]["metadata"] = {"retired_label": "Old Cedar manifest"}
        elif probe == 6:
            worksheets[0]["cells"][1]["input"] = "r" * 4100
        elif probe == 7:
            worksheets[1]["name"] = worksheets[0]["name"]
        data = json.dumps({"nbformat": 3, "nbformat_minor": 0, "metadata": {}, "worksheets": worksheets},
                          ensure_ascii=True, indent=2 if alternate else None)
        facts = []
        index = 0
        for sheet_index, sheet in enumerate(worksheets, 1):
            for item in sheet["cells"]:
                index += 1
                owner = {"worksheet_index": sheet_index, "worksheet_name": sheet["name"], "notebook_cell": index}
                facts.append(fact(item.get("source", item.get("input")), part="cell_source", **owner))
                for out in item.get("outputs", []):
                    facts.append(fact(out["text"], part="cell_output", **owner))
        return specimen(key, data.encode(), "Legacy v3 saved worksheets", "Independent v3 JSON", facts=facts)
    elif group == 8:
        item = cell("markdown", "tagged", marker)
        item["metadata"]["tags"] = ["internal-source-label"]
        add(item, source(marker, cell_type="markdown", tags=["internal-source-label"]))
    elif group == 9:
        value = f"{marker} \U0001f469\u200d\U0001f4bb"
        fragments = [marker + " \U0001f469", "\u200d", "\U0001f4bb"] if not alternate else value
        add(code("emojis", "printed_value", stream(fragments)), output(value, stream="stdout"))
    elif group == 10:
        inner = "<table><tr><td>Draft total</td><td>999</td></tr></table>"
        table = f"<table><tr><td>{marker}</td><td>{inner}</td></tr></table>"
        add(code("grid", "output_table", display(**{"text/html": table})),
            (None, "output", {"type": "table", "mime_type": "text/html",
                              "rows": [[marker, "Draft total 999"]],
                              "nested_tables": [{"row": 0, "column": 1, "rows": [["Draft total", "999"]]}]}))
    else:
        add(code("old-run", "prior_record", stream(marker), count=1), output(marker, execution_count=1, cell_id="old-run"))
        add(code("restart", "following_record", stream("New session result"), count=1),
            output("New session result", execution_count=1, cell_id="restart"))
    if probe in {2, 4, 5, 6, 7}:
        tail = {2: marker, 4: "Ordinary saved cell follows", 5: "A draft label belongs to another cell",
                6: "Following boundary", 7: "Fresh final source context"}[probe]
        add(cell("raw", "tail", tail), source(tail, cell_id="tail"))
    info = {"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": cells}
    data = json.dumps(info, ensure_ascii=not alternate, indent=2 if alternate else None).encode()
    return specimen(key, data, "Notebook checklist group " + str(group + 1),
                    "Independently labelled saved notebook JSON", facts=labels, absent=absent)


def build(key):
    fmt, number = key.split("-")
    group, probe = divmod(int(number) - 205, 8)
    make = html_case if fmt == "HTML" else notebook_case
    if group >= 12:
        from next_wave_workflows import execute

        return execute(key, probe, lambda marker: make(key, group - 12, 0, False, marker),
                       "Cedar manifest 47", "Cedar manifest 58")
    first = make(key, group, probe, False)
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": make(key, group, probe, True)})
    return first


RECIPES = {f"{fmt}-{number}": build for fmt in ("HTML", "IPYNB") for number in range(205, 397)}
