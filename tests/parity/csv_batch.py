"""CSV minimal fixtures and exact content/recovery cases following the 60-case pilot."""

import csv
from io import StringIO


def neighbour_and_late_cases(Case):
    # Spell out the records and their labels independently. In particular, a writer
    # could silently omit the quotes on the empty row or normalize its newline.
    features = [
        # first ID, separator, encoding, header, target and one-character distractor
        (2, ",", "utf-8", "Owner,Price", ["Owner", "Price"],
         'North,"12,50"', ["North", "12,50"], 'South,"12,51"', ["South", "12,51"]),
        (10, ";", "utf-8", "Owner;Price", ["Owner", "Price"],
         "North;12,50", ["North", "12,50"], "South;12,51", ["South", "12,51"]),
        (18, "|", "utf-8", "Owner|Detail", ["Owner", "Detail"],
         "North|red, green", ["North", "red, green"], "South|red, greens", ["South", "red, greens"]),
        (26, ",", "utf-8-sig", '"Code",Unit', ["Code", "Unit"],
         "North,kg7", ["North", "kg7"], "South,kg8", ["South", "kg8"]),
        (34, ",", "cp1252", "Owner,Charge", ["Owner", "Charge"],
         "North,€17", ["North", "€17"], "South,€18", ["South", "€18"]),
        (42, ",", "utf-8", "Label,Owner", ["Label", "Owner"],
         '"tag7""",North', ['tag7"', "North"], '"tag8""",South', ['tag8"', "South"]),
        (50, ",", "utf-8", "Owner,Note", ["Owner", "Note"],
         '"",""', ["", ""], '"","x"', ["", "x"]),
        (58, ",", "utf-8", "Owner,Note", ["Owner", "Note"],
         'North,"line 1\npart A"', ["North", "line 1\npart A"],
         'South,"line 1\npart B"', ["South", "line 1\npart B"]),
    ]
    for number, sep, encoding, header, columns, target, cells, distractor, other in features:
        for late in (False, True):
            records, matrix = [header], [columns]
            if late:
                for i in range(1, 161):
                    anchor = [f"Anchor-{i:03}", f"Value-{i:03}"]
                    records.append(sep.join(anchor))
                    matrix.append(anchor)
            elif number == 50:
                records.append("Before,start")
                matrix.append(["Before", "start"])
            records.append(target)
            matrix.append(cells)
            if not late:
                records.append(distractor)
                matrix.append(other)
            if number == 50:
                records.append("After,end")
                matrix.append(["After", "end"])
            data = ("\r\n".join(records) + "\r\n").encode(encoding)
            yield Case(f"CSV-{number + int(late):03}", data, "table", matrix)


def more_csv_cases(Case):
    cases = list(neighbour_and_late_cases(Case))
    raw = [
        (41, 'Left,Right\n"a""",b', [["Left", "Right"], ['a"', "b"]]),
        (49, 'a,b\nA,B\n"",""\nC,D', [["a", "b"], ["A", "B"], ["", ""], ["C", "D"]]),
        (57, 'a,b\r\n1,"first\nsecond"\r\n', [["a", "b"], ["1", "first\nsecond"]]),
        (65, "Label,Expression\nSum,=2+5", [["Label", "Expression"], ["Sum", "=2+5"]]),
        (73, 'a,b\n1,2\n3,"unfinished', [["a", "b"], ["1", "2"]]),
        (
            97,
            'Key,Value\na,"left""middle""right"',
            [["Key", "Value"], ["a", 'left"middle"right']],
        ),
        (105, "a,b,c\nFirst,,", [["a", "b", "c"], ["First", "", ""]]),
        (113, "a,b\n,Second", [["a", "b"], ["", "Second"]]),
        (
            121,
            "a,b,c\n1,2,3,4\n5,6",
            [["a", "b", "c"], ["1", "2", "3", "4"], ["5", "6"]],
        ),
        (129, "Cost,Cost\n10,11", [["Cost", "Cost"], ["10", "11"]]),
        (137, 'key,text\nA," spaced "', [["key", "text"], ["A", " spaced "]]),
        (145, "key,text\nA,Tail", [["key", "text"], ["A", "Tail"]]),
        (
            153,
            "Key,Value\nA,7\nKey,Value\nB,8",
            [["Key", "Value"], ["A", "7"], ["Key", "Value"], ["B", "8"]],
        ),
        (
            180,
            'key,value\r\nA,"one\nline"\nB,two\r\n',
            [["key", "value"], ["A", "one\nline"], ["B", "two"]],
        ),
        (182, '"Title"\nA,B\nC,D', [["Title"], ["A", "B"], ["C", "D"]]),
    ]
    for n, text, rows in raw:
        cases.append(
            Case(
                f"CSV-{n:03}",
                text.encode(),
                "table",
                rows,
                "partial" if n == 73 else "complete",
                "malformed" if n == 73 else "",
            )
        )
    pairs = {
        162: ["−12.50", "+12.50"],
        163: ["DD/MM/YY", "03/04/05"],
        164: ["A-B", "A–B"],
        165: ["Shift", "23:59–00:01"],
        166: ["மதுரை", "Madurai"],
        167: ["क्षेत्र", "A047"],
        168: ["Summary", "تقرير 047"],
        169: ["Cafe\u0301", "Cafe"],
        170: ["1/2", "½"],
        171: ["C++", "C#"],
        172: ["Price", "₹1,234.50"],
        173: ["Code", "AB-\n01"],
        174: ["Equation", "2 < 3 & 5 > 4"],
        175: ["0.5 mg", "5 mg"],
        181: ["12345678901234567890123456789", "2.4e+19"],
        183: ["NULL", ""],
    }
    matrices = {n: [["Left", "Right"], values] for n, values in pairs.items()}
    # Put the tagged English and Arabic passages on distinct lines while keeping their owner.
    matrices[168] = [["Line", "Passage"], ["1", "Summary"], ["2", "تقرير 047"]]
    matrices[176] = [["Label", "Total"], ["Fees", "7"], ["Fees", "11"], ["Fees", "19"]]
    matrices[178] = [["Left", "Long", "Right"], ["A", "x" * 50000, "Z"]]
    matrices[179] = [["Key", "Qty"], ["A", "4"], ["", ""], ["A", "4"]]
    matrices[184] = [["ID", "Qty"]] + [[f"R{i:05}", str(i)] for i in range(1, 10002)]
    for n, rows in matrices.items():
        out = StringIO(newline="")
        csv.writer(out).writerows(rows)
        cases.append(Case(f"CSV-{n:03}", out.getvalue().encode(), "table", rows))
    return cases
