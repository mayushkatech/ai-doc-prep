"""Native CSV and TSV conditions, crossed with the eight planned interactions."""

import csv
from io import StringIO
from zipfile import ZIP_STORED

from fixtures import Case, PairedCase, archive


def feature(fmt, group):
    tab = fmt == "TSV"
    sep = "\t" if tab else {1: ";", 2: "|"}.get(group, ",")
    codec = "utf-8"
    header = ["Owner", "Value"]
    rows = {
        0: [["North, district", "12,50"]] if tab else [["North", "12,50"]],
        1: [["North", "Port\t7" if tab else "12,50"]],
        2: [["Left", "", "Right"]] if tab else [["North", "red, green"]],
        3: [["North", "ID-047"]], 4: [["North", "€175"]],
        5: [["North", "west"]] if tab else [['West"', "North"]],
        6: [["North", "  indented"]] if tab else [["", ""]],
        7: [["North", "west|east" if tab else "Line A\nLine B"]],
        8: [["North", "17", "18"]] if tab else [["North", "=17+1"]],
        9: [["First", "17"], ["Second", "18"]],
        10: [[f"West{sep}port", "North"]], 11: [["North", "left\r\nright"]],
        12: [["North", 'a"b"c']], 13: [["North", "", ""]], 14: [["", "North"]],
        15: [["West", "wide", "extra"], ["East"]],
        16: [["West", "17", "18"]], 17: [["North", "  payload  "]],
        18: [["North", "tail"]], 19: [["West", "17"], header.copy(), ["East", "18"]],
    }[group]
    if group == 3:
        codec = "utf-16-le" if tab else "utf-8-sig"
    if group == 4:
        codec = "utf-16-be" if tab else "cp1252"
    if group == 5 and tab:
        codec, header = "cp1252", ["Région", "Value"]
    if group in (13, 15):
        header = ["Owner", "A", "B"]
    if group == 16:
        header = ["Owner", "Price", "Price"]
    return sep, codec, header, rows


def render(rows, sep, codec, group, tab, alternate):
    ending = "\n" if alternate and (tab or group != 7) else "\r\n"
    records = []
    for i, row in enumerate(rows):
        quote_header = i == 0 and (alternate or (group == 3 and not tab))
        force = quote_header or (group == 6 and not tab and row == ["", ""]) or group == 17
        if alternate:
            fields = []
            for value in row:
                quoted = force or any(char in value for char in (sep, '"', "\r", "\n"))
                fields.append('"' + value.replace('"', '""') + '"' if quoted else value)
            record = sep.join(fields)
        else:
            out = StringIO(newline="")
            csv.writer(out, delimiter=sep, lineterminator="\r\n",
                       quoting=csv.QUOTE_ALL if force else csv.QUOTE_MINIMAL).writerow(row)
            record = out.getvalue()[:-2]
        records.append(record)
    if group == 9:
        records.append('"unfinished\nsecond line' if tab else '"unfinished')
    text = ending.join(records) + ("" if group in (9, 18) else ending)
    if alternate and group == 3 and not tab:
        # Both headers must be quoted and both files must start with a BOM.
        text = text.replace('"Owner","Value"', '"Owner",Value', 1)
    bom = {"utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff"}.get(codec, b"")
    return bom + text.encode(codec)


def variants(fmt, group, interaction):
    sep, codec, header, target = feature(fmt, group)
    before, after = ["BEFORE", "17"], ["AFTER", "18"]
    # Change exactly one non-empty source character for the differential control.
    changed = [r.copy() for r in target]
    focus = changed[-1]
    position = next((i for i in reversed(range(len(focus))) if focus[i]), 0)
    value = focus[position]
    focus[position] = value[:-1] + ("8" if value.endswith("7") else "7") if value else "7"
    num = group * 8 + interaction
    key = f"{fmt}-{num:03}"

    def make(body, alternate=False):
        rows = [header, *body]
        data = render(rows, sep, codec, group, fmt == "TSV", alternate)
        return Case(key, data, "table", rows, "partial" if group == 9 else "complete",
                    "malformed" if group == 9 else "")

    if interaction == 1:
        return make([before, *target, after] if group == 6 and fmt == "CSV" else target)
    if interaction == 2:
        return make([before, *target, after, *changed])
    if interaction == 3:
        anchors = [[f"Anchor-{i:03}", f"Value-{i:03}"] for i in range(1, 161)]
        return make([*anchors, *target])
    if interaction == 4:
        return PairedCase(key, {"forward": make([before, *target, after]),
                                "reverse": make([after, *target, before])})
    if interaction == 5:
        return PairedCase(key, {"original": make([before, *target]),
                                "changed": make([before, *changed])})
    if interaction == 6:
        return make([before, *target, after, *target])
    inner = make([before, *target, after])
    if interaction == 7:
        member = "documents/inside." + fmt.lower()
        wrapped = archive([("empty.txt", b"", ZIP_STORED), (member, inner.data, ZIP_STORED),
                           ("END.txt", b"End of archive", ZIP_STORED)])
        outer = Case(key, wrapped, "wrapped-table", {"rows": inner.gold, "path": member},
                     "partial", "empty.txt (empty)", key + ".zip")
        return PairedCase(key, {"inner": inner, "archive": outer})
    second = make([before, *target, after], alternate=True)
    if second.data == inner.data:
        raise ValueError("Independent encoders produced identical bytes for " + key)
    return PairedCase(key, {"python-csv": inner, "independent-encoder": second})
