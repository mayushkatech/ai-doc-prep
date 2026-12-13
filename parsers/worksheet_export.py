"""Match worksheet display values with source addresses for derived exports."""

import re


def _matches_value(record: dict, displayed: str) -> bool:
    """Reject conflicting values without trying to evaluate workbook formats."""
    if "value" not in record:
        return True
    native = str(record["value"]).strip()
    shown = displayed.strip()
    if native == shown:
        return True
    # Grouping separators don't change an integer's value. A different
    # number is evidence against alignment even if the layout matches.
    if re.fullmatch(r"-?[0-9]+", native) and re.fullmatch(r"-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", shown):
        return native == shown.replace(",", "")
    # Rendered dates, rounded percentages and times need not be literal
    # matches. Their coordinates must still agree across the whole sheet.
    return bool(record.get("number_format")) and record.get("value_type") in {"number", "date"}


def worksheet_rows(element: dict) -> dict[int, tuple[int | str | None, dict[int, str]]]:
    """Map displayed rows and columns to recorded worksheet coordinates once per table."""
    rows = element["rows"]
    records = element.get("cells")
    if not records:
        return {}
    if "row" in element:
        # XLSX and ODS provide a compact row in the same order as its records.
        if len(rows) != 1 or len(rows[0]) != len(records):
            return {}
        return {1: (element["row"], {j: c["cell"] for j, c in enumerate(records, 1) if c.get("cell")})}

    # Legacy XLS/XLSB readers retain a separate, sheet-wide list of cells.
    # Their HTML projection can omit empty rows but preserves column gaps.
    native = {}
    for record in records:
        address = record.get("cell")
        if not isinstance(address, str):
            return {}
        match = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", address)
        if not match:
            return {}
        row = int(match[2])
        column = 0
        for letter in match[1]:
            column = column * 26 + ord(letter) - ord("A") + 1
        cells = native.setdefault(row, {})
        if row > 1_048_576 or column > 16_384 or column in cells:
            return {}
        cells[column] = record

    # If the legacy reader could not render a grid it may instead project
    # the complete record list into a single line spanning several source rows.
    if len(rows) == 1 and (rows[0] == [c.get("value") for c in records] or (
            len(native) == 1 and len(rows[0]) == len(records) and all("value" not in c for c in records)
    )):
        physical = next(iter(native)) if len(native) == 1 else None
        return {1: (physical, {j: c["cell"] for j, c in enumerate(records, 1)})}

    # A native record containing only whitespace may disappear from the
    # displayed grid. Keep the native coordinates for the writer, but never
    # consume the next non-empty displayed value on behalf of a blank.
    native = {
        r: {col: cell for col, cell in cells.items()
            if "value" not in cell or str(cell["value"]).strip()}
        for r, cells in native.items()
    }
    native = {r: cells for r, cells in native.items() if cells}
    populated = [(i, row) for i, row in enumerate(rows, 1) if any(v.strip() for v in row)]
    if len(populated) != len(native):
        return {}
    aligned = {}
    for (i, row), (physical, cells) in zip(populated, sorted(native.items())):
        if {j for j, value in enumerate(row, 1) if value.strip()} != cells.keys():
            return {}
        if any(not _matches_value(cell, row[j - 1]) for j, cell in cells.items()):
            return {}
        aligned[i] = (physical, {j: cell["cell"] for j, cell in cells.items()})
    return aligned
