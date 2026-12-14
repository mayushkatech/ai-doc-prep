"""Opt-in checks on extracted OCR identifiers. Never replace the transcription."""
import re
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass

_SPACE = r"[^\S\r\n\v\f\x85\u2028\u2029]"
_TOKEN = re.compile(r"\S+")
_NEXT = re.compile(_SPACE + r"+(\S+)")


def _matches(char, kind):
    if kind == "A":
        return "A" <= char <= "Z"
    if kind == "9":
        return "0" <= char <= "9"
    if kind == "X":
        return char.isascii() and char.isalnum()
    return char == kind


@dataclass(frozen=True, kw_only=True)
class OCRField:
    """Validate a labeled value, a zero-based column, or a whole OCR block.

    A mask uses A for an uppercase ASCII letter, 9 for a digit, X for an
    ASCII letter or digit, and literal separators. Use a local membership
    set or a pure check function for constraints beyond the printed shape.
    """

    label: str | None = None
    column: int | None = None
    start_row: int = 1
    pattern: str | None = None
    allowed_values: frozenset[str] | None = None
    checksum: Callable[[str], bool] | None = None
    min_occurrences: int = 0
    suggest: bool = False

    def __post_init__(self):
        if self.label is not None:
            if not isinstance(self.label, str) or not self.label.strip() or self.column is not None:
                raise ValueError("Choose a nonempty OCR label or a column.")
            object.__setattr__(self, "label", " ".join(self.label.split()))
            if not self.label.rstrip(":# "):
                raise ValueError("An OCR label needs text before the separator.")
        if type(self.min_occurrences) is not int or self.min_occurrences < 0:
            raise ValueError("min_occurrences must be a nonnegative integer.")
        if type(self.suggest) is not bool or (self.suggest and not self.pattern):
            raise ValueError("suggest must be a boolean and suggestions require a pattern.")
        for value in (self.start_row, self.column if self.column is not None else 0):
            if type(value) is not int or value < 0:
                raise ValueError("OCR column and start_row must be nonnegative integers.")
        if self.pattern is not None and (
            not isinstance(self.pattern, str) or not self.pattern
            or any(c not in "A9X-./_:" for c in self.pattern)
        ):
            raise ValueError("Use A, 9, X and literal separators -./_: in the OCR pattern.")
        if self.allowed_values is not None:
            if isinstance(self.allowed_values, str):
                raise ValueError("Provide a collection of allowed identifiers.")
            allowed = frozenset(self.allowed_values)
            if not allowed or not all(isinstance(x, str) and x for x in allowed):
                raise ValueError("Expected nonempty strings in allowed_values.")
            object.__setattr__(self, "allowed_values", allowed)
        if self.checksum is not None and not callable(self.checksum):
            raise ValueError("Expected a callable for checksum.")
        if self.pattern is None and self.allowed_values is None and self.checksum is None:
            raise ValueError("Specify a pattern, allowed_values or a checksum.")

    @property
    def name(self):
        if self.label is not None:
            return self.label
        return f"column {self.column}" if self.column is not None else "identifier"

    def issue(self, value: str) -> str | None:
        """Check a single field, including leading zeroes. A valid shape is not proof of identity."""
        if not value:
            return "missing_value"
        if any(c.isspace() for c in value):
            return "split_value"
        if self.pattern is not None:
            if len(value) != len(self.pattern):
                return "format_mismatch"
            if any(not _matches(char, kind) for char, kind in zip(value, self.pattern)):
                return "format_mismatch"
        if self.allowed_values is not None and value not in self.allowed_values:
            return "unknown_identifier"
        if self.checksum is not None:
            try:
                if not self.checksum(value):
                    return "checksum_failed"
            except (MemoryError, SystemError):
                raise
            except Exception:
                return "checksum_unavailable"
        return None

    def values(self, text):
        """Return an identifier after each matching label, keeping a split pair visible."""
        for start, end in self.spans(text):
            yield text[start:end]

    def _prefix(self):
        label = re.escape(self.label.rstrip(":# ")).replace(r"\ ", _SPACE + "+")
        return re.compile(r"(?<!\w)" + label + r"(?!\w)" + _SPACE + "*(?:[:#]" + _SPACE + "*)?", re.I)

    def spans(self, text, labels=None):
        """Locate values on one line, preserving offsets for OCR word coordinates."""
        if self.label is None:
            start = len(text) - len(text.lstrip())
            yield start, start + len(text.strip())
            return
        if labels is None:
            labels = label_positions(text, (self,))
        for match in self._prefix().finditer(text):
            offset = match.end()
            if labels.get(match.start()) != offset:
                continue
            token = _TOKEN.match(text, offset)
            if not token or offset in labels:
                yield offset, offset
                continue
            end = token.end()
            if self.pattern and len(token[0]) < len(self.pattern):
                following = _NEXT.match(text, end)
                if (following and len(token[0] + following[1]) == len(self.pattern)
                        and following.start(1) not in labels):
                    end = following.end()
            yield offset, end

    def entries(self, element, labels):
        """Yield the value, table address and whether it starts at a token boundary."""
        if self.column is not None:
            for i, row in enumerate(element.get("rows", ())):
                if i >= self.start_row:
                    yield row[self.column].strip() if self.column < len(row) else "", i, self.column, True
        elif "rows" not in element:
            text = element["text"]
            for start, end in self.spans(text, labels):
                yield text[start:end], None, None, start == 0 or text[start-1].isspace()


