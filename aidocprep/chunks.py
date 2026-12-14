"""Source-linked retrieval chunks from an ordered v1 document."""

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import chain, groupby
from typing import BinaryIO

from .parsers.worksheet_export import worksheet_rows
from .parsers.xml_export import xml_label

# Longest vocabulary entry, in bytes, in the supported offline encodings.
_TOKEN_LOOKAHEAD = 128


def _digest(value: dict) -> str:
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256()
    for piece in encoder.iterencode(value):
        digest.update(piece.encode("utf-8", "backslashreplace"))
    return digest.hexdigest()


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
    label: str = ""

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
    location = tuple(e.get(k) for k in ("page", "slide", "sheet", "part", "section"))
    if e.get("source_path") or "attachment" in e or str(e.get("part", "")).startswith("/"):
        # Old documents lack entry numbers. Paths alone cannot distinguish
        # adjacent members of an archive with the same filename.
        entry = e.get("source_entry")
        if (type(entry) is int and entry > 0 and e.get("source_path")
                and e.get("source_format") in {"xlsx", "ods"} and e["type"] == "table" and "sheet" in e):
            return location + (entry, tuple(e["source_path"]), e["source_format"], e.get("attachment"))
        return (e["id"],)
    return location


def _sections(elements: list[dict]) -> Iterator[tuple[Iterator[dict], bool]]:
    """Keep compact XLSX and ODS rows together until a gap or table boundary."""
    next_row = None
    run = 0

    def key(e):
        nonlocal next_row, run
        if (e["type"] == "table" and "sheet" in e and len(e["rows"]) == 1
                and re.fullmatch(r"[1-9][0-9]{0,6}", str(e.get("row", "")))):
            row = int(e["row"])
            if row != next_row:
                run += 1
            next_row = row + e.get("repeated_rows", 1)
            return _owner(e), run, e.get("table_ref")
        next_row = None
        return _owner(e), None, None

    for (_, worksheet_run, _), section in groupby(elements, key):
        yield section, worksheet_run is not None


_VALUE = re.compile(r"[\s(+$€£₹−-]*\d[\d.,:/ \u00a0-]*[%)]?\s*")


def _likely_header(rows: list[list[str]]) -> bool:
    """Do not repeat a date, amount or numeric ID shared in kind by consecutive rows."""
    if len(rows) < 2:
        return False

    def is_value(cell):
        return _VALUE.fullmatch(cell) or _MONEY.fullmatch(cell)

    for first, second in zip(rows[0], rows[1]):
        first, second = first.strip(), second.strip()
        if is_value(first) and is_value(second):
            return False
        # Unlisted currency codes need the same amount shape in both rows.
        # A heading like "QTY 2026" above ordinary counts is still a heading.
        if _CODED_AMOUNT.fullmatch(first) and _CODED_AMOUNT.fullmatch(second):
            return False
    return True


def _table_pieces(element: dict) -> Iterator[_Piece]:
    """Map each projected row back to its original offsets and worksheet cells."""
    rows = element["rows"]
    text = element["text"]
    worksheet = worksheet_rows(element)
    start = 0
    for i, row in enumerate(rows, 1):
        # Embedded line breaks and literal pipes are valid cell values.
        rendered = " | ".join(row)
        end = start + len(rendered)
        if not text.startswith(rendered, start) or (i < len(rows) and text[end:end + 1] != "\n"):
            break
        end += int(i < len(rows))
        if end > start:
            physical, addresses = worksheet.get(i, (None, None))
            yield _Piece(element, start, end, i, start, sheet_row=physical, addresses=addresses)
        start = end
    if start < len(text):
        # A custom reader may project rows differently. Keep the unmatched
        # text without inventing coordinates for it.
        yield _Piece(element, start, len(text))


def _worksheet_units(elements: Iterator[dict], encoding, limit: int,
                     table_headers: str) -> Iterator[tuple[_Piece, list[_Piece]]]:
    """Look ahead one row for header inference. Keep every original element and cell ID."""
    first = next(elements)
    second = next(elements, None)
    repeat = table_headers == "first"
    if table_headers == "auto" and second is not None:
        repeat = (any(cell.get("header") for cell in first.get("cell_structure", ()))
                  or _likely_header([first["rows"][0], second["rows"][0]]))
    headers = []
    for piece in _table_pieces(first):
        yield piece, []
        if second is not None and repeat and piece.row and _fit([], piece, encoding, limit) == piece.end:
            headers.append(replace(piece, role="context"))
    if second is not None:
        for element in chain((second,), elements):
            for piece in _table_pieces(element):
                yield piece, headers if piece.row else []


