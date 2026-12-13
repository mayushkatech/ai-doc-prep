"""Infer local reading order from visible native lines outside ruled cells."""

import re
from dataclasses import dataclass
from itertools import groupby, pairwise
from statistics import median

from .common import table
from .pdf_geometry import union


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
    numeric = any(sum(bool(re.fullmatch(r"[-+−(£€$₹]*\d[.,\d ]*[%)]?", cell.text))
                      for cell in col[1:]) >= 2 for col in columns[1:])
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


def prose_columns(rows, band, index, regions):
    """Continue established prose margins across line and paragraph breaks."""
    columns = [[cell for cell in col if cell] for col in zip(*band)]
    if len(columns) != 2:
        return columns, index
    left, right = band[0]
    while index < len(rows):
        row = rows[index]
        line, previous = row[0], rows[index - 1][0]
        if len(row) > 2 or line.baseline - previous.baseline > 3.5 * line.height:
            break
        if any(a < right.bbox[0] and c > left.bbox[2] and previous.bbox[3] <= b < d <= line.bbox[1]
               for a, b, c, d in regions):
            break
        at_left = abs(line.bbox[0] - left.bbox[0]) <= .25 * line.height and line.bbox[2] < right.bbox[0]
        at_right = abs(row[-1].bbox[0] - right.bbox[0]) <= .25 * row[-1].height
        if len(row) == 1:
            if not (at_left or at_right):
                break
            columns[0 if at_left else 1].append(line)
            index += 1
            continue
        if not (at_left and at_right):
            break
        # A spacing change ends a table candidate, but the next paragraph may
        # still belong to the same columns. Check the new band independently.
        following = list(aligned_rows(rows, index))
        if borderless_table(following, regions):
            break
        for column, cells in zip(columns, zip(*following)):
            column.extend(cells)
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
        band = list(aligned_rows(rows, i))
        i += len(band)
        if len(band) == 1:
            pending.extend(band[0])
            continue
        # A spanning line breaks the band. Finish both columns above it before
        # restarting at the left margin below it.
        paragraphs(sorted(pending, key=lambda line: line.group))
        pending.clear()
        grid = borderless_table(band, regions)
        if grid:
            tables.append(grid)
        else:
            columns, i = prose_columns(rows, band, i, regions)
            paragraphs(cell for col in columns for cell in col)
    paragraphs(sorted(pending, key=lambda line: line.group))
    return items, glyphs, tables