def label_positions(text, fields):
    """Resolve overlapping labels once, preferring the longest at each starting point."""
    ends = {}
    for field in fields:
        if field.label:
            for match in field._prefix().finditer(text):
                start = match.start()
                ends[start] = max(ends.get(start, 0), match.end())
    positions = {}
    last = 0
    for start in sorted(ends):
        if start >= last:
            last = positions[start] = ends[start]
    return positions


def _cell_bounds(element, row, column):
    bounds = element.get("row_bboxes", ())
    box = bounds[row] if row < len(bounds) else element["bbox"]
    edges = element.get("column_edges", ())
    if column + 1 < len(edges):
        return [edges[column], box[1], edges[column + 1], box[3]]
    return box


def review_element(element, fields, *, readings=None):
    """Apply rules after layout so a missing cell and an empty reading remain distinguishable."""
    if not fields or element.get("method") != "ocr" or not element.get("bbox"):
        return element
    marks = [dict(m) for m in element.get("ocr_review", ())]
    labels = label_positions(element["text"], fields) if "rows" not in element else {}
    frequencies = Counter(element["text"].split()) if labels and marks else {}
    original = {}
    for mark in marks:
        key = (mark.get("row"), mark.get("column"), mark["text"], mark.get("field"))
        original.setdefault(key, deque()).append(mark)

    def inspect(field, value, row, col, standalone):
        issue = field.issue(value)
        if not issue:
            return {"text": value}
        # Rules can arrive in any order. A repeated value under a different
        # label must never lend this field its box, score or alternate reading.
        matches = None
        if standalone:
            matches = original.get((row, col, value, field.name))
            if not matches and (row is not None or not field.label or frequencies.get(value) == 1):
                matches = original.get((row, col, value, None))
        if matches:
            mark = matches.popleft()
        else:
            mark = {"text": value, "bbox": element["bbox"]}
            if row is not None:
                mark.update(row=row, column=col, bbox=_cell_bounds(element, row, col))
                scores = element.get("cell_ocr_confidence", ())
                if row < len(scores) and col < len(scores[row]) and scores[row][col] is not None and value:
                    mark["confidence"] = scores[row][col]
            elif value == element["text"] and "ocr_confidence" in element:
                mark["confidence"] = element["ocr_confidence"]
            marks.append(mark)
        mark.update(field=field.name, field_issue=issue)
        return mark

    for index, field in enumerate(fields):
        for value, row, col, standalone in field.entries(element, labels):
            mark = inspect(field, value, row, col, standalone)
            if readings is not None and (field.min_occurrences or field.suggest):
                if row is None:
                    precise = value == element["text"].strip() or tuple(mark.get("bbox", ())) != tuple(element["bbox"])
                else:
                    precise = (col + 1 < len(element.get("column_edges", ()))
                               and row < len(element.get("row_bboxes", ())))
                readings[index].append((mark, precise))
    return dict(element, ocr_review=marks) if marks else element