def _units(elements: Iterator[dict], encoding, limit: int, table_headers: str) -> Iterator[tuple[_Piece, list[_Piece]]]:
    """Yield paragraphs and exact table row slices with repeatable context."""
    heading = []
    for e in elements:
        text = e["text"]
        if not text:
            continue
        if e["type"] != "table":
            piece = _Piece(e, 0, len(text))
            if label := xml_label(e):
                # Include complete XML fields with their labels. A label must
                # never displace or split the source value it describes.
                labelled = replace(piece, label=label + " ")
                if len(label) < limit * _TOKEN_LOOKAHEAD and _fit([], labelled, encoding, limit) == piece.end:
                    piece = labelled
            if e["type"] == "heading":
                yield piece, []
                heading = []
                if _fit([], piece, encoding, limit) == piece.end:
                    heading.append(replace(piece, role="context"))
            else:
                yield piece, heading
            continue

        if table_headers == "auto":
            marked = {c["row"] for c in e.get("cell_structure", ()) if c.get("header")}
            if not marked and _likely_header(e["rows"]):
                marked.add(0)
        else:
            marked = {0} if table_headers == "first" else set()
        headers = []
        for piece in _table_pieces(e):
            yield piece, heading + headers if piece.row else heading
            i = piece.row - 1
            if (i == len(headers) and i in marked
                    and _fit(heading + headers, piece, encoding, limit) == piece.end):
                headers.append(replace(piece, role="context"))


def _parts(pieces: list[_Piece]) -> Iterator[tuple[str, _Piece]]:
    previous = None
    for piece in pieces:
        separator = "\n" if previous is not None and previous is not piece.element else ""
        yield separator + piece.label, piece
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
        # A partial XML label or a value detached from it is ambiguous.
        if piece.label and remaining < len(piece.label) + piece.end - piece.start:
            break
        start = max(piece.start, piece.end - remaining)
        # Overlap is optional. A suffix starting inside a refund could
        # repeat a negative amount as a positive one in the next chunk.
        if start > piece.start:
            price = _price_at_cut(piece, start)
            if price:
                start = price.end()
                if start == piece.end:
                    break
        result.append(replace(piece, role="overlap", start=start))
        if start > piece.start:
            break
        remaining -= len(piece.label) + piece.end - start
    result.reverse()
    # Token boundaries can shift after slicing a BPE sequence.
    return result if len(encoding.encode_ordinary(_render(result))) <= overlap else []


def _fit(prefix: list[_Piece], piece: _Piece, encoding, limit: int) -> int:
    """Return an exclusive source end that fits, or start if no unit fits."""
    before = _render(prefix)
    if prefix and prefix[-1].element is not piece.element:
        before += "\n"
    before += piece.label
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


_SENTENCE = re.compile(r"""(?:[.!?؟]["'”’)\]]*(?=\s)|[。！？।॥]["'”’)\]」』]*)""")


def _sentence_cut(prefix, unit, end, encoding, limit):
    """Prefer complete sentences within the token-safe probe of an oversized paragraph."""
    if unit.element["type"] != "paragraph" or end == unit.end:
        return end
    text = unit.element["text"]
    cut = unit.start
    for match in _SENTENCE.finditer(text, unit.start, end + 1):
        if match.end() <= end:
            cut = match.end()
    if cut == unit.start:
        return end
    while cut < end and text[cut].isspace():
        cut += 1
    # A shorter string can tokenize differently at the final word.
    return cut if _fit(prefix, replace(unit, end=cut), encoding, limit) == cut else end


_CURRENCY = (r"(?:[$€£₹¥₩₽₺₪₫₦₱฿₴]|(?<![a-z])(?:USD|EUR|INR|GBP|JPY|CNY|AUD|CAD|CHF|HKD|SGD|AED|"
             r"NZD|ZAR|BRL|MXN|dollars?|euros?|pounds?|rupees?|yen|yuan)(?![a-z]))")
_GAP = r"[^\S\r\n]*"
_SIGN = rf"(?:[-+−－＋]{_GAP})?"
_NUMBER = r"\d+(?:[.,'’\u00a0\u202f]\d+| \d{3}(?!\d))*"
_AMOUNT = rf"(?:{_SIGN}{_NUMBER}|\({_GAP}{_NUMBER}{_GAP}\))"


def _price_pattern(currency):
    price = rf"(?:{_SIGN}{currency}{_GAP}{_AMOUNT}|{_AMOUNT}{_GAP}{currency})"
    return rf"\({_GAP}{price}{_GAP}\)|{price}"


