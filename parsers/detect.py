import io
import json
import re
from itertools import islice

from .common import ParseError, archive, decode, delimiter, extension

ALIASES = {"jpg": "jpeg", "tif": "tiff", "htm": "html", "xhtml": "html",
           "markdown": "md", "text": "txt", "log": "txt", "docm": "docx",
           "xlsm": "xlsx", "pptm": "pptx", "dotx": "docx", "xltx": "xlsx",
           "potx": "pptx", "ppsx": "pptx", "mht": "eml", "mhtml": "eml",
           "ndjson": "jsonl", "wpd": "application/vnd.wordperfect", "wp": "application/vnd.wordperfect"}

SIGNATURES = [(b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"),
              (b"GIF87a", "gif"), (b"GIF89a", "gif"),
              (b"II*\0", "tiff"), (b"MM\0*", "tiff"),
              (b"II+\0\x08\0\0\0", "tiff"), (b"MM\0+\0\x08\0\0", "tiff")]

LARGE_FORMAT_MESSAGE = "Inputs above 20 MB must be standalone PDF, XLSX or raster image files."


def detect(name, data, *, large_workbook=False, large_input=False, registry=None):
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
        if dib_size >= 12 and 14 + dib_size <= pixel_offset <= len(data):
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
    if data.startswith((b"MZ", b"\x7fELF", b"\x1f\x8b", b"Rar!", b"7z\xbc\xaf")):
        raise ParseError("unsupported", "No document reader is registered for this binary format.")
    if registry is not None:
        for fmt, matches in registry.detectors:
            if matches(name, data):
                return fmt
    try:
        text, _ = decode(data, allow_vertical_tab=hint in {"csv", "tsv"})
    except (UnicodeError, ParseError):
        return detect_binary(data, registry)
    sample = text.lstrip()[:8192]
    if hint in {"org", "rst"}:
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
        lines = list(islice((s.strip() for s in io.StringIO(text) if s.strip()), 2))
        if len(lines) == 2 and all(s.startswith(("{", "[")) for s in lines):
            try:
                for line in lines:
                    json.loads(line, parse_int=str, parse_float=str)
                return "jsonl"
            except (ValueError, RecursionError):
                pass
        if hint == "txt":
            source = text.lstrip()
            try:
                _, end = json.JSONDecoder(parse_int=str, parse_float=str).raw_decode(source)
            except (ValueError, RecursionError):
                pass
            else:
                if source[end:].strip():
                    return "txt"
    if sample.startswith(("{", "[")) and (hint == "json" or re.match(r'[\[{]\s*(?:["{\[\d}\]\-]|true|false|null)', sample)):
        return "json"
    headers = re.split(r"\r?\n\r?\n", sample, maxsplit=1)[0]
    mail = re.findall(r"^(From|To|Subject|Date|MIME-Version|Content-Type|Message-ID):", headers, re.MULTILINE | re.IGNORECASE)
    if len({k.lower() for k in mail}) >= 2 or (hint == "eml" and mail):
        return "eml"
    if hint in {"csv", "tsv"}:
        return hint
    if hint == "md":
        # Markdown pipe tables can satisfy delimiter inference on every line.
        return "md"
    if sample.startswith("#!") or hint in {"sh", "ps1", "py", "bash"}:
        return "txt"
    if hint == "txt":
        paragraphs = text[:8192].splitlines()
        if any(not line.strip() for line in paragraphs[1:-1]) and (
                "\t\t" in sample or all(line.startswith("  ") and "\t" in line
                                       for line in paragraphs if line.strip())):
            # Indented plain-text paragraphs can contain aligned tab stops.
            return "txt"
    lines = [line for line in sample.splitlines() if line.strip()]
    sep = delimiter(sample)
    if sep and len(lines) >= 2 and lines[0].count(sep) and all(
            line.count(sep) == lines[0].count(sep) for line in lines[1:6]):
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
