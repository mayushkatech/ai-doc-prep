import codecs
import csv
import io
import json
import re
import unicodedata
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from pathlib import PurePosixPath

STANDARD_BYTES = 20 * 1024 * 1024
_ENCODINGS = {
    "ascii", "utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be",
    "utf-32", "utf-32-le", "utf-32-be", "shift_jis", "cp932", "euc_jp",
    "euc_kr", "gbk", "gb18030", "big5", "koi8-r", "cp437", "cp850",
    *(f"cp{i}" for i in range(1250, 1259)),
    *(f"iso8859-{i}" for i in range(1, 17)),
}


def text_encoding(name: str) -> str:
    """Normalize aliases for supported text encodings, excluding transformation codecs."""
    if isinstance(name, str) and name.strip():
        try:
            encoding = codecs.lookup(name).name
        except (LookupError, ValueError):
            pass
        else:
            if encoding in _ENCODINGS:
                return encoding
    raise ValueError("Unsupported text encoding. Try utf-8, windows-1252 or latin-1.")


class ParseError(ValueError):
    def __init__(self, code, message, fmt=None):
        super().__init__(message)
        self.code = code
        self.fmt = fmt


def default_recognition():
    from .recognition import Recognition
    return Recognition("auto")


@dataclass
class Report:
    warnings: list = field(default_factory=list)
    partial: bool = False
    format: str = ""
    parser: str = ""
    title: str = ""

    recognition: object = field(default_factory=default_recognition, repr=False, compare=False)
    restrict_legacy: bool = False
    encoding: str | None = None
    delimiter: str | None = None
    stream_delimited: bool = field(default=False, repr=False, compare=False)

    def child_report(self):
        return Report(recognition=self.recognition, restrict_legacy=self.restrict_legacy)

    def skip(self, reason):
        self.partial = True
        if reason not in self.warnings and len(self.warnings) < 200:
            self.warnings.append(reason)


def archive(data, *, large_workbook=False):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ParseError("damaged", "The ZIP directory is missing or damaged.") from exc
    entries = z.infolist()
    expanded = sum(i.file_size for i in entries)
    if large_workbook and "xl/workbook.xml" in z.NameToInfo:
        # Worksheets are read incrementally. Keep the existing limit on parts
        # materialized in memory, including shared strings and styles.
        streamed = sum(i.file_size for i in entries if re.fullmatch(r"xl/worksheets/[^/]+\.xml", i.filename))
        if expanded > 1024**3:
            z.close()
            raise ParseError("limit", "Workbook exceeds 1 GiB expanded.")
        expanded -= streamed
    if len(entries) > 3000 or expanded > 80 * 1024 * 1024:
        z.close()
        raise ParseError("limit", "Archive exceeds 3,000 entries or 80 MB expanded.")
    return z


def extension(name):
    return PurePosixPath(name.replace("\\", "/")).suffix.lower().lstrip(".")


def paragraphs(text, markdown=False):
    pending = []
    for line in [*text.splitlines(), ""]:
        line = line.strip()
        heading = markdown and re.match(r"^(#{1,6})\s+(.+)$", line)
        item = markdown and re.match(r"^(?:[-*+] |\d+[.)] )(.+)$", line)
        if pending and (heading or item or not line):
            yield {"type": "paragraph", "text": " ".join(pending)}
            pending.clear()
        if heading:
            yield {"type": "heading", "level": len(heading[1]), "text": heading[2]}
        elif item:
            yield {"type": "list_item", "text": item[1]}
        elif line:
            pending.append(line)


@dataclass(frozen=True)
class StreamedRows:
    """Replay the validated prefix of a delimited source for each export."""

    read: Callable[[], Iterator[list[str]]]
    count: int
    ragged: bool
    has_content: bool

    def __len__(self):
        return self.count

    def __iter__(self):
        return islice(self.read(), self.count)


def table(rows, **meta):
    if isinstance(rows, list) and len(rows) == 1:
        text = " | ".join(rows[0])
    else:
        # Joining a generator first materializes every row string.
        with io.StringIO() as projection:
            for i, row in enumerate(rows):
                if i:
                    projection.write("\n")
                projection.write(" | ".join(row))
            text = projection.getvalue()
    return {"type": "table", "text": text, "rows": rows, **meta}


_UTF8_CHARACTER = re.compile(r"[^\x00-\x7f\udc80-\udcff]")