_MONEY = re.compile(_price_pattern(_CURRENCY), re.IGNORECASE)
_CODED_AMOUNT = re.compile(_price_pattern(r"[A-Z]{3}"))


def _price_at_cut(unit, cut):
    """Detect a split within a price, including signs and accounting parentheses."""
    # Limit the work for a single large cell.
    text = unit.element["text"]
    for match in _MONEY.finditer(text, max(unit.start, cut - 96), min(unit.end, cut + 96)):
        if match.start() < cut < match.end():
            return match
    return None


def _content_cut(prefix, unit, end, encoding, limit, strategy):
    """Avoid separating an amount and its currency at the token boundary."""
    if strategy == "sentence":
        end = _sentence_cut(prefix, unit, end, encoding, limit)
    if end == unit.end:
        return end
    match = _price_at_cut(unit, end)
    if not match or len(encoding.encode_ordinary(match[0])) > limit:
        return end
    if match.start() == unit.start:
        return unit.start if prefix else match.end()
    # Keep a short lead-in, e.g. the reason for a fee, with the price.
    cut = _sentence_cut(prefix, unit, match.start(), encoding, limit)
    if match.start() - cut > 160:
        cut = match.start()
    return cut if _fit(prefix, replace(unit, end=cut), encoding, limit) == cut else end


def _pack(elements: Iterator[dict], encoding, limit: int, overlap: int,
          strategy: str, table_headers: str, worksheet: bool) -> Iterator[list[_Piece]]:
    pending = []
    units = _worksheet_units if worksheet else _units
    for unit, context in units(elements, encoding, limit, table_headers):
        if unit.element["type"] == "heading" and pending:
            yield pending
            pending = []
        if (strategy == "paragraph" and not worksheet and pending and pending[-1].element is not unit.element
                and pending[-1].element["type"] != "heading"):
            yield pending
            pending = list(context)
            if pending and _fit(pending, unit, encoding, limit) == unit.start:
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
            end = _content_cut(pending, unit, end, encoding, limit, strategy)
            if end > unit.start:
                pending.append(replace(unit, end=end))
                unit = replace(unit, start=end)

        while True:
            suffix = []
            # Deferring a price can leave only a repeated heading after a
            # paragraph reset. It is context, with no new source to cite.
            if any(p.role == "content" for p in pending):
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
            end = _content_cut(pending, unit, end, encoding, limit, strategy)
            if end == unit.start:
                # Optional context or overlap displaced an otherwise whole price.
                pending = []
                end = _fit([], unit, encoding, limit)
                end = _content_cut([], unit, end, encoding, limit, strategy)
            pending.append(replace(unit, end=end))
            if end == unit.end:
                break
            unit = replace(unit, start=end)
    if pending:
        yield pending


def iter_chunks(
    document: dict, *, limit: int = 512, overlap: int = 64, tokenizer: str = "o200k_base",
    strategy: str = "balanced", table_headers: str = "auto",
) -> Iterator[dict]:
    """Yield v1 chunks. Source and chunk offsets are half-open Python string indices.

    Concatenate content spans in order per element to recover its exact text.
    Overlap is an upper bound. Heading and header context is budgeted separately
    from overlap, inside the same limit. Empty structural elements have no text.
    Splits favor intact monetary values when they fit in the budget.
    Paragraph mode separates body elements, keeping each table together where
    possible. Sentence mode favors punctuation when dividing long paragraphs.
    Table header context may be inferred, forced to row one or disabled.
    Consecutive worksheet rows share headers within their sheet and table.
    XML labels are unquoted context when they fit alongside the full value.
    """
    if strategy not in ("balanced", "paragraph", "sentence"):
        raise ValueError("Choose a chunk strategy of balanced, paragraph or sentence.")
    if table_headers not in ("auto", "first", "none"):
        raise ValueError("Choose table_headers of auto, first or none.")
    if type(limit) is not int or not 1 <= limit <= 1_000_000:
        raise ValueError("Token limit must be an integer from 1 to 1000000.")
    if type(overlap) is not int or not 0 <= overlap < limit:
        raise ValueError("Token overlap must be an integer from zero to less than the limit.")
    if "element_count" in document or "excerpt" in document:
        raise ValueError("Use the full v1 document for chunks. Workspace previews may be truncated.")
    from .tokenizer import load_tokenizer

    encoding = load_tokenizer(tokenizer)
    digest = _digest({k: v for k, v in document.items() if k != "document_html"})
    for elements, worksheet in _sections(document["elements"]):
        for pieces in _pack(elements, encoding, limit, overlap, strategy, table_headers, worksheet):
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
