"""Resolve retrieval results to exact quotations in a trusted v1 document."""

import re
from bisect import bisect_left, bisect_right
from copy import deepcopy
from dataclasses import replace
from operator import attrgetter, itemgetter

from .chunks import _Piece, _digest, _owner, _render, _spans, _table_pieces
from .parsers.xml_export import xml_label

_ROLES = {"context": 0, "overlap": 1, "content": 2}


def _source_index(document: dict) -> dict:
    if (not isinstance(document, dict) or document.get("schema_version") != "1.0"
            or "element_count" in document or "excerpt" in document
            or document.get("status") not in ("complete", "partial")
            or not isinstance(document.get("elements"), list) or not document["elements"]
            or not isinstance(document.get("warnings"), list)
            or any(not isinstance(document.get(k), str) for k in ("source", "format", "parser"))):
        raise ValueError("Citations require the full v1 document.")
    index = {}
    for position, element in enumerate(document["elements"]):
        if (not isinstance(element, dict) or not isinstance(element.get("text"), str)
                or not isinstance(element.get("type"), str) or not isinstance(element.get("id"), str)
                or not re.fullmatch(r"e[1-9][0-9]*", element["id"]) or element["id"] in index):
            raise ValueError("Expected document elements with text and unique v1 IDs.")
        index[element["id"]] = position, element
    return index


def _resolve(index: dict, spans: list, tables: dict | None) -> list[_Piece]:
    pieces = []
    previous = -1
    previous_end = 0
    row = None
    for span in spans:
        if (not isinstance(span, dict) or not isinstance(span.get("element_id"), str)
                or span["element_id"] not in index
                or span.get("role") not in ("context", "overlap", "content")
                or any(type(span.get(k)) is not int for k in ("start", "end", "chunk_start", "chunk_end"))):
            raise ValueError("Invalid chunk span.")
        position, element = index[span["element_id"]]
        start, end = span["start"], span["end"]
        if not 0 <= start < end <= len(element["text"]):
            raise ValueError("Span offsets fall outside the source element.")
        if (position < previous or (position == previous and start < pieces[-1].end)
                or (pieces and _ROLES[span["role"]] < _ROLES[pieces[-1].role])
                or (pieces and _owner(element) != _owner(pieces[0].element))):
            raise ValueError("Spans must follow reading order within a single source.")
        if element["type"] == "table":
            if tables is None:
                # A one-off citation needs only the prefix through the last cited row.
                if position != previous:
                    rows = _table_pieces(element)
                    row = next(rows, None)
                while row and row.end <= start:
                    row = next(rows, None)
            else:
                if position not in tables:
                    tables[position] = tuple(_table_pieces(element))
                entries = tables[position]
                i = bisect_right(entries, start, key=attrgetter("end"))
                row = entries[i] if i < len(entries) else None
            if row is None or start < row.start or end > row.end:
                raise ValueError("Span crosses a table row boundary.")
            piece = replace(row, start=start, end=end, role=span["role"])
        else:
            piece = _Piece(element, start, end, role=span["role"])
            # Plain v1 chunks and fields too long for a label remain valid.
            # Recompute any extra context from the trusted document. The
            # caller verifies every separator, label and offset below.
            separator = int(previous >= 0 and position != previous)
            if span["chunk_start"] > previous_end + separator and (label := xml_label(element)):
                piece = replace(piece, label=label + " ")
        pieces.append(piece)
        previous = position
        previous_end = span["chunk_end"]
    if not any(p.role == "content" for p in pieces):
        raise ValueError("A chunk must cite at least one content span.")
    return pieces


def _document_digest(document):
    return _digest({k: v for k, v in document.items() if k != "document_html"})


def _revision_runs(piece: _Piece):
    """Map only the quoted characters to Word runs, including generated boundaries."""
    def intersect(runs, offset, **location):
        for index, run in enumerate(runs):
            if offset >= piece.end:
                break
            end = offset + len(run["text"])
            start, stop = max(offset, piece.start), min(end, piece.end)
            if start < stop:
                info = dict(start=start, end=stop, run_index=index, **location)
                if run.get("revisions"):
                    yield dict(info, revisions=deepcopy(run["revisions"]))
                elif run.get("role") == "revision_boundary":
                    yield dict(info, role="revision_boundary")
            offset = end

    element = piece.element
    if not piece.row:
        yield from intersect(element.get("runs", ()), 0)
        return
    cells = element.get("formatted_cells")
    if not cells:
        return
    # Word emits sparse formatted cells in display order. Start at the
    # cited row, and count literal characters inside each cell verbatim.
    row = piece.row - 1
    i = bisect_left(cells, row, key=itemgetter("row"))
    offset = piece.row_start
    for column, value in enumerate(element["rows"][row]):
        if offset >= piece.end or i == len(cells) or cells[i]["row"] != row:
            break
        if cells[i]["column"] == column:
            if offset + len(value) > piece.start:
                yield from intersect(cells[i]["runs"], offset, row=row, column=column)
            i += 1
        offset += len(value) + len(" | ")


