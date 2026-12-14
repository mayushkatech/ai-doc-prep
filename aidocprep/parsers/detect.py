import io
import json
import re
from itertools import islice, pairwise

from .common import ParseError, archive, decode, delimiter, extension, is_json_record, json_lines_text
from .markup_encoding import xml_signature

ALIASES = {"jpg": "jpeg", "tif": "tiff", "htm": "html", "xhtml": "html",
           "markdown": "md", "text": "txt", "log": "txt", "docm": "docx",
           "xlsm": "xlsx", "pptm": "pptx", "dotx": "docx", "xltx": "xlsx",
           "potx": "pptx", "ppsx": "pptx", "mht": "eml", "mhtml": "eml",
           "ndjson": "jsonl", "psv": "csv",
           "wpd": "application/vnd.wordperfect", "wp": "application/vnd.wordperfect"}

SIGNATURES = [(b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"),
              (b"GIF87a", "gif"), (b"GIF89a", "gif"),
              (b"II*\0", "tiff"), (b"MM\0*", "tiff"),
              (b"II+\0\x08\0\0\0", "tiff"), (b"MM\0+\0\x08\0\0", "tiff")]

LARGE_FORMAT_MESSAGE = "Inputs above 20 MB must be standalone PDF, XLSX or raster image files."


def _has_mail_headers(sample: bytes, hint: str) -> bool:
    # The email reader needs ASCII field names in the original bytes. Decoding
    # first could route UTF-16 notes to a reader that cannot see their headers.
    headers = sample.replace(b"\r\n", b"\n").replace(b"\r", b"\n").partition(b"\n\n")[0]
    fields = re.findall(rb"^(From|To|Subject|Date|MIME-Version|Content-Type|Message-ID):",
                        headers, re.MULTILINE | re.IGNORECASE)
    if hint == "eml":
        return bool(fields)
    # Ordinary notes also have From and Subject headings. Require a contiguous
    # header block with an address or a message-specific field before inferring mail.
    names = {field.lower() for field in fields}
    if len(names) < 2:
        return False
    if headers.startswith(b"From "):  # Unix envelope line, e.g. git format-patch
        headers = headers.partition(b"\n")[2]
    headers = re.sub(rb"\n[ \t]+", b" ", headers)
    if not all(re.match(rb"[!-9;-~]+:", line) for line in headers.splitlines()):
        return False
    return bool(names & {b"message-id", b"mime-version", b"content-type"} or
                re.search(rb"^(?:from|to|cc):.*\S@\S", headers, re.MULTILINE | re.IGNORECASE))


def _has_pipe_table(sample: str) -> bool:
    if "|" not in sample:
        return False
    for header, separator in pairwise(sample.splitlines()):
        if "|" not in header or "|" not in separator:
            continue
        if header.startswith(("    ", "\t")) or separator.startswith(("    ", "\t")):
            continue
        if re.match(r"-[ \t]", separator.lstrip()):  # Markdown list marker
            continue
        alignment = separator.strip().removeprefix("|").removesuffix("|").split("|")
        if not all(re.fullmatch(r":?-+:?", cell.strip()) for cell in alignment):
            continue
        # Escaped pipes belong to the header cell, not the column count.
        title = header.strip().replace(r"\|", " ").removeprefix("|").removesuffix("|")
        if title.strip() and title.count("|") + 1 == len(alignment):
            return True
    return False


def _decode_text(data: bytes, hint: str, encoding=None) -> str | None:
    # A legacy text export can have a producer-specific suffix. Honor its
    # explicit codec during detection too, after checking binary signatures.
    if encoding and hint not in {"xml", "eml", "ipynb", "rtf", "org", "rst"}:
        if _wordperfect_42(data):
            return None
        return decode(data, encoding=encoding, allow_vertical_tab=hint in {"csv", "tsv"})[0]
    try:
        return decode(data, encoding=xml_signature(data), allow_vertical_tab=hint in {"csv", "tsv"})[0]
    except (UnicodeError, ParseError) as exc:
        # A declared multibyte charset can include bytes undefined in CP1252.
        # Inspect the ASCII envelope only. The reader validates every byte.
        if isinstance(exc, UnicodeError):
            probe = data[:8192].lstrip()
            if (probe.startswith(b"<") and not re.search(rb"[\x00-\x08\x0b\x0e-\x1f]", probe)
                    and (probe.startswith(b"<?xml") or b"<meta" in probe.lower())):
                return probe.decode("latin-1")
        # An undefined legacy byte or control character in one record need not
        # turn the rest of a JSON Lines stream into an unknown binary document.
        if hint == "jsonl" or data[:8192].removeprefix(b"\xef\xbb\xbf").lstrip().startswith((b"{", b"[")):
            try:
                text = json_lines_text(data)
            except UnicodeError:
                return None
            if (hint == "jsonl" and _has_record(text)) or _starts_json_lines(text):
                return text
        # An explicit text marker rules out a binary-format fallback.
        if isinstance(exc, ParseError) and exc.code == "damaged":
            if hint in {"txt", "csv", "tsv", "json", "jsonl", "md", "html", "xml"}:
                exc.fmt = hint
            raise
        return None


def _has_record(text):
    return any(is_json_record(m[0]) for m in re.finditer(r"[^\r\n]+", text) if m[0].strip())


def _starts_json_lines(text):
    lines = (m[0].strip() for m in re.finditer(r"[^\r\n]+", text) if m[0].strip())
    first = list(islice(lines, 2))
    return len(first) == 2 and all(s.startswith(("{", "[")) and is_json_record(s) for s in first)


def _wrapped_markup(text):
    """Check for one enclosing tag without constructing a tree or resolving entities."""
    if "</" not in text:
        return False
    if "<_" in text:
        # HTMLParser treats XML names starting with an underscore as text.
        # The base CSV/JSONL install has no XML extra. Check the envelope
        # with the standard library, without building a tree or reading a DTD.
        from xml.parsers import expat

        def reject_doctype(*args):
            raise ValueError("Document type declarations are outside this probe.")

        try:
            probe = expat.ParserCreate()
            probe.StartDoctypeDeclHandler = reject_doctype
            probe.Parse(text, True)
            return True
        except (expat.ExpatError, ValueError):
            pass
    from html.parser import HTMLParser

    class Wrapper(HTMLParser):
        # Track only the outer tag. HTML can contain unclosed void elements.
        root = None
        depth = 0
        outside = False

        def handle_starttag(self, tag, attrs):
            if self.root is None:
                self.root = tag
            elif self.depth == 0:
                self.outside = True
            if tag == self.root:
                self.depth += 1

        def handle_endtag(self, tag):
            if self.depth == 0:
                self.outside = True
            elif tag == self.root:
                self.depth -= 1

        def handle_data(self, data):
            if not self.depth and data.strip():
                self.outside = True

    parser = Wrapper(convert_charrefs=False)
    try:
        parser.feed(text)
        parser.close()
    except AssertionError:  # Malformed declarations on older Python versions.
        return False
    return parser.root is not None and parser.depth == 0 and not parser.outside


def _angle_bracket_records(hint, sample, text, selected_delimiter):
    """A tag-shaped first field or an error page can precede actual records."""
    if hint not in {"csv", "tsv", "jsonl"} or not sample.startswith("<"):
        return False
    if hint == "jsonl":
        return _has_record(text) and not _wrapped_markup(text)
    # Require a delimiter after the first field, outside the apparent tag.
    separators = selected_delimiter or ("\t" if hint == "tsv" else ",;\t|")
    field = re.match(r"<[^>\r\n]+> *([,;\t|])", sample)
    return bool(field and field[1] in separators and not _wrapped_markup(text))


def _wordperfect_42(data: bytes) -> bool:
    # Headerless DOS files can be identified as text/plain by the generic
    # detector. Require a complete leading settings record (same code at both
    # ends) and paired bold controls around actual text, never a suffix alone.
    settings = re.match(rb"(?s)(?:([\xc0\xcb]).{4}\1|([\xc2\xca]).\2|\xce..\xce)", data)
    if not settings:
        return False
    body = data[settings.end():8192]
    spans = re.finditer(rb"\x9d([^\x9c\x9d]+)\x9c", body)
    return any(re.search(rb"[!-~]", span[1]) for span in spans)


def detect(name, data, *, large_workbook=False, large_input=False, registry=None,
           encoding=None, selected_delimiter=None):
    ext = extension(name)
    hint = ALIASES.get(ext, ext)
    if re.match(rb"[\x00\t\r\n ]{0,64}%PDF-", data[:80]):
        return "pdf"
    zip_package = data.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"))
    for magic, fmt in SIGNATURES:
        if data.startswith(magic):
            return fmt
    if data.startswith(b"BM"):
        # The BM prefix also occurs in ordinary text. Check the reserved words,
        # or the DIB and pixel offset for producers that use the reserved fields.
        if data[6:10] == b"\0" * 4:
            return "bmp"
        pixel_offset = int.from_bytes(data[10:14], "little")
        dib_size = int.from_bytes(data[14:18], "little")
        # A truncated bitmap may still declare a valid offset and DIB header.
        size = len(data)
        if size >= 18 and dib_size in {12, 40, 52, 56, 64, 108, 124}:
            size = max(size, int.from_bytes(data[2:6], "little"))
        if dib_size >= 12 and 14 + dib_size <= pixel_offset <= size:
            return "bmp"
    if data[:80].removeprefix(b"\xef\xbb\xbf").lstrip(b" \t\r\n").startswith(b"{\\rtf"):
        return "rtf"
    if data.startswith(b"\xffWPC") and data[8:11] == b"\x01\x0a\x02":
        return "application/vnd.wordperfect; version=6.x"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp":
        box_size = int.from_bytes(data[:4], "big")
        if 16 <= box_size <= len(data) and box_size % 4 == 0:
            brands = {data[8:12], *(data[i:i+4] for i in range(16, min(box_size, 4096), 4))}
            if not brands.intersection({b"avif", b"avis"}) and brands.intersection(
                {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"hevm", b"hevs"}
            ):
                return "heic"
    if large_input and not zip_package:
        raise ParseError("limit", LARGE_FORMAT_MESSAGE)
    if zip_package:
        with archive(data, large_workbook=large_workbook) as z:
            names = set(z.namelist())
            if large_input and "xl/workbook.xml" not in names:
                raise ParseError("limit", LARGE_FORMAT_MESSAGE)
            for part, fmt in [("word/document.xml", "docx"), ("xl/workbook.xml", "xlsx"),
                              ("ppt/presentation.xml", "pptx"), ("xl/workbook.bin", "xlsb")]:
                if part in names:
                    return fmt
            if "[Content_Types].xml" in names and "_rels/.rels" in names:
                if registry is not None and not ({"zip", "docx", "xlsx", "pptx", "xlsb"} & registry.entries.keys()):
                    raise ParseError("unsupported", "No package reader is enabled.")
                from .opc import main_part
                main = main_part(z, "")
                if main in names and main.endswith(".xml"):
                    from defusedxml import ElementTree as ET
                    with z.open(main) as stream:
                        root = next(ET.iterparse(stream, events=("start",)))[1]
                    if root.tag.endswith("}document") and "wordprocessingml" in root.tag:
                        return "docx"
            if "mimetype" in names and z.getinfo("mimetype").file_size < 200:
                mime = z.read("mimetype").decode("ascii", "replace").strip()
                types = {"application/epub+zip": "epub"}
                for kind, fmt in [("text", "odt"), ("spreadsheet", "ods"), ("presentation", "odp")]:
                    types["application/vnd.oasis.opendocument." + kind] = fmt
                if mime in types:
                    if registry is not None:
                        registry.resolve(types[mime])
                    if "META-INF/manifest.xml" in names and b"encryption-data" in z.read("META-INF/manifest.xml"):
                        raise ParseError("encrypted", "The OpenDocument package is encrypted.", types[mime])
                    return types[mime]
            if "[Content_Types].xml" in names and hint in {"docx", "xlsx", "xlsb", "pptx"}:
                raise ParseError("damaged", "Office package is missing its main document part.", hint)
            return "zip"
    if data.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
        if registry is not None and not registry.ole_enabled:
            raise ParseError("unsupported", "No OLE reader is enabled.")
        import olefile
        with olefile.OleFileIO(io.BytesIO(data)) as document:
            streams = {p[0].lower() for p in document.listdir()}
            if "encryptedpackage" in streams or "encryptioninfo" in streams:
                raise ParseError("encrypted", "This Office file requires a password.")
            for stream, fmt in [("worddocument", "doc"), ("workbook", "xls"), ("book", "xls"),
                                ("powerpoint document", "ppt"), ("__properties_version1.0", "msg")]:
                if stream in streams:
                    return fmt
        return detect_binary(data, registry)
    # MZ initials can begin a note. Reject bare and binary signatures before
    # custom detectors or the legacy binary fallback can claim an executable.
    text = None
    unsupported = data.startswith((b"\x7fELF", b"\x1f\x8b", b"Rar!", b"7z\xbc\xaf"))
    if data.startswith(b"MZ"):
        text = _decode_text(data, hint, encoding)
        unsupported = text is None or len(text.rstrip()) <= 2
    if unsupported:
        raise ParseError("unsupported", "No document reader is registered for this binary format.")
    if registry is not None:
        for fmt, matches in registry.detectors:
            if matches(name, data):
                return fmt
    if text is None:
        text = _decode_text(data, hint, encoding)
    if text is None:
        if _wordperfect_42(data):
            return "application/vnd.wordperfect; version=4.2"
        return detect_binary(data, registry)
    # Slice just the probe even when whitespace precedes a very large export.
    first = re.search(r"\S", text)
    sample = text[first.start():first.start() + 8192] if first else ""
    if hint in {"org", "rst"} or _angle_bracket_records(hint, sample, text, selected_delimiter):
        return hint
    # README files often start with an HTML badge before their first heading.
    markup = re.sub(r"\A(?:(?:<!--.*?-->|<\?(?!xml\b).*?\?>)\s*)+", "", sample, flags=re.IGNORECASE | re.DOTALL)
    document_root = re.match(r"(?:<\?xml[^>]*>\s*)?(?:<!doctype\b|<html\b|<\?xml\b)", markup, re.IGNORECASE)
    html_root = re.match(r"(?:<!doctype\s+html\b|<html\b)", markup, re.IGNORECASE)
    if hint == "xml" and sample.startswith("<") and not html_root:
        return "xml"
    if hint != "txt" and not document_root and sample.startswith("<") and (
            hint == "md" or re.search(r"(?m)^#{1,6}\s+\S", sample)):
        return "md"
    if re.match(r"<meta\s+[^>]*(?:charset|http-equiv)\s*=", markup, re.IGNORECASE):
        return "html"
    if re.match(r"(?:<\?xml[^>]*>\s*)?(?:<!doctype\s+html|<(?:html|body|head|article|div|p|pre|h[1-6]|table)\b)", markup, re.IGNORECASE):
        return "html"
    if re.match(r"<(?:\?xml\b|[A-Za-z_:][\w.:-]*[\s/>])", markup):
        return "xml" if hint != "html" else "html"
    if sample.startswith("{") and '"nbformat"' in text and ('"cells"' in text or '"worksheets"' in text):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and type(obj.get("nbformat")) is int and any(
                    isinstance(obj.get(key), list) for key in ("cells", "worksheets")):
                return "ipynb"
        except (ValueError, RecursionError):
            pass
    if hint == "jsonl":
        return "jsonl"
    if sample.startswith(("{", "[")):
        from .json_records import invalid_constant

        if _starts_json_lines(text):
            return "jsonl"
        if hint == "json" or re.match(r'[\[{]\s*(?:["{\[\d}\]\-]|true|false|null)', sample):
            if hint in {"txt", "csv", "tsv", "md"}:
                # Log timestamps, table IDs and Markdown links can start like arrays.
                # Only override these suffixes for a whole JSON value.
                try:
                    json.loads(text, parse_int=str, parse_float=str, parse_constant=invalid_constant)
                except (ValueError, RecursionError):
                    return hint
            return "json"
    if _has_mail_headers(data[:8192], hint):
        return "eml"
    if hint in {"csv", "tsv"}:
        return hint
    if hint == "md":
        # Markdown pipe tables can satisfy delimiter inference on every line.
        return "md"
    if sample.startswith("#!") or hint in {"sh", "ps1", "py", "bash"}:
        return "txt"
    if _has_pipe_table(text[:8192]):
        return "md"
    paragraphs = text[:8192].splitlines()
    lines = [line for line in sample.splitlines() if line.strip()]
    # A producer-specific export may have only one record or omit trailing
    # fields. Respect its selected separator if the first record contains it.
    if (selected_delimiter and lines and selected_delimiter in lines[0]
            and hint not in {"txt", "eml", "json", "xml", "html", "ipynb"}):
        return "tsv" if selected_delimiter == "\t" else "csv"
    notes = hint == "txt" and any(not line.strip() for line in paragraphs[1:-1])
    if notes and ("\t\t" in sample or all(line.startswith("  ") and "\t" in line
                                         for line in paragraphs if line.strip())):
        # Indented plain-text paragraphs can contain aligned tab stops.
        return "txt"
    sep = delimiter(sample)
    if sep and len(lines) >= 2 and lines[0].count(sep) and all(
            line.count(sep) == lines[0].count(sep) for line in lines[1:6]):
        if notes and sep in ",;":
            # Spaced punctuation in notes can look like a delimiter even with
            # quoted speech or amounts such as 5,500 on another line.
            compact = re.compile(rf"{sep}\S")
            quoted = re.compile(rf'^"[^"]*"{sep}|{sep}"')
            if not any(quoted.search(line) for line in lines[:6]) and not all(
                    compact.search(line) for line in lines[:6]):
                return "txt"
        return "tsv" if sep == "\t" else "csv"
    if hint != "txt" and re.search(r"(?m)^#{1,6}\s+\S", sample):
        return "md"
    if hint in {"eml", "json", "xml", "html"}:
        return hint
    return "txt"


def detect_binary(data, registry):
    if registry is not None and not registry.allow_tika_detection:
        raise ParseError("unsupported", "No enabled detector recognizes this binary format.")
    from .legacy import identify_binary
    return identify_binary(data)
