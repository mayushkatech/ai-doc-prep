"""Source-linked retrieval chunks from an ordered v1 document."""

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import groupby
from typing import BinaryIO

# Longest vocabulary entry, in bytes, in the supported offline encodings.
_TOKEN_LOOKAHEAD = 128


def _digest(value: dict) -> str:
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256()
    for piece in encoder.iterencode(value):
        digest.update(piece.encode("utf-8", "backslashreplace"))
    return digest.hexdigest()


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


def _worksheet_rows(element: dict) -> dict[int, tuple[int | str | None, dict[int, str]]]:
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
    if len(rows) == 1 and rows[0] == [c.get("value") for c in records]:
        physical = next(iter(native)) if len(native) == 1 else None
        return {1: (physical, {j: c["cell"] for j, c in enumerate(records, 1)})}

    populated = [(i, row) for i, row in enumerate(rows, 1) if any(row)]
    if len(populated) != len(native):
        return {}
    aligned = {}
    for (i, row), (physical, cells) in zip(populated, sorted(native.items())):
        if {j for j, value in enumerate(row, 1) if value} != cells.keys():
            return {}
        if any(not _matches_value(cell, row[j - 1]) for j, cell in cells.items()):
            return {}
        aligned[i] = (physical, {j: cell["cell"] for j, cell in cells.items()})
    return aligned


@dataclass(frozen=True)
class _Piece:
    element: dict
    start: int
    end: int
    row: int = 0
    row_start: int = 0
    role: str = "content"
    sheet_row: int | str | None = None
    addresses: dict[int, str] | None = None

    def text(self) -> str:
        return self.element["text"][self.start:self.end]

    def cite(self, offset: int) -> dict:
        e = self.element
        span = {
            "element_id": e["id"], "start": self.start, "end": self.end,
            "chunk_start": offset, "chunk_end": offset + self.end - self.start,
            "role": self.role,
        }
        for field in ("page", "slide", "sheet", "row", "cell", "part", "notebook_cell", "attachment",
                      "source_row", "source_column", "source_format"):
            if e.get(field) is not None:
                span[field] = e[field]
        if "source_path" in e:
            span["source_path"] = list(e["source_path"])
        if self.row:
            row = e["rows"][self.row - 1]
            if "sheet" in e:
                span["display_row"] = self.row
            if self.sheet_row is not None:
                span["row"] = self.sheet_row
            elif not e.get("cells") or not any(row):
                span.setdefault("row", self.row)
            # The displayed worksheet can be sparse. Cite only addresses whose
            # actual cell text intersects this fragment, never inferred A1s.
            columns, cells = [], []
            pos = self.row_start
            for i, value in enumerate(row):
                if pos >= self.end:
                    break
                if value and pos + len(value) > self.start:
                    columns.append(i + 1)
                    if self.addresses and i + 1 in self.addresses:
                        cells.append(self.addresses[i + 1])
                pos += len(value) + len(" | ")
            if columns:
                span["columns"] = columns
            if cells:
                span["cells"] = cells
        return span


def _owner(e: dict) -> tuple:
    # v1 paths contain names, not archive entry numbers. Even two adjacent,
    # identical paths can denote different attachments.
    if e.get("source_path") or "attachment" in e or str(e.get("part", "")).startswith("/"):
        return (e["id"],)
    return tuple(e.get(k) for k in ("page", "slide", "sheet", "part", "section"))


