"""Parser descriptors and lazy dispatch for one converter configuration."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from importlib import import_module
from types import MappingProxyType

from .common import ParseError, Report
from .detect import ALIASES


@dataclass(frozen=True)
class ParseContext:
    name: str
    format: str
    report: Report
    child: Callable[[str, bytes], Iterable[dict]]
    top_level: bool


Parser = Callable[[bytes, ParseContext], Iterable[dict]]
Detector = tuple[str, Callable[[str, bytes], bool]]


@dataclass(frozen=True)
class ParserSpec:
    """Name written to document metadata and a zero-argument parser loader."""

    name: str
    load: Callable[[], Parser]

    def __post_init__(self):
        if (
            not isinstance(self.name, str)
            or not self.name.strip()
            or not callable(self.load)
        ):
            raise ValueError("A parser needs a nonempty name and a callable loader.")


def _simple(fn, data, ctx):
    return fn(data, ctx.report)


def _typed(fn, data, ctx):
    return fn(ctx.format, data, ctx.report)


def _text(fn, data, ctx):
    return fn(ctx.format, data, ctx.report, name=ctx.name)


def _children(fn, data, ctx):
    return fn(data, ctx.report, ctx.child)


def _legacy(fn, data, ctx):
    return fn(ctx.format, data, ctx.report, ctx.child)


def _workbook(fn, data, ctx):
    return fn(data, ctx.report, large_workbook=ctx.top_level)


def _builtin(label, module, symbol, adapt=_simple):
    def load():
        fn = getattr(import_module("." + module, __package__), symbol)
        return lambda data, ctx: adapt(fn, data, ctx)

    return ParserSpec(label, load)


IMAGES = frozenset({"jpeg", "png", "webp", "gif", "bmp", "tiff", "heic"})
LEGACY = frozenset({"doc", "xls", "ppt", "msg", "xlsb"})
WORDPERFECT = "application/vnd.wordperfect"
TIKA = _builtin("apache-tika", "legacy", "tika", _legacy)
BUILTINS = MappingProxyType(
    {
        "txt": _builtin("aidocprep-text", "plain_text", "parse_plain"),
        **dict.fromkeys(
            ("md", "csv", "tsv", "json", "jsonl", "xml", "html", "rtf"),
            _builtin("aidocprep-text", "textual", "parse_text", _text),
        ),
        **dict.fromkeys(
            ("org", "rst"), _builtin("pandoc", "org_rst", "outline_document", _typed)
        ),
        **dict.fromkeys(IMAGES, _builtin("tesseract", "visual", "image_elements")),
        "pdf": _builtin("pdfplumber", "visual", "pdf"),
        "zip": _builtin("aidocprep-container", "containers", "zip_members", _children),
        "eml": _builtin(
            "aidocprep-container", "containers", "email_elements", _children
        ),
        "ipynb": _builtin("aidocprep-container", "notebook", "notebook", _children),
        "docx": _builtin("wordprocessingml", "office", "word", _children),
        "pptx": _builtin("python-pptx", "office", "presentation", _children),
        "xlsx": _builtin("spreadsheetml", "office", "workbook", _workbook),
        "epub": _builtin("epub-spine", "publications", "epub"),
        **dict.fromkeys(
            ("odt", "ods", "odp"),
            _builtin("opendocument", "publications", "opendocument", _typed),
        ),
        **dict.fromkeys(LEGACY | {WORDPERFECT}, TIKA),
    }
)
LIBWPD = _builtin("libwpd", "legacy", "tika", _legacy)


def canonical(key: str) -> str:
    if not isinstance(key, str) or not key.strip():
        raise ValueError("A format ID must be a nonempty string.")
    key = key.strip().lower()
    return ALIASES.get(key, key)


class Registry:
    def __init__(
        self,
        formats: str | Iterable[str] | None,
        parsers: Mapping[str, ParserSpec] | None,
        detectors: Iterable[Detector],
    ) -> None:
        entries = dict(BUILTINS)
        overrides = set()
        for key, spec in (parsers or {}).items():
            fmt = canonical(key)
            if fmt in overrides or not isinstance(spec, ParserSpec):
                raise ValueError(f"Invalid or duplicate parser registration for {key}.")
            overrides.add(fmt)
            entries[fmt] = spec
        self.restricted = formats is not None
        if isinstance(formats, str):
            formats = (formats,)
        selected = (
            set(entries) if formats is None else {canonical(fmt) for fmt in formats}
        )
        unknown = selected.difference(entries)
        if unknown:
            raise ValueError("Unknown formats: " + ", ".join(sorted(unknown)))
        self.entries = MappingProxyType({fmt: entries[fmt] for fmt in selected})
        active = []
        for key, detect in detectors:
            fmt = canonical(key)
            if fmt not in entries or not callable(detect):
                raise ValueError(f"Invalid detector registration for {key}.")
            if fmt in selected:
                active.append((fmt, detect))
        self.detectors = tuple(active)
        self.allow_tika_detection = not self.restricted or WORDPERFECT in selected
        self.ole_enabled = not self.restricted or bool(LEGACY & selected)
        self.custom_dispatch = bool(overrides or active)

    def resolve(self, fmt: str) -> ParserSpec:
        family = fmt.split(";", 1)[0]
        spec = self.entries.get(fmt) or self.entries.get(family)
        if spec is TIKA and fmt == WORDPERFECT + "; version=4.2":
            return LIBWPD
        if spec is None and "/" in fmt and not self.restricted:
            return TIKA
        if spec is None:
            raise ParseError("unsupported", f"No enabled parser for {fmt}.", fmt)
        return spec
