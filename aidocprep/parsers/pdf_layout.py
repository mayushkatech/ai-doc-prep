"""Infer local reading order from visible native lines outside ruled cells."""

import re
from dataclasses import dataclass
from itertools import groupby, pairwise
from statistics import median

from .common import table
from .pdf_geometry import union


QUANTITY = re.compile(r"[-+−(£€$₹]*\d[.,\d ]*[%)]?")


@dataclass(slots=True)
class NativeLine:
    group: int
    text: str
    bbox: tuple
    chars: list

    @property
    def height(self):
        return self.bbox[3] - self.bbox[1]

    @property
    def baseline(self):
        # PDFMiner's text matrices use the bottom left as their origin.
        return -self.chars[0].matrix[5]


def baseline_rows(lines):
    rows = []
    for line in sorted(lines, key=lambda line: line.baseline):
        if not rows or line.baseline - rows[-1][0].baseline > .2 * line.height:
            rows.append([])
        rows[-1].append(line)
    for row in rows:
        row.sort(key=lambda line: line.bbox[0])
    return rows


def align(row, anchors, tolerance):
    """Each line must fit a distinct slot, allowing left or right justification."""
    if len(row) < 2 or len(row) * 2 < len(anchors) or len(row) > len(anchors):
        return None
    cells = [None] * len(anchors)
    column = 0
    for line in row:
        while column < len(anchors):
            anchor = anchors[column]
            if min(abs(line.bbox[k] - anchor.bbox[k]) for k in (0, 2)) <= tolerance:
                cells[column] = line
                column += 1
                break
            column += 1
        else:
            return None
    return cells


def aligned_rows(rows, start):
    anchors = rows[start]
    yield anchors
    if len(anchors) < 2:
        return
    height = median(cell.height for cell in anchors)
    if any(right.bbox[0] - left.bbox[2] < height for left, right in pairwise(anchors)):
        return
    spacing = None
    for i in range(start + 1, len(rows)):
        row = rows[i]
        distance = row[0].baseline - rows[i - 1][0].baseline
        if not .75 * height <= distance <= 3.5 * height:
            break
        if spacing is not None and abs(distance - spacing) > .3 * spacing:
            break
        cells = align(row, anchors, .25 * height)
        if cells is None:
            break
        spacing = spacing or distance
        yield cells


def distinctive_header(rows):
    """Text-only columns need additional evidence beyond aligned short phrases."""
    header = rows[0]
    if len(header) < 3 or any(len(cell.text.split()) > 3 for row in rows for cell in row if cell):
        return False
    body = [cell for row in rows[1:] for cell in row if cell]
    body_fonts = {cell.chars[0].fontname for cell in body}
    return (all(cell.chars[0].fontname not in body_fonts for cell in header)
            or min(cell.height for cell in header) > 1.15 * median(cell.height for cell in body))


def borderless_table(rows, regions):
    if len(rows) < 3:
        return None
    columns = [[cell for cell in col if cell] for col in zip(*rows)]
    if any(len(col) < 2 for col in columns):
        return None
    if len(columns) == 2 and any(len(cell.text.split()) > 4 for cell in columns[0]):
        # Lines of prose alongside page or line numbers are ambiguous.
        return None
    # Ordinary prose can have the same margins and line spacing in both columns.
    # Look for repeated standalone quantities or a visually distinct header.
    numeric = any(sum(bool(QUANTITY.fullmatch(cell.text)) for cell in col[1:]) >= 2
                  for col in columns[1:])
    if not numeric and not distinctive_header(rows):
        return None
    boxes = [union(cell.bbox for cell in col) for col in columns]
    if any(a[2] >= b[0] for a, b in pairwise(boxes)):
        return None
    bbox = union(boxes)
    if any(a < bbox[2] and c > bbox[0] and b < bbox[3] and d > bbox[1] for a, b, c, d in regions):
        return None
    return table([[cell.text if cell else "" for cell in row] for row in rows], bbox=bbox,
                 row_bboxes=[union(cell.bbox for cell in row if cell) for row in rows],
                 column_edges=[bbox[0], *((a[2] + b[0]) / 2 for a, b in pairwise(boxes)), bbox[2]])


