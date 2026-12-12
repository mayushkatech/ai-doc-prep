"""Source-authored Markdown, Org, reStructuredText and RTF recipes."""

from fieldwork_track import fact
from fixtures import PairedCase


def markdown(group, marker):
    if group == 0:
        return ("- [x] " + marker + "\n- [ ] Awaiting stamp\n\n\\[x] Printed notation",
                [fact("[x] " + marker, type="list_item"), fact("[ ] Awaiting stamp", type="list_item"),
                 fact("[x] Printed notation", type="paragraph")])
    if group == 1:
        return (f"[{marker}][order]\n\n[order]: https://example.invalid/approval\n\nOrdinary approval text\n\n[tail]: https://example.invalid/tail",
                [fact(marker, type="paragraph"), fact("Ordinary approval text")])
    if group == 2:
        return ("    - " + marker + "\n\n- Actual next work item\n  Continuation text",
                [fact("- " + marker, contains=True, type="code"),
                 fact("Actual next work item Continuation text", type="list_item")])
    if group == 3:
        fence = chr(96) * 3
        return (f"> {fence}text\n> {marker}\n> {fence}{chr(96)}\n\nAfter the quoted source",
                [fact(marker, contains=True, type="code", quote_depth=1), fact("After the quoted source")])
    if group == 4:
        return (f"See [\\[{marker}\\]](https://example.invalid/return\\(3\\)).",
                [fact("See [" + marker + "].")])
    if group == 5:
        return (f"| Dock | Time | End |\n| :--- | ---: | :---: |\n| {marker} | 4 |\n| Later | 5 | Final | Extra |",
                [fact(rows=[["Dock", "Time", "End"], [marker, "4", ""], ["Later", "5", "Final"]])])
    if group == 6:
        return ("Path C:\\Orders\\released\\" + "\n" + marker,
                [fact("Path C:\\Orders\\released\n" + marker)])
    if group == 7:
        return (f"<section><p>{marker}</p></section>\n\n| Status | Date |\n| --- | --- |\n| Released | Tuesday |",
                [fact(marker), fact(rows=[["Status", "Date"], ["Released", "Tuesday"]])])
    if group == 8:
        return ("\\--- " + marker + "\n\n---\n\n    --- Inert literal",
                [fact("--- " + marker, type="paragraph"), fact("--- Inert literal", contains=True, type="code")])
    if group == 9:
        return (f"Reference [^river].\n\n[^yard]: Prior note\n\n[^river]: {marker}\n\n    More detail\n\n    - Filed separately",
                [fact("Reference [^river]."), fact(marker, contains=True), fact("More detail", contains=True)])
    if group == 10:
        tick = chr(96)
        return (f"{tick}&amp;{tick} means &amp; in {marker}.",
                [fact("&amp; means & in " + marker + ".")])
    return (f"---\ntitle: {marker}\nstatus: independent draft\n---\n\n# {marker}\n\nPublished opening",
            [fact(marker, type="heading", level=1), fact("Published opening")])


def org(group, marker):
    if group == 0:
        return (f"* Follow up on TODO {marker}\n\n* TODO Shipment confirmed",
                [fact("Follow up on TODO " + marker, type="heading"), fact("TODO Shipment confirmed", type="heading")])
    if group == 1:
        return (f"* {marker}\n:PROPERTIES:\n:STAFF: East\n:END:\n\n* Next shift\n:PROPERTIES:\n:STAFF: West\n:END:",
                [fact(marker, type="heading", properties={"staff": "East"}),
                 fact("Next shift", type="heading", properties={"staff": "West"})])
    if group == 2:
        return (f"* {marker}\n:LOGBOOK:\n- State \"DONE\" from \"TODO\" [2024-06-02 Sun]\n:END:\n\nFollowing independent note",
                [fact(marker, type="heading"), fact("Following independent note")])
    if group == 3:
        return ((f"* Saved calculation\n#+begin_src text\n{marker}\n#+end_src\n\n#+RESULTS:\n: Approved 47\n\n"
                "* Example\n#+begin_example\nApproved 47\n#+end_example"),
                [fact(marker + "\n", type="code"), fact("Approved 47\n", type="code", count=2)])
    if group == 4:
        scheduled = "SCHEDULED: <2024-06-02 Sun 09:00-10:00> DEADLINE: <2024-06-03 Mon>"
        return (f"* {marker}\n{scheduled}\n\nOrdinary date mentions 2024-06-02",
                [fact(marker, type="heading"), fact(scheduled), fact("Ordinary date mentions 2024-06-02")])
    if group == 5:
        return (f"{marker} [fn:permit] and [fn::Depot note].\n\n[fn:permit] Released order\n  signed by assistant.",
                [fact(marker, contains=True), fact("Released order", contains=True),
                 fact("Depot note", contains=True)])
    if group == 6:
        return (f"| Route | Total |\n|-------+-------|\n| {marker} | 47 |\n#+TBLFM: @2$2=47\n\nFollowing normal text",
                [fact(rows=[["Route", "Total"], [marker, "47"]]), fact("Following normal text")])
    if group == 7:
        return (f"| <l> | <r> |\n|-----+-----|\n| {marker} | 47 |\n| Total | 47 |",
                [fact(marker, contains=True, type="table"), fact("Total", contains=True, type="table", same_element=True)])
    if group == 8:
        return (f"- Unnumbered entry\n\n1. [@7] {marker}\n2. Following entry\n\nAnother body block",
                [fact("Unnumbered entry", type="list_item"), fact(marker, contains=True, list_kind="ol"),
                 fact("Following entry", type="list_item"), fact("Another body block")])
    if group == 9:
        return (f"- Route =A::B= {marker} :: Handle after review",
                [fact("Route A::B " + marker + ": Handle after review", type="field")])
    if group == 10:
        return (f"#+BEGIN_QUOTE\n{marker}\n\n: Literal storage code\n#+END_QUOTE\n\nFollowing body",
                [fact(marker, quote_depth=1), fact("Literal storage code\n", type="code", quote_depth=1),
                 fact("Following body")])
    return (f"#+begin_example\n{marker}\n#+END_EXAMPLE\n\n* Next heading",
            [fact(marker + "\n", type="code"), fact("Next heading", type="heading")])


