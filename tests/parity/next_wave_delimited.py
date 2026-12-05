"""Expected cells are authored independently of the uploaded delimited bytes."""

from csv import writer
from io import StringIO
from zipfile import ZIP_DEFLATED

from fieldwork_track import fact
from fixtures import PairedCase, archive


def encode(rows, separator, ending, encoding, directive, final_ending):
    # Always quote cells containing either newline, including when the record
    # terminator contains only one of those characters.
    parts = []
    for row in rows:
        record = StringIO(newline="")
        writer(record, delimiter=separator, lineterminator="\r\n").writerow(row)
        parts.append(record.getvalue()[:-2])
    data = ending.join(parts) + (ending if final_ending else "")
    if directive:
        data = "sep=" + separator + ending + data
    return data.encode(encoding)


def csv_source(group, anchor):
    default = [["Route", "Identifier", "Note"], ["North", anchor, "Dispatch"], ["South", "0048", "Received"]]
    rows, sep, ending, encoding, directive = default, ",", "\r\n", "utf-8", False
    if group == 0:
        rows = [["Region\nDepot", "Identifier", "Note"],
                ["North", anchor, "First stop\nGate four"], ["South", "0048", "Received"]]
    elif group == 1:
        encoding, sep, directive = "utf-8-sig", ";", True
        rows[1][2] = "Price 12,50"
    elif group == 2:
        rows = [["Identifier", "Blank", "Padding", "Status"], [anchor, "", "  \t ", "Closed"]]
    elif group == 3:
        rows.append(["", "", ""])
    elif group == 4:
        rows = [["Warehouse Stock Register"], *rows, ["Quarterly Stock Register", "0059", "Retain"]]
    elif group == 5:
        rows = [["Identifier", "Telephone", "Literal account"], [anchor, "+001047", "'001047"]]
    elif group == 6:
        encoding = "utf-16"
        rows[-1] = ["South", anchor, "Signed\nby depot"]
    elif group == 7:
        sep, directive = ";", True
        rows[1] = ["sep=,", anchor, "ordinary record"]
    elif group == 8:
        rows[1][2] = 'Visible \u201c" quotation'
    elif group == 9:
        rows[1] = ["North", "0049"]
        rows[-1] = ["South", "0048", "", "", "", "", anchor]
    elif group == 10:
        rows = [["Item", "Revision", "Identifier"], ["Valve", "Released", anchor], ["Valve", "Draft", "0048"]]
    elif group == 11:
        rows[0] = ["Region\tdepot", "Identifier", "Description"]
    return rows, sep, ending, encoding, directive


def tsv_source(group, anchor):
    default = [["Label", "Identifier", "Status"], ["Depot", anchor, "Received"], ["Port", "0048", "Pending"]]
    if group == 0:
        rows = [["", *row] for row in default]
    elif group == 1:
        rows = [default[0], ["First\nfield", anchor, "First"], ["Second", "0048", "Second\nfield"]]
    elif group == 2:
        rows = [default[0], [" Offset ", anchor, " Label\ttext "], default[-1]]
    elif group == 3:
        rows = [[*row, "", ""] for row in default]
        rows[1][-1] = "Far right value"
    elif group == 4:
        rows = [default[0], ["A\\tB", anchor, "A\tB"], default[-1]]
    elif group == 5:
        rows = [["Export\nsep=\t", "Identifier", "Status"], *default[1:]]
    elif group == 6:
        rows = [default[0], ["First\rreturn", anchor, "Received"], default[-1]]
    elif group == 7:
        rows = [default[0], ["# Reviewed by admin", anchor, "Received"], default[-1]]
    elif group == 8:
        rows = [default[0], ["Dock", anchor], ["dock", "0048", "", "", "Late flag"]]
    elif group == 9:
        rows = [default[0], ["Check\vstock", anchor, "Valid control policy"], default[-1]]
    elif group == 10:
        rows = [default[0], ["South\nGate", anchor, ""]]
    else:
        rows = [default[0], ["Red, blue; green", anchor, ""], default[-1]]
    return rows, "\t", "\r\n", "utf-8", False