def _units(elements: Iterator[dict], encoding, limit: int) -> Iterator[tuple[_Piece, list[_Piece]]]:
    """Yield paragraphs and exact table row slices with repeatable context."""
    heading = []
    for e in elements:
        text = e["text"]
        if not text:
            continue
        if e["type"] != "table":
            piece = _Piece(e, 0, len(text))
            if e["type"] == "heading":
                yield piece, []
                heading = []
                if _fit([], piece, encoding, limit) == piece.end:
                    heading.append(replace(piece, role="context"))
            else:
                yield piece, heading
            continue

        # Embedded line breaks and literal pipes are valid cell values. Use
        # the reader's projection, never split the element text on delimiters.
        rows = e["rows"]
        worksheet = _worksheet_rows(e)
        marked = {c["row"] for c in e.get("cell_structure", ()) if c.get("header")}
        if not marked and len(rows) > 1:
            marked.add(0)
        headers = []
        start = 0
        for i, row in enumerate(rows):
            rendered = " | ".join(row)
            end = start + len(rendered)
            if not text.startswith(rendered, start) or (i + 1 < len(rows) and text[end:end + 1] != "\n"):
                # Custom readers can supply a different projection. Retain
                # unmatched text without inventing coordinates for it.
                break
            end += int(i + 1 < len(rows))
            physical, addresses = worksheet.get(i + 1, (None, None))
            piece = _Piece(e, start, end, i + 1, start, sheet_row=physical, addresses=addresses)
            if end > start:
                yield piece, heading + headers
                if (i == len(headers) and i in marked
                        and _fit(heading + headers, piece, encoding, limit) == end):
                    headers.append(replace(piece, role="context"))
            start = end
        if start < len(text):
            yield _Piece(e, start, len(text)), heading


def _parts(pieces: list[_Piece]) -> Iterator[tuple[str, _Piece]]:
    previous = None
    for piece in pieces:
        yield ("\n" if previous is not None and previous is not piece.element else ""), piece
        previous = piece.element


def _render(pieces: list[_Piece]) -> str:
    return "".join(separator + piece.text() for separator, piece in _parts(pieces))


def _spans(pieces: list[_Piece]) -> list[dict]:
    spans = []
    offset = 0
    for separator, piece in _parts(pieces):
        span = piece.cite(offset + len(separator))
        spans.append(span)
        offset = span["chunk_end"]
    return spans


def _tail(pieces: list[_Piece], repeated: set[tuple], encoding, overlap: int) -> list[_Piece]:
    """Map a token suffix back to Unicode-safe source ranges."""
    if not overlap:
        return []
    content = []
    for piece in reversed(pieces):
        # Only a contiguous suffix is eligible. Stop at repeated context.
        if piece.role != "content" or (piece.element["id"], piece.row) in repeated:
            break
        content.append(piece)
    content.reverse()
    tokens = encoding.encode_ordinary(_render(content))[-overlap:]
    suffix = encoding.decode(tokens, errors="ignore")
    remaining = len(suffix)
    result = []
    for piece in reversed(content):
        if result and result[-1].element is not piece.element:
            remaining -= 1
        if remaining <= 0:
            break
        start = max(piece.start, piece.end - remaining)
        result.append(replace(piece, role="overlap", start=start))
        remaining -= piece.end - start
    result.reverse()
    # Token boundaries can shift after slicing a BPE sequence.
    return result if len(encoding.encode_ordinary(_render(result))) <= overlap else []


def _fit(prefix: list[_Piece], piece: _Piece, encoding, limit: int) -> int:
    """Return an exclusive source end that fits, or start if no unit fits."""
    before = _render(prefix)
    if prefix and prefix[-1].element is not piece.element:
        before += "\n"
    # A single large cell can be many MiB. Bound the first probe and grow it
    # only for highly compressible input, never encode the whole remaining cell.
    size = min(limit * 4, 8192) + _TOKEN_LOOKAHEAD
    while True:
        end = min(piece.end, piece.start + size)
        candidate = before + piece.element["text"][piece.start:end]
        tokens = encoding.encode_ordinary(candidate)
        if len(tokens) > limit:
            # A token may terminate in the middle of a UTF-8 sequence. Dropping
            # incomplete trailing bytes moves the boundary to a code point.
            cut = len(encoding.decode(tokens[:limit], errors="ignore")) - len(before)
            if end < piece.end and size - cut < _TOKEN_LOOKAHEAD:
                # A word cut short by the probe may cost more tokens than
                # the complete word. Leave room for a final merge.
                size *= 2
                continue
            while cut > 0 and len(encoding.encode_ordinary(candidate[:len(before) + cut])) > limit:
                cut -= 1
            if cut <= 0:
                # Tokenization of a short prefix may differ at its right edge.
                cut = int(len(encoding.encode_ordinary(candidate[:len(before) + 1])) <= limit)
            return piece.start + cut
        if end == piece.end:
            return end
        size *= 2