def rst(group, marker):
    from markup_track_outline import section

    if group == 0:
        return (f".. sidebar:: {marker}\n\n   Side label\n\n" + section(marker) + "\n\nBody label",
                [fact("Side label"), fact(marker, type="heading"), fact("Body label")])
    if group == 1:
        return (f".. topic:: {marker}\n\n   - Early work\n\n     - Nested work\n\n" + section("After the topic"),
                [fact("Early work", type="list_item", list_level=0), fact("Nested work", type="list_item", list_level=1),
                 fact("After the topic", type="heading")])
    if group == 2:
        return (f"| {marker}\n| Second printed line\n\n- Independent entry",
                [fact(marker, contains=True), fact("Second printed line", contains=True, same_element=True),
                 fact("Independent entry", type="list_item")])
    if group == 3:
        return (f"{marker} : asset : case\n    First definition line.\n    Second definition line.",
                [fact(marker, contains=True), fact("Second definition line.", contains=True, same_element=True)])
    if group == 4:
        return (f".. list-table:: {marker}\n   :header-rows: 2\n\n   * - Month\n     - Value\n   * - June\n     - Pounds\n   * - Later\n     -",
                [fact(marker, type="caption"), fact(rows=[["Month", "Value"], ["June", "Pounds"], ["Later", ""]])])
    if group == 5:
        return (f".. csv-table:: {marker}\n   :header: \"Route\", \"Status\"\n\n   \"East, North\", \"Complete\"",
                [fact(marker, type="caption"), fact(rows=[["Route", "Status"], ["East, North", "Complete"]])])
    if group == 6:
        return (f".. figure:: shop.svg\n   :alt: Stock illustration\n\n   {marker}\n\n   Legend for {marker}",
                [fact("Stock illustration", image_alt=True), fact(marker, type="caption"),
                 fact("Legend for " + marker, contains=True)])
    if group == 7:
        return (f"{marker} [#]_ and [#permit]_.\n\n.. [#] Automatic dispatch note.\n.. [#permit] Named permit note.",
                [fact(marker, contains=True, note_ref=True), fact("Automatic dispatch note.", contains=True, note_body=True),
                 fact("Named permit note.", contains=True, note_body=True)])
    if group == 8:
        return (f">>> print('{marker}')\n- source line\n\nIndependent text afterward",
                [fact(marker, contains=True), fact("Independent text afterward")])
    if group == 9:
        return (f".. admonition:: {marker}\n\n   First approval\n\n.. admonition:: {marker}\n\n   Second approval",
                [fact(marker, count=2), fact("First approval"), fact(marker, count=2), fact("Second approval")])
    if group == 10:
        return (f"{marker.replace(' ', '-')}__ and Depot_.\n\n.. _Depot: https://example.invalid/depot\n\n__ https://example.invalid/order",
                [fact(marker.replace(" ", "-") + " and Depot.")])
    return (f".. Withdrawn announcement\n   hidden continuation\n\n{marker}\n\nIndependent sentence",
            [fact(marker), fact("Independent sentence")])


