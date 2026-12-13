"""Bounded lookups of uncached Excel chart data in the current workbook."""
import re

# Limit expansion both for a single range and across the entire workbook.
MAX_RANGE = 10_000
MAX_POINTS = 50_000
MAX_TEXT = 8 * 1024 * 1024

CELL = r"\$?([A-Za-z]{1,3})\$?([1-9][0-9]{0,6})"
REFERENCE = re.compile(r"=?(?:(?:'((?:[^']|'')+)'|([\w.]+))!)?" + CELL + "(?::" + CELL + ")?")


def local_range(owner, formula, scalar):
    """Parse only local A1 coordinates. Never interpret expressions or open links."""
    from openpyxl.utils.cell import column_index_from_string

    if "[" in formula or "]" in formula:
        raise ValueError("external or structured reference")
    match = REFERENCE.fullmatch(formula.strip())
    if not match:
        raise ValueError("dynamic or unsupported A1 reference")
    quoted, plain, col, row, end_col, end_row = match.groups()
    title = quoted.replace("''", "'") if quoted else plain or owner
    if not title:
        raise ValueError("missing worksheet owner")
    first, last = int(row), int(end_row or row)
    left, right = column_index_from_string(col), column_index_from_string(end_col or col)
    if max(first, last) > 1048576 or max(left, right) > 16384:
        raise ValueError("reference outside worksheet bounds")
    if first != last and left != right:
        raise ValueError("range is not one-dimensional")
    if first > last or left > right:
        raise ValueError("reversed range")
    size = max(last - first, right - left) + 1
    if scalar and size != 1:
        raise ValueError("series name needs one cell")
    if size > MAX_RANGE:
        raise ValueError(f"range exceeds {MAX_RANGE} points")
    return title, range(first, last + 1), range(left, right + 1)


class ChartData:
    """Collect only requested cells. Empty positions are distinct from an unavailable result."""

    def __init__(self, declarations):
        # Include inaccessible tabs and chart sheets in the name index. A
        # missing relationship must never make a different sheet a match.
        self.sheets = {}
        self.folded_names = {}
        for title, path in declarations:
            if not title:
                continue
            self.sheets.setdefault(title, []).append(path)
            self.folded_names.setdefault(title.casefold(), []).append(title)
        self.cells = {}
        self.failures = {}
        self.remaining = MAX_POINTS
        self.output = MAX_POINTS
        self.storage = MAX_TEXT
        self.characters = MAX_TEXT

    def _range(self, owner, formula, axis):
        # Apply the same ownership rule during collection and emission. Folding
        # can give different worksheet names the same key, e.g. Straße and Strasse.
        title, rows, columns = local_range(owner, formula, axis == "tx")
        if title not in self.sheets:
            matches = self.folded_names.get(title.casefold(), ())
            if not matches or title == owner:
                raise ValueError("worksheet is unavailable")
            if len(matches) > 1:
                raise ValueError("ambiguous worksheet name")
            # Case folding alone also maps Straße to Strasse. Only allow
            # ordinary differences of case for an inexact lookup.
            if len(matches[0]) != len(title) or matches[0].lower() != title.lower():
                raise ValueError("worksheet is unavailable")
            title = matches[0]
        paths = self.sheets[title]
        if len(paths) != 1:
            raise ValueError("ambiguous worksheet name")
        if paths[0] is None:
            raise ValueError("worksheet is unavailable")
        return title, rows, columns

    def collect(self, owner, chart):
        for series in chart.iterfind(".//{*}ser"):
            for source in series:
                axis = source.tag.rsplit("}", 1)[-1]
                if axis not in {"tx", "cat", "xVal", "val", "yVal", "bubbleSize"}:
                    continue
                formula = source.findtext(".//{*}f")
                if not formula or source.find(".//{*}pt") is not None or source.find("{*}v") is not None:
                    continue
                try:
                    title, rows, columns = self._range(owner, formula, axis)
                except ValueError:
                    continue  # Report the reason at the chart's actual anchor.
                count = len(rows) * len(columns)
                if count > self.remaining:
                    continue
                self.remaining -= count
                cells = self.cells.setdefault(title, {})
                for row in rows:
                    requested = cells.setdefault(row, {})
                    for column in columns:
                        requested[column] = None

    def store(self, columns, column, value, reason):
        # A shared string can be referenced thousands of times.
        if len(value) > self.storage:
            columns[column] = ("", "workbook chart text limit reached")
            return
        self.storage -= len(value)
        columns[column] = value, reason

    def resolve(self, owner, formula, axis):
        try:
            title, rows, columns = self._range(owner, formula, axis)
        except ValueError as exc:
            return {}, str(exc)
        if title in self.failures:
            return {}, self.failures[title]
        # A chart part can be anchored multiple times. Bound output separately.
        count = len(rows) * len(columns)
        if count > self.output:
            return {}, "workbook chart point limit reached"
        self.output -= count
        values, problem = {}, ""
        for row in rows:
            for column in columns:
                try:
                    value, reason = self.cells[title][row][column] or ("", "")
                except KeyError:
                    return {}, "workbook chart point limit reached"
                if len(value) > self.characters:
                    return {}, "workbook chart text limit reached"
                self.characters -= len(value)
                values[len(values)] = value
                problem = problem or reason
        if not problem and not any(values.values()):
            problem = "no stored values in the range"
        return values, problem