def _pack(elements: Iterator[dict], encoding, limit: int, overlap: int) -> Iterator[list[_Piece]]:
    pending = []
    for unit, context in _units(elements, encoding, limit):
        if unit.element["type"] == "heading" and pending:
            yield pending
            pending = []
        end = _fit(pending, unit, encoding, limit)
        if end == unit.end:
            pending.append(unit)
            continue

        repeated = {(p.element["id"], p.row) for p in context}
        # Keep a heading/header with the start of an oversized body instead
        # of emitting a chunk containing only the prefix we will repeat.
        if pending and end > unit.start and all(
            p.role != "content" or (p.element["id"], p.row) in repeated for p in pending
        ):
            pending.append(replace(unit, end=end))
            unit = replace(unit, start=end)

        while True:
            suffix = []
            if pending:
                yield pending
                suffix = _tail(pending, repeated, encoding, overlap)
            pending = context + suffix
            end = _fit(pending, unit, encoding, limit)
            if suffix and end < unit.end:
                # Prefer keeping the entire next paragraph/row intact.
                without = _fit(context, unit, encoding, limit)
                if without == unit.end or end == unit.start:
                    pending, end = list(context), without
            if end == unit.start and pending:
                # Context is optional if it would prevent forward progress.
                pending = []
                end = _fit([], unit, encoding, limit)
            if end == unit.start:
                raise ValueError(
                    f"Token limit {limit} cannot fit a Unicode character in "
                    f"{unit.element['id']} at offset {unit.start}. Increase the token limit."
                )
            pending.append(replace(unit, end=end))
            if end == unit.end:
                break
            unit = replace(unit, start=end)
    if pending:
        yield pending


def iter_chunks(
    document: dict, *, limit: int = 512, overlap: int = 64, tokenizer: str = "o200k_base"
) -> Iterator[dict]:
    """Yield v1 chunks. Source and chunk offsets are half-open Python string indices.

    Concatenate content spans in order per element to recover its exact text.
    Overlap is an upper bound. Heading and header context is budgeted separately
    from overlap, inside the same limit. Empty structural elements have no text.
    """
    if type(limit) is not int or not 1 <= limit <= 1_000_000:
        raise ValueError("Token limit must be an integer from 1 to 1000000.")
    if type(overlap) is not int or not 0 <= overlap < limit:
        raise ValueError("Token overlap must be an integer from zero to less than the limit.")
    if "element_count" in document or "excerpt" in document:
        raise ValueError("Use the full v1 document for chunks. Workspace previews may be truncated.")
    from .tokenizer import load_tokenizer

    encoding = load_tokenizer(tokenizer)
    digest = _digest({k: v for k, v in document.items() if k != "document_html"})
    for _, elements in groupby(document["elements"], key=_owner):
        for pieces in _pack(elements, encoding, limit, overlap):
            text = _render(pieces)
            chunk = {
                "schema_version": "1.0", "source": document["source"], "status": document["status"],
                "document_sha256": digest, "tokenizer": tokenizer, "limit": limit, "overlap": overlap,
                "token_count": len(encoding.encode_ordinary(text)), "text": text, "spans": _spans(pieces),
            }
            yield {**chunk, "chunk_id": _digest(chunk)}


def write_chunks(document: dict, output: BinaryIO, **options) -> int:
    """Write UTF-8 JSON Lines to a binary stream and return the chunk count."""
    count = 0
    for count, chunk in enumerate(iter_chunks(document, **options), 1):
        line = json.dumps(chunk, ensure_ascii=False, separators=(",", ":")) + "\n"
        data = line.encode("utf-8", "backslashreplace")
        if output.write(data) != len(data):
            raise OSError(f"Incomplete write of chunk {count}.")
    return count