def rtf(group, marker):
    from markup_track_rtf import table

    if group == 0:
        return (r"Order \uc1\u-10179?\u-8704? " + marker, [fact("Order \U0001f600 " + marker)])
    if group == 1:
        return (r"\uc1 A\u937?{\uc2 \u937??}\u937? " + marker, [fact("A\u03a9\u03a9\u03a9 " + marker)])
    if group == 2:
        return (r"\uc1 \u937\'3f47 Accepted " + marker, [fact("\u03a947 Accepted " + marker)])
    if group == 3:
        return (r"{\upr{Old label}{\*\ud \uc1\u937? " + marker + "}}",
                [fact("\u03a9 " + marker)])
    if group == 4:
        return (r"First \'e9 {\ansicpg1250 \'8a} Second \'e9 " + marker,
                [fact("First \u00e9 \u0160 Second \u00e9 " + marker)])
    if group == 5:
        return (r"{\b Old \plain Regular {\i " + marker + r"}}",
                [fact("Old Regular " + marker)])
    if group == 6:
        return (r"\pard\qr Signed " + marker + r"\par\pard Next passage",
                [fact("Signed " + marker), fact("Next passage")])
    if group == 7:
        return (r"{\*\atnauthor Warehouse}{\annotation Separate note " + marker + "}Body " + marker,
                [fact("Body " + marker), fact("Separate note " + marker, part="annotation")])
    if group == 8:
        return (r'{\field{\*\fldinst QUOTE "Discard"}{\fldrslt Release {\field{\*\fldinst QUOTE "inner"}{\fldrslt '
                + marker + "}}}}", [fact("Release " + marker)])
    if group == 9:
        return (r"{\info{\title " + marker + r"}{\subject Earlier draft}}\outlinelevel0 " + marker + r"\par Following regular",
                [fact(marker, type="heading"), fact("Following regular")])
    if group == 10:
        return (table([marker + r"\par " + "continued text", "Last field"]),
                [fact(rows=[[marker + "\ncontinued text", "Last field"]])])
    return (r"\pard\ls1\ilvl0 Action " + marker + r"\par\pard\ls2\ilvl0 Action " + marker,
            [fact("Action " + marker, type="list_item", list_id=1), fact("Action " + marker, type="list_item", list_id=2)])


SOURCES = {"MD": markdown, "ORG": org, "RST": rst, "RTF": rtf}


def build(key):
    from next_wave import specimen

    fmt, number = key.split("-")
    group, probe = divmod(int(number) - 205, 8)
    workflow = group >= 12
    group %= 12

    def make(marker, alternate=False):
        markup, facts = SOURCES[fmt](group, marker)
        extra = {
            0: ("", ""),
            1: ("Release dock 41", ""),
            2: ("", "Repeated custody note"),
            3: ("", ""),
            4: ("", "Normal next paragraph"),
            5: ("Before earlier draft", "After published record"),
            6: ("W" * 4082, "Trailing boundary marker"),
            7: ("Schedule first depot", "Schedule second depot"),
        }
        front, end = extra[0 if workflow else probe]
        if fmt == "RTF":
            root = r"{\rtf1\ansi\ansicpg1252 "
            markup = root + (front + r"\par " if front else "") + markup + (r"\par\pard " + end if end else "") + "}"
            if alternate:
                markup = markup.replace(root, root + r"{\*\exportinfo Selected alternate serialization}")
        else:
            prefix = f"{front}\n\n" if front else ""
            after_footnotes = "\n\n\n" if fmt == "ORG" and group == 5 else "\n\n"
            suffix = after_footnotes + end if end else ""
            markup = prefix + markup + suffix
            if alternate:
                markup = markup.replace("\n", "\r\n")
        if front:
            facts = [fact(front), *facts]
        if end:
            if fmt == "ORG" and group == 5:
                position = len(facts) - 2
            else:
                side_story = (i for i, item in enumerate(facts) if item["fields"].get("part") == "annotation"
                              or item["fields"].get("note_body"))
                position = next(side_story, len(facts))
            facts.insert(position, fact(end))
        return specimen(key, markup.encode(), f"{fmt} checklist group {group + 1}", "Independent markup source",
                        facts=facts, shared=[marker])

    if workflow:
        from next_wave_workflows import execute

        return execute(key, probe, make, "Stockroom receipt 47", "Stockroom receipt 58")
    first = make("Stockroom receipt 47")
    if probe == 3:
        return PairedCase(key, {"original": first, "alternate": make("Stockroom receipt 47", True)})
    return first


RECIPES = {f"{fmt}-{n}": build for fmt in SOURCES for n in range(205, 397)}
