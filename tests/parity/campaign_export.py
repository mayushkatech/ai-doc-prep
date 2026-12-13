"""Exact export assertions for the final follow-on wave."""

import json
from itertools import takewhile

from bs4 import BeautifulSoup, NavigableString, Tag
from campaign_intake import development
from campaign_reserved import native as reserved
from campaign_wave import AFTER, BEFORE, duplicate_mail, make, source
from openpyxl.utils.cell import coordinate_to_tuple
from wave_405 import email_bytes, zip_bytes

FIELDS = (
    ("pointer", "xml_path", "attributes", "source_format"),
    ("page", "bbox", "ocr_confidence", "method"),
    ("notebook_cell", "cell_type", "cell_id", "execution_count", "output_index", "output_type", "mime_type"),
    ("list_level", "line", "part", "spine_index"),
    ("sheet", "slide", "row", "cell", "table_ref", "sheet_state", "repeated_rows"),
    ("author", "comment_id", "note_id", "comment_ids", "footnote_ids", "endnote_ids", "date"),
    ("shape", "table_depth", "source_row", "source_column", "possible_continuation_of"),
    ("part", "source_format", "line", "cell", "sheet", "slide", "page"),
)
CELL_FIELDS = ("cell", "value_type", "raw_value", "number_format", "duration_seconds", "formula", "formula_attributes",
               "cached", "currency", "repeated_columns", "number-columns-spanned", "number-rows-spanned")
UNDERSCORED_FIELDS = {"list_level", "table_depth", "source_row", "source_column"}
MARK_TAGS = {"bold": "strong", "italic": "em", "underline": "u", "strikethrough": "s", "highlight": "mark",
             "insertion": "ins", "deletion": "del", "code": "code", "superscript": "sup", "subscript": "sub"}
SUPPORTED_MARKS = MARK_TAGS.keys() | {"double_strikethrough", "hidden", "all_caps", "small_caps"}


def label_fields(node, values, fields):
    for name in fields:
        key = "data-" + (name if name in UNDERSCORED_FIELDS else name.replace("_", "-"))
        want = values.get(name)
        actual = node.get(key)
        if want is None or want == {}:
            if actual is not None:
                return False
        elif isinstance(want, (dict, list)):
            if actual is None:
                return False
            try:
                if json.loads(actual) != want:
                    return False
            except (ValueError, TypeError):
                return False
        elif actual != str(want):
            return False
    return True


def run_marks(node, runs):
    expected = [(character, frozenset(run.get("marks", [])) & SUPPORTED_MARKS)
                for run in runs for character in run["text"]]
    tags = {tag: mark for mark, tag in MARK_TAGS.items()}
    observed = []
    for child in node.children:
        if isinstance(child, Tag) and (child.name in {"ol", "ul"} or child.has_attr("data-id")):
            break
        strings = (child,) if isinstance(child, NavigableString) else child.strings
        for string in strings:
            ancestors = takewhile(lambda parent: parent is not node, string.parents)
            active = set()
            for parent in ancestors:
                style = parent.get("data-style")
                if parent.name == "s" and style == "double-strikethrough":
                    active.add("double_strikethrough")
                elif parent.name in tags:
                    active.add(tags[parent.name])
                elif parent.name == "span" and style in {"small_caps", "all_caps"}:
                    active.add(style)
                if parent.has_attr("hidden"):
                    active.add("hidden")
            observed.extend((character, frozenset(active)) for character in string)
    # The HTML writer leaves each list item open when it appends the block's separator.
    if node.name == "li" and observed and observed[-1] == ("\n", frozenset()):
        observed.pop()
    return observed == expected


