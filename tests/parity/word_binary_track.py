"""Export Word 97 documents from independently labelled WordprocessingML stories."""
from fixtures import Case
from interactions import build as interact
from office_track_export import desktop_export, libreoffice_export
from office_track_word import _odt, _word, scheme
from office_track_word import check as check_word


def ids():
    return {f"DOC-{n:03}" for n in (*range(25,33), *range(57,65), *range(73,161), 180, 182)}


def build(key):
    n = int(key[-3:])
    def writer(units, alternate=False):
        group = (n - 1) // 8
        if n < 161 and group not in (7,):
            group = {3: 11, 9: 9}.get(group, group)
            events, notes = scheme(group, units)
            if n <= 32:
                for event in events:
                    if event["kind"] == "li":
                        event["ordinal"] = 4 if event["start"] else 5
        else:
            events, notes = [], []
            for i, (target, v) in enumerate(units, 1):
                if not target:
                    events.append({"kind": "p", "text": v})
                elif n == 180:
                    events.append({"kind": "note", "text": v, "left": v, "right": "", "note_id": str(i)})
                    notes.append({"id": str(i), "text": "Closing note " + v})
                else:
                    events.append({"kind": "table", "text": "", "rows": [["West", v], ["East", "29"]]})
                    if n == 182:
                        events.append({"kind": "li", "text": "First item " + v, "start": True})
                    else:
                        events.append({"kind": "p", "text": "Following " + v})
        if alternate and n == 104:
            source = _odt(events, notes, False)
            return Case(key, libreoffice_export(source, "odt", "doc"), "word-binary", {"events": events, "notes": notes})
        # Word 97 collapses adjacent WordprocessingML tables into a single table.
        separated = []
        table_kinds = {"table","header_table","merge_table"}
        for event in events:
            if separated and separated[-1]["kind"] in table_kinds and event["kind"] in table_kinds:
                separated.append({"kind": "p", "text": ""})
            separated.append(event)
        source = _word(separated, notes, False, distinct_numbering=alternate and n in (32,96))
        export = libreoffice_export if alternate else desktop_export
        return Case(key, export(source, "docx", "doc"), "word-binary", {"events": events, "notes": notes})
    return interact(key, writer) if n <= 160 else writer([(True, "North47")])


def check(case, elements, reference):
    return check_word(case, elements, reference)