def layout_band(rows, index, regions):
    """A centered heading may share neither edge with right-aligned amounts."""
    band = list(aligned_rows(rows, index))
    grid = borderless_table(band, regions)
    header = band[0]
    if len(header) < 2 or index + max(2, len(band)) >= len(rows):
        return band, grid
    first = rows[index + 1]
    if len(first) != len(header) or any(QUANTITY.fullmatch(cell.text) for cell in header):
        return band, grid
    height = median(cell.height for cell in first)
    # Each label must sit above its own value, with a real gutter between
    # labels. Do not attach a nearby title, prose or totals to a table.
    if (any(right.bbox[0] - left.bbox[2] < height for left, right in pairwise(header))
            or any(label.bbox[0] >= value.bbox[2] or label.bbox[2] <= value.bbox[0]
                   for label, value in zip(header, first))
            or not .75 * height <= first[0].baseline - header[0].baseline <= 3.5 * height):
        return band, grid
    # One early amount can coincidentally align with a label's left edge.
    # Prefer body anchors only when they recover a longer, validated table.
    candidate = [header, *aligned_rows(rows, index + 1)]
    if len(candidate) > len(band) and (extended := borderless_table(candidate, regions)):
        return candidate, extended
    return band, grid


def prose_columns(rows, band, index, regions):
    """Continue established prose margins across line and paragraph breaks."""
    columns = [[cell for cell in col if cell] for col in zip(*band)]
    margins = [cell.bbox[0] for cell in band[0]]
    while index < len(rows):
        row = rows[index]
        line, previous = row[0], rows[index - 1][0]
        if len(row) > len(columns) or line.baseline - previous.baseline > 3.5 * line.height:
            break
        if any(a < margins[-1] and c > band[0][0].bbox[2] and previous.bbox[3] <= b < d <= line.bbox[1]
               for a, b, c, d in regions):
            break
        # A short column may end before its neighbors. Match each remaining
        # line to a distinct original margin and stop at a spanning heading.
        slots = []
        for cell in row:
            slot = next((j for j in range(slots[-1]+1 if slots else 0, len(margins))
                         if abs(cell.bbox[0] - margins[j]) <= .25 * cell.height), None)
            if slot is None or (slot+1 < len(margins) and cell.bbox[2] >= margins[slot+1]):
                break
            slots.append(slot)
        if len(slots) != len(row):
            break
        # A spacing change ends a table candidate, but the next paragraph may
        # still belong to the same columns. Check the new band independently.
        following, grid = layout_band(rows, index, regions)
        if grid:
            break
        for slot, cells in zip(slots, zip(*following)):
            columns[slot].extend(cell for cell in cells if cell)
        index += len(following)
    return columns, index


def native_layout(lines, regions):
    """Preserve PDFMiner's box grouping outside corroborated parallel columns."""
    items, glyphs, tables = [], [], []

    def paragraphs(ordered):
        for _, group in groupby(ordered, key=lambda line: line.group):
            block = list(group)
            items.append({"type": "paragraph", "text": "\n".join(line.text for line in block),
                          "bbox": union(line.bbox for line in block)})
            glyphs.append([char for line in block for char in line.chars])

    if len(lines) < 4 or any(not line.chars or not line.chars[0].upright for line in lines):
        paragraphs(lines)
        return items, glyphs, tables

    pending = []
    rows = baseline_rows(lines)
    i = 0
    while i < len(rows):
        band, grid = layout_band(rows, i, regions)
        i += len(band)
        if len(band) == 1:
            pending.extend(band[0])
            continue
        # A spanning line breaks the band. Finish all columns above it before
        # restarting at the left margin below it.
        paragraphs(sorted(pending, key=lambda line: line.group))
        pending.clear()
        if grid:
            tables.append(grid)
        else:
            columns, i = prose_columns(rows, band, i, regions)
            paragraphs(cell for col in columns for cell in col)
    paragraphs(sorted(pending, key=lambda line: line.group))
    return items, glyphs, tables