def expected_cells(element):
    """Locate records using canonical display slots, independently of HTML attributes."""
    records = element.get("cells", [])
    if not records:
        return {}
    grid = element["rows"]
    if any(not isinstance(record.get("cell"), str) for record in records):
        return None
    try:
        coordinates = [coordinate_to_tuple(record["cell"]) for record in records]
    except (ValueError, KeyError):
        return None
    if len(set(coordinates)) != len(records):
        return None

    # Compact rows and the legacy flat values fallback follow record order.
    if len(grid) == 1 and len(grid[0]) == len(records) and (
            "row" in element or grid[0] == [record.get("value") for record in records]
            or all("value" not in record for record in records)):
        return {(0, j): record for j, record in enumerate(records)}

    # A sparse projection can collapse empty physical rows but keeps column gaps.
    populated = [(i, j) for i, row in enumerate(grid) for j, value in enumerate(row) if value.strip()]
    visible = [(r, c, record) for (r, c), record in zip(coordinates, records)
               if "value" not in record or str(record["value"]).strip()]
    display_rows = sorted({i for i, _ in populated})
    source_rows = sorted({r for r, _, _ in visible})
    if len(display_rows) != len(source_rows):
        return None
    row_index = dict(zip(source_rows, display_rows))
    expected = {(row_index[r], c - 1): record for r, c, record in visible}
    return expected if expected.keys() == set(populated) else None


def cell_fields(node, element):
    rows = [row.find_all(["td", "th"], recursive=False) for row in node.find_all("tr")]
    expected = expected_cells(element)
    if expected is None or list(map(len, rows)) != list(map(len, element["rows"])):
        return False
    if not all(label_fields(cell, expected.get((i, j), {}), CELL_FIELDS)
               for i, row in enumerate(rows) for j, cell in enumerate(row)):
        return False
    for item in element.get("formatted_cells", []):
        r, c = item["row"], item["column"]
        if not (0 <= r < len(rows) and 0 <= c < len(rows[r]) and run_marks(rows[r][c], item["runs"])):
            return False
    return True


def check(result, markup, profile):
    dom = BeautifulSoup(markup, "html.parser", preserve_whitespace_tags={"body", "pre", "textarea"})
    nodes = dom.select("body [data-id]")
    elements = result.get("elements", [])
    title = dom.title.get_text() if dom.title else None
    status = dom.find("meta", attrs={"name": "aidocprep-status"})
    warnings = dom.find_all("meta", attrs={"name": "aidocprep-warning"})
    paired = zip(nodes, elements)
    fields = FIELDS[profile]
    return {
        "HTML heading metadata matches the canonical artifact": title == result.get("source")
            and status is not None and status.get("content") == result.get("status")
            and [warning.get("content") for warning in warnings] == result.get("warnings"),
        "HTML data attributes preserve native fields": len(nodes) == len(elements) and all(
            label_fields(node, element, fields) for node, element in paired),
        "HTML cell attributes preserve native types and values": all(
            cell_fields(node, element) for node, element in zip(nodes, elements)
            if element.get("cells") or element.get("formatted_cells")),
        "HTML inline runs preserve the marked character ranges": all(
            run_marks(node, element["runs"]) for node, element in zip(nodes, elements) if element.get("runs")),
    }


def build(key):
    fmt, number = key.split("-")
    offset = int(number) - 1805
    holdout = offset >= 160
    profile, operation = divmod(offset - 160, 5) if holdout else divmod(offset, 8)
    if holdout:
        native = reserved(fmt, 4, profile)
    else:
        native = development(fmt, (profile + 11) % 20)
    data = native[0]
    suffix = fmt.lower()
    leaf = f"Signed & released/Receipt #{profile + 1}.{suffix}"
    if operation % 4 == 0:
        case = make(key, data, fmt, [source(native)], "Full workspace export preserves native fields",
                    endpoint="workspace", preview_count="bounded")
    elif operation % 4 == 1:
        case = make(key, zip_bytes(("open.txt", BEFORE.encode()), (leaf, data), ("close.txt", AFTER.encode())),
                    "ZIP", [source(native, [leaf])], "Full HTML retains metadata for a labelled archive member", endpoint="convert")
    elif operation % 4 == 2:
        wrapper = "Inbound copy.eml"
        content = zip_bytes((wrapper, email_bytes(leaf, data)), ("close.txt", AFTER.encode()))
        case = make(key, content, "ZIP", [source(native, [wrapper, leaf])], "Workspace preserves nested data attributes",
                    endpoint="workspace", preview_count="bounded")
    else:
        content = duplicate_mail([(leaf, data), ("missing.txt", b""), ("close.txt", AFTER.encode())])
        case = make(key, content, "EML", [source(native, [leaf])], "Full HTML retains scoped metadata and actual warnings",
                    warning="missing.txt (empty)", endpoint="convert")
    case.gold["export_fields"] = operation
    return case