class CitationResolver:
    """Validate repeated lookups against a snapshot of one trusted v1 document.

    Build a new resolver after editing the document. The snapshot excludes the
    HTML preview. Table row offsets are indexed on first use, independently
    for each table. Every lookup still verifies the chunk and all its spans.
    """

    def __init__(self, document: dict):
        if not isinstance(document, dict):
            raise ValueError("Citations require the full v1 document.")
        snapshot = deepcopy({k: v for k, v in document.items() if k != "document_html"})
        self._index = _source_index(snapshot)
        self._digest = _digest(snapshot)
        self._source = snapshot["source"]
        self._status = snapshot["status"]
        self._tables = {}

    def cite(self, chunk: dict, *, include_context: bool = False) -> list[dict]:
        """Return exact quotes, optionally including repeated context and overlap."""
        return _cite(chunk, include_context, self._source, self._status,
                     self._index, self._digest, self._tables)


def cite_chunk(document: dict, chunk: dict, *, include_context: bool = False) -> list[dict]:
    """Check both digests and return exact source quotes, one per content span.

    With include_context=True, also return repeated context and overlap in
    chunk order. Every span is checked even when omitted from the result.
    Quotes include original JSON Lines line numbers, JSON pointers and
    nested worksheet entry numbers when recorded in the source document.
    Word revision_runs use zero-based run and cell indexes. Their element
    offsets are clipped to the quoted range.
    XML paths, attributes, tags and content kinds come from the same source.
    Offsets count Unicode code points, with exclusive ends. Supply a trusted
    full document. Digests check consistency, not authorship. This operation
    requires no tokenizer and does not recompute token counts. For repeated
    lookups on the same source, use CitationResolver(document).cite(chunk).
    """
    index = _source_index(document)
    return _cite(chunk, include_context, document["source"], document["status"],
                 index, _document_digest(document), None)


def _cite(chunk, include_context, source, status, index, digest, tables):
    if type(include_context) is not bool:
        raise ValueError("include_context must be a boolean.")
    if (not isinstance(chunk, dict) or chunk.get("schema_version") != "1.0"
            or chunk.get("source") != source or chunk.get("status") != status
            or not isinstance(chunk.get("spans"), list) or not isinstance(chunk.get("text"), str)
            or chunk.get("tokenizer") not in ("o200k_base", "cl100k_base")
            or any(type(chunk.get(k)) is not int for k in ("limit", "token_count", "overlap"))
            or not 1 <= chunk["token_count"] <= chunk["limit"] <= 1_000_000
            or not 0 <= chunk["overlap"] < chunk["limit"]):
        raise ValueError("Expected a v1 chunk from the same source and conversion status.")
    if chunk.get("document_sha256") != digest:
        raise ValueError("The document digest does not match this chunk.")
    if chunk.get("chunk_id") != _digest({k: v for k, v in chunk.items() if k != "chunk_id"}):
        raise ValueError("The chunk ID does not match its contents.")
    pieces = _resolve(index, chunk["spans"], tables)
    expected = _spans(pieces)
    if _render(pieces) != chunk["text"] or _digest({"spans": expected}) != _digest({"spans": chunk["spans"]}):
        raise ValueError("Chunk text, span offsets or locations do not match the source.")
    quotes = []
    for piece, span in zip(pieces, expected):
        if not include_context and piece.role != "content":
            continue
        quote = {**deepcopy(span), "source": source, "document_sha256": chunk["document_sha256"],
                 "chunk_id": chunk["chunk_id"], "quote": piece.text()}
        # Resolve extra source locations only after verifying the original v1
        # spans. Persisted chunks and their digests keep the same shape.
        element = piece.element
        if isinstance(element.get("xml_path"), str):
            for key in ("xml_path", "xml_content", "tag", "attributes"):
                if key in element:
                    quote[key] = deepcopy(element[key])
        if element["type"] == "record":
            if type(element.get("line")) is int and element["line"] > 0:
                quote["line"] = element["line"]
            if isinstance(element.get("pointer"), str):
                quote["pointer"] = element["pointer"]
        elif element["type"] == "table" and type(element.get("source_entry")) is int and element["source_entry"] > 0:
            quote["source_entry"] = element["source_entry"]
        if revisions := list(_revision_runs(piece)):
            quote["revision_runs"] = revisions
        quotes.append(quote)
    return quotes