def build(key):
    from next_wave import specimen

    fmt, number = key.split("-")
    number = int(number)
    group, probe = divmod(number - 205, 8)
    group %= 12
    subject = f"{fmt} checklist {205 + group * 8} group"
    source = csv_source if fmt == "CSV" else tsv_source
    extension = fmt.lower()
    anchor = "Dispatch A47"
    rows, sep, ending, encoding, directive = source(group, anchor)

    def sample(matrix, *, shared=True, final_ending=True, record_ending=ending, notes=()):
        data = encode(matrix, sep, record_ending, encoding, directive, final_ending)
        required = (anchor,) if shared else ()
        case = specimen(key, data, subject, f"Python csv.writer ({encoding})",
                        matrices=[matrix], shared=required, facts=notes)
        return case

    # Corpus recipes use exact table matrices, including blank and ragged
    # cells. A note describes a concrete control over the same source feature.
    if number < 301:
        if probe == 0:
            notes = [fact(delimiter=sep)]
        elif probe == 1:
            rows.insert(2, ["North", "Dispatch A41", "Contact at neighbouring depot"])
            notes = [fact(delimiter=sep)]
        elif probe == 2:
            rows = [*rows, next(row.copy() for row in rows if anchor in row)]
            notes = [fact(delimiter=sep)]
        elif probe == 3:
            left = sample(rows, record_ending="\r\n", notes=[fact(delimiter=sep)])
            right = sample(rows, record_ending="\n", notes=[fact(delimiter=sep)])
            return PairedCase(key, {"crlf": left, "lf": right})
        elif probe == 4:
            rows.extend([["Dock", "0049", "After source feature"], ["Pier", "0050", "Clean next record"]])
            notes = [fact(delimiter=sep)]
        elif probe == 5:
            rows.insert(2, ['sep=' + sep, "Discard? No", "A data cell, not a control record"])
            notes = [fact(delimiter=sep)]
        elif probe == 6:
            position = next(i for i, row in enumerate(rows) if anchor in row)
            rows[position] = [*rows[position], 'Odd "" quotes ' + "x" * 4130 + "\rA short line"]
            notes = [fact(delimiter=sep)]
        else:
            duplicate, _, _, _, _ = source(group, "Dispatch A48")
            left, right = sample(rows, shared=False), sample(duplicate, shared=False)
            return wrapped(key, [(f"east/report.{extension}", left), (f"west/report.{extension}", right)])
        no_final_ending = (fmt == "CSV" and group == 6 or fmt == "TSV" and group == 10) and probe != 4
        return sample(rows, final_ending=not no_final_ending, notes=notes)

    primary = sample(rows)
    if probe == 0:
        other_rows, _, _, _, _ = source(group, "Dispatch A48")
        other = sample(other_rows, shared=False)
        return PairedCase(key, {"direct": primary, "nested": wrapped(key, [
            (f"delivery/report.{extension}", primary), (f"archive/report.{extension}", other)])})
    if probe == 1:
        return wrapped(key, [(f"available/report.{extension}", primary)], recover=True)
    if probe == 2:
        alternate = sample(rows, shared=False)
        alternate.endpoint = "convert"
        alternate.gold["html_visible"] = [anchor]
        return PairedCase(key, {"canonical": primary, "convert": alternate})
    if probe in {3, 4}:
        return workspace(key, extension, primary, anchor, preview_limit=probe)
    if probe == 5:
        alternate = sample(rows, shared=False)
        alternate.filename = f"Revision-204.{fmt}"
        alternate.gold["source"] = alternate.filename
        return PairedCase(key, {"original": primary, "alias": alternate})
    if probe == 6:
        other_rows, _, _, _, _ = source(group, "Dispatch A48")
        alternate = sample(other_rows, shared=False)
        alternate.filename = primary.name
        return PairedCase(key, {"first": primary, "second": alternate})
    rejected = specimen(key, b"", subject, "Empty upload control", error=[422, "empty"])
    rejected.status = "failed"
    return PairedCase(key, {"rejected": rejected, "next": primary})


def wrapped(key, children, *, recover=False):
    from next_wave import specimen

    entries = [(name, case.data, ZIP_DEFLATED) for name, case in children]
    facts = [fact(rows=case.gold["matrices"][0], source_path=[name]) for name, case in children]
    if recover:
        entries.insert(0, ("incomplete/empty.txt", b"", ZIP_DEFLATED))
        entries.append(("confirmed.txt", b"Signed delivery confirmation", ZIP_DEFLATED))
        facts.append(fact("Signed delivery confirmation", source_path=["confirmed.txt"]))
    case = specimen(key, archive(entries), "Deliberate ZIP member ownership", "Python zipfile",
                    facts=facts, format="zip")
    case.filename = key + ".zip"
    if recover:
        case.status = "partial"
        case.warning = "incomplete/empty.txt (empty)"
    return case


def workspace(key, extension, primary, anchor, *, preview_limit):
    from next_wave import specimen

    if preview_limit == 3:
        prelude = [f"Section {i:03} signed" for i in range(1, 121)]
        included = [prelude[0], prelude[-1]]
        preview_count, total = 120, 121
    else:
        prelude = ["Opening certificate", "A" * (256 * 1024), "After the long paragraph"]
        included = [prelude[0]]
        preview_count, total = 1, 4
    source_path = f"report.{extension}"
    entries = [("report-before.txt", "\n\n".join(prelude).encode(), ZIP_DEFLATED),
               (source_path, primary.data, ZIP_DEFLATED)]
    case = specimen(key, archive(entries), primary.gold["subject"], "Python csv.writer and zipfile",
                    facts=[fact(rows=primary.gold["matrices"][0], source_path=[source_path])], format="zip",
                    workspace={"preview_count": preview_count, "element_count": total,
                               "included": included, "late": [anchor]})
    case.filename = key + ".zip"
    case.endpoint = "workspace"
    return case


RECIPES = {f"{fmt}-{number}": build for fmt in ("CSV", "TSV") for number in range(205, 397)}