def _has_utf8_character(data):
    # Keep a valid multibyte sequence across block boundaries, even when
    # the malformed byte comes first. Avoid a second full string for a CSV.
    size = 64 * 1024
    blocks = (data[i:i + size] for i in range(0, len(data), size))
    return any(_UTF8_CHARACTER.search(block)
               for block in codecs.iterdecode(blocks, "utf-8", "surrogateescape"))


def decode(data, *, allow_vertical_tab=False, encoding=None, report=None):
    if encoding is None and data.startswith(codecs.BOM_UTF8):
        encoding = "utf-8"
    if encoding is not None:
        try:
            # Keep offsets relative to the whole file, including its marker.
            codec = "utf-8" if encoding == "utf-8-sig" else encoding
            text = data.decode(codec).removeprefix("\ufeff")
        except UnicodeDecodeError as exc:
            raise ParseError("damaged", f"Cannot decode input as {encoding} at byte offset {exc.start} "
                             "(zero-based). Repair the file or check the selected encoding.") from exc
        except UnicodeError as exc:
            raise ParseError("damaged", f"Cannot decode input as {encoding}. Check the selected encoding.") from exc
        _check_controls(text, allow_vertical_tab)
        return text, encoding
    for bom, encoding in [(b"\xff\xfe\0\0", "utf-32"), (b"\0\0\xfe\xff", "utf-32"),
                          (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")]:
        if data.startswith(bom):
            return data.decode(encoding), encoding
    sample = data[:8192]
    if b"\0" in sample:
        # Excel and Windows tools sometimes omit the BOM from UTF-16 text.
        for parity, encoding in [(1, "utf-16-le"), (0, "utf-16-be")]:
            lane = sample[parity::2]
            if len(lane) >= 3 and lane.count(0) >= len(lane) * .8 and not sample[1-parity::2].count(0):
                decoded = data.decode(encoding)
                if all(ch.isprintable() or ch.isspace() or unicodedata.category(ch) == "Cf" for ch in decoded):
                    return decoded, encoding
        raise ParseError("unsupported", "This binary format has no registered document reader.")
    try:
        text, encoding = data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError as exc:
        text, encoding = data.decode("cp1252"), "windows-1252"
        if report is not None and _has_utf8_character(data):
            report.skip(f"Mixed encoding signals. Invalid UTF-8 at byte offset {exc.start} (zero-based). "
                        "Used Windows-1252. Some text may be incorrect. Verify the source encoding "
                        "and select it explicitly or export the file as UTF-8.")
    _check_controls(text, allow_vertical_tab)
    return text, encoding


def _check_controls(text, allow_vertical_tab):
    allowed_controls = "\t\n\r\f\v" if allow_vertical_tab else "\t\n\r\f"
    if any(ord(c) < 32 and c not in allowed_controls for c in text[:8192]):
        raise ParseError("unsupported", "The file contains unrecognized binary data.")


def json_lines_text(data: bytes) -> str:
    """Isolate bad UTF-8 bytes until the reader can reject just their source line."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff", b"\0\0\xfe\xff")):
        return decode(data)[0]
    if b"\0" in data[:8192]:
        try:
            return decode(data)[0]  # Recognizable BOM-less UTF-16.
        except (UnicodeError, ParseError):
            pass  # A malformed record can also contain a stray NUL.
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("utf-8-sig", "surrogateescape")
        # Keep legacy Windows exports only in the absence of UTF-8 evidence.
        if data.startswith(codecs.BOM_UTF8) or _UTF8_CHARACTER.search(text):
            return text
        return data.decode("cp1252", "surrogateescape")


def is_json_record(line: str) -> bool:
    from .json_records import invalid_constant

    # json.loads accepts lone surrogates inside strings, including escaped bad bytes.
    if re.search(r"[\udc80-\udcff]", line):
        return False
    try:
        json.loads(line, parse_float=str, parse_int=str, parse_constant=invalid_constant)
    except (ValueError, RecursionError):
        return False
    return True


_LINE = re.compile(r"[^\n\r\v\f\x1c-\x1e\x85\u2028\u2029]+")
_NONSPACE = re.compile(r"\S")


def delimiter(text, default=None):
    try:
        return csv.Sniffer().sniff(text[:8192], delimiters=",;\t|").delimiter
    except csv.Error:
        # Ragged rows can defeat Sniffer. Find the first nonempty line
        # lazily, keeping splitlines() boundaries and any leading empty cells.
        for line in _LINE.finditer(text):
            start, end = line.span()
            if _NONSPACE.search(text, start, end):
                counts = {sep: text.count(sep, start, end) for sep in ",;\t|"}
                best = max(counts, key=counts.get)
                return best if counts[best] else default
        return default
