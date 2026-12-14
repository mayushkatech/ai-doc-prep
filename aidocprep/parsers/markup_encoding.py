"""Decode markup once, before giving Unicode to the document reader."""
import codecs
import re
from html.parser import HTMLParser

from .common import ParseError, Report, decode, text_encoding

_PREFIX = 8192
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"), (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"),
    (codecs.BOM_UTF8, "utf-8"),
)
_XML_SIGNATURES = tuple(("<?xml".encode(codec), codec) for _, codec in _BOMS if codec != "utf-8")
_XML_ENCODING = re.compile(r"""^<\?xml\s[^?>]*?\sencoding\s*=\s*["']([^"']*)["']""")
_CONTENT_TYPE = re.compile(r"""(?:^|;)\s*charset\s*=\s*["']?([^\s;"']*)""", re.I)


class _Head(HTMLParser):
    """Only actual metadata tags in the document head can select a codec."""

    def __init__(self):
        super().__init__()
        self.labels = []
        self.done = False
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if self.done or (self.ignored and self.ignored[-1] != "template"):
            return
        if tag in {"title", "script", "style", "noscript", "template"}:
            # Templates can contain other templates, including their own metadata.
            self.ignored.append(tag)
        elif self.ignored:
            return
        elif tag == "meta":
            values = dict(attrs)
            self.labels.extend(value or "" for key, value in attrs if key == "charset")
            if (values.get("http-equiv") or "").strip().lower() == "content-type":
                self.labels.extend(_CONTENT_TYPE.findall(values.get("content") or ""))
        elif tag not in {"html", "head", "base", "link"}:
            self.done = True

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
        elif tag == "head":
            self.done = True

    def handle_data(self, data):
        if not self.ignored and data.strip():
            self.done = True


def _declarations(prefix: str, fmt: str):
    if match := _XML_ENCODING.match(prefix):
        yield match[1]
    if fmt == "html" and "<meta" in prefix.lower():
        parser = _Head()
        try:
            parser.feed(prefix)
        except AssertionError:  # Malformed declarations on older Python versions.
            pass
        yield from parser.labels


def _matches(codec: str, actual: str) -> bool:
    return codec == actual or (codec in {"utf-16", "utf-32"} and actual.startswith(codec + "-"))


def xml_signature(data: bytes) -> str | None:
    """An XML declaration can establish byte order without a BOM."""
    return next((codec for prefix, codec in _XML_SIGNATURES if data.startswith(prefix)), None)


def decode_markup(data: bytes, fmt: str, report: Report, *, encoding: str | None = None) -> str:
    """Prefer a known encoding or byte signature. Never guess past a declaration."""
    marker = next((codec for bom, codec in _BOMS if data.startswith(bom)), None)
    if encoding == "utf-8-sig":
        encoding = "utf-8"
    if marker and encoding and not _matches(encoding, marker):
        raise ParseError("damaged", "Selected encoding conflicts with the byte order mark.", fmt)
    selected = marker or encoding or xml_signature(data)
    if selected:
        text = decode(data, encoding=selected)[0]
        prefix = text[:_PREFIX]
    else:
        # HTML and XML declaration syntax is ASCII. Keep byte positions intact
        # even if a multibyte character straddles the end of the probe.
        prefix = data[:_PREFIX].decode("latin-1")

    declared = None
    for label in _declarations(prefix, fmt):
        try:
            if not re.fullmatch(r"[A-Za-z0-9._-]{1,63}", label.strip()):
                raise ValueError
            codec = text_encoding(label.strip()).removesuffix("-sig")
        except ValueError:
            if not selected:
                raise ParseError("unsupported", "Unsupported charset declaration. Re-export as UTF-8.", fmt) from None
            report.skip("Ignored an unsupported charset declaration. Verify the source encoding.")
            continue
        if selected and not _matches(codec, selected):
            report.skip("Ignored a conflicting charset declaration. Verify the source encoding.")
        elif not selected and codec.startswith(("utf-16", "utf-32")):
            raise ParseError("damaged", "Charset declaration conflicts with the markup byte order.", fmt)
        elif not selected and declared and codec != declared:
            raise ParseError("damaged", "Conflicting charset declarations. Verify the source encoding.", fmt)
        declared = codec
    if selected:
        return text
    if fmt == "xml" and not declared and b"\0" not in data[:_PREFIX]:
        # XML defaults to UTF-8. Never silently accept invalid XML as Windows-1252.
        declared = "utf-8"
    return decode(data, encoding=declared, report=report)[0]
