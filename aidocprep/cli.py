"""Single-file command and shared conversion and publication helpers."""

import argparse
import io
import json
import os
import stat
import sys
import tempfile
from contextlib import contextmanager, redirect_stdout
from pathlib import Path

from . import ParseError, __version__, capabilities, create_converter, saved_elements, write_chunks, write_markdown
from .converter import DELIMITERS, MAX_BYTES, PROFILES, text_encoding
from .parsers.formatting import html_parts
from .parsers.markdown_export import write_markdown_elements
from .tokenizer import _ENCODINGS

SUFFIXES = {"json": ".json", "html": ".html", "md": ".md", "chunks": ".jsonl"}
_CONVERT_EXAMPLE = "aidocprep convert note.txt --format md -o note.md"
_BATCH_EXAMPLE = "aidocprep batch documents -o exports"


def _help(*examples):
    commands = "\n  ".join(examples)
    return {
        "allow_abbrev": False,
        "formatter_class": argparse.RawDescriptionHelpFormatter,
        "epilog": (
            f"Examples\n  {commands}\n\n"
            "Exit codes\n  0 complete, 1 failure, 2 invalid usage, 3 partial recovery.\n"
            "  Diagnostics go to stderr. Batch failure takes precedence over partial recovery."
        ),
    }


def _options(command):
    command.add_argument("--format", choices=SUFFIXES, default="json", help="Output format (default json).")
    command.add_argument("--ocr", choices=("auto", "off"), default="auto", help="OCR policy (default auto).")
    command.add_argument("--profile", choices=PROFILES, default="auto", help="Reader profile (default auto).")
    command.add_argument("--encoding", help="Strict text decoding, for example windows-1252 (default auto).")
    command.add_argument("--delimiter", help="CSV or TSV separator. Use comma, semicolon, tab, pipe or the character.")
    chunks = command.add_argument_group("chunk options for --format chunks")
    chunks.add_argument("--limit", type=int, help="Maximum tokens per chunk (default 512).")
    chunks.add_argument("--overlap", type=int, help="Maximum repeated tokens, less than --limit (default 64).")
    chunks.add_argument("--tokenizer", choices=_ENCODINGS, help="Local vocabulary (default o200k_base).")
    chunks.add_argument("--strategy", choices=("balanced", "paragraph", "sentence"),
                        help="Chunk boundary preference (default balanced).")
    chunks.add_argument("--table-headers", choices=("auto", "first", "none"),
                        help="Repeat inferred headers, the first row or no headers (default auto).")


def _arguments(argv):
    parser = argparse.ArgumentParser(
        prog="aidocprep", description="Convert local documents to JSON, HTML, Markdown or chunks.",
        **_help(_CONVERT_EXAMPLE, _BATCH_EXAMPLE),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="Report offline reader prerequisites as JSON.", allow_abbrev=False)
    convert = commands.add_parser("convert", help="Convert one document.",
                                  **_help("aidocprep convert note.txt", _CONVERT_EXAMPLE))
    convert.add_argument("input", type=Path, metavar="INPUT", help="Path to a local file.")
    convert.add_argument("-o", "--output", default="-", help="New file, or - for stdout (default).")
    _options(convert)
    batch = commands.add_parser("batch", help="Convert a directory tree.",
                                **_help(_BATCH_EXAMPLE, _BATCH_EXAMPLE + " --retry-failed"))
    batch.add_argument("input", type=Path, metavar="INPUT_DIR")
    batch.add_argument("-o", "--output", required=True, metavar="OUTPUT_DIR",
                       help="Separate directory for exports and manifest.json.")
    mode = batch.add_mutually_exclusive_group()
    mode.add_argument("--incremental", action="store_true",
                      help="Cache verified complete exports. Repeat with the same folders to refresh changes.")
    mode.add_argument("--retry-failed", action="store_true",
                       help="Retry only failed and pending files. Completed and partial exports "
                            "are reused even if inputs changed.")
    _options(batch)
    args = parser.parse_args(argv)
    if args.command == "doctor":
        return args
    if args.encoding is not None:
        try:
            args.encoding = text_encoding(args.encoding)
        except ValueError as exc:
            parser.error(str(exc))
    if args.delimiter is not None:
        args.delimiter = DELIMITERS.get(args.delimiter, args.delimiter)
        if args.delimiter not in DELIMITERS.values():
            parser.error("--delimiter requires comma, semicolon, tab or pipe.")
    if args.command == "batch" and args.output == "-":
        parser.error("Batch conversion requires an output directory.")
    if args.format == "chunks":
        args.limit = 512 if args.limit is None else args.limit
        if not 1 <= args.limit <= 1_000_000:
            parser.error("--limit must be between 1 and 1000000.")
        if args.overlap is None:
            args.overlap = 64
            if args.overlap >= args.limit:
                parser.error(f"The default --overlap 64 must be less than --limit {args.limit}. Try --overlap 0.")
        if not 0 <= args.overlap < args.limit:
            parser.error(f"Use --overlap between 0 and {args.limit - 1} for --limit {args.limit}.")
        args.tokenizer = args.tokenizer or "o200k_base"
    elif any(value is not None for value in
             (args.limit, args.overlap, args.tokenizer, args.strategy, args.table_headers)):
        parser.error("--limit, --overlap, --tokenizer, --strategy and --table-headers require --format chunks.")
    args.strategy = args.strategy or "balanced"
    args.table_headers = args.table_headers or "auto"
    return args


def is_link(info):
    """Treat Windows junctions and other reparse points as links, too."""
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _check_name(path):
    if os.name == "nt":
        reserved = os.path.isreserved(path.name) if hasattr(os.path, "isreserved") else (
            path.is_reserved() or ":" in path.name or path.name.endswith((" ", "."))
        )
        if reserved:
            raise OSError(f"Reserved output name {path.name!r}.")


def check_directory(path, *, create=False):
    """Check each ancestor before creating or traversing the next one."""
    path = path.absolute()
    for parent in (*reversed(path.parents), path):
        if parent.name not in ("", ".."):
            _check_name(parent)
        try:
            info = parent.lstat()
        except FileNotFoundError:
            if not create:
                raise
            parent.mkdir()
            info = parent.lstat()
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise OSError(f"Expected a directory without links or reparse points at {parent}.")
    return info


def _publish(staged, destination):
    # Windows rename and POSIX link both atomically refuse an existing name.
    if os.name == "nt":
        os.rename(staged, destination)
    else:
        os.link(staged, destination)


@contextmanager
def new_file(destination, *, update_manifest=None):
    """Commit closed, flushed bytes without replacing even a dangling link."""
    destination = destination.absolute()
    _check_name(destination)
    directory = check_directory(destination.parent)
    if update_manifest is None and os.path.lexists(destination):
        raise FileExistsError(f"Output already exists at {destination}.")
    stream = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".aidocprep-", delete=False)
    staged = Path(stream.name)
    identity = os.fstat(stream.fileno())
    try:
        with stream:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        if (not os.path.samestat(directory, check_directory(destination.parent)) or
                not os.path.samestat(identity, staged.lstat())):
            raise OSError("Output directory or temporary file changed during conversion.")
        if update_manifest is None:
            _publish(staged, destination)
        else:
            update_manifest(staged, destination)
    finally:
        try:
            if os.path.samestat(identity, staged.lstat()):
                staged.unlink()
        except FileNotFoundError:
            pass


def _read(source):
    info = source.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise OSError(f"Expected a regular input file at {source}.")
    if info.st_size > MAX_BYTES:
        raise ParseError("limit", "Choose a file up to 256 MB.")
    with source.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise OSError("Input changed while opening the file.")
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise OSError("Input changed while reading the file.")
        return data


def _render(source, output, args, *, on_source=None):
    reader = create_converter(ocr=args.ocr, preview=False, profile=args.profile,
                              encoding=args.encoding, delimiter=args.delimiter)
    data = _read(source)
    if on_source:
        on_source(data)
    if args.format == "json":
        meta, _ = reader.write_document(source.name, data, output)
        return meta
    with tempfile.TemporaryFile() as document:
        tables = []
        meta, _ = reader.write_document(source.name, data, document, _render_tables=tables)
        del data
        if args.format == "md":
            if tables:
                write_markdown_elements(tables, meta, output)
            else:
                write_markdown(document, meta, output)
        elif args.format == "html":
            elements = tables or saved_elements(document)
            for part in html_parts(meta["source"], elements, meta["status"], meta["warnings"]):
                output.write(part.encode("utf-8", "backslashreplace"))
        else:
            full = dict(meta, elements=list(saved_elements(document)))
            count = write_chunks(full, output, limit=args.limit, overlap=args.overlap, tokenizer=args.tokenizer,
                                 strategy=args.strategy, table_headers=args.table_headers)
            if not count:
                raise ValueError("No text to chunk. Use --format json or --format md to inspect structural elements.")
    return meta


def convert_one(source, destination, args, *, on_ready=None, on_source=None, replace_export=None):
    """Stage even stdout until the complete conversion has succeeded."""
    if destination is not None:
        with new_file(destination, update_manifest=replace_export) as stream, redirect_stdout(sys.stderr):
            meta = _render(source, stream, args, on_source=on_source) if on_source else _render(source, stream, args)
            if on_ready:
                # Let the batch identify and hash the staged bytes before
                # publication. A destination may already have a different owner.
                stream.flush()
                on_ready(meta, stream)
            return meta
    with tempfile.TemporaryFile() as stream:
        with redirect_stdout(sys.stderr):
            meta = _render(source, stream, args)
        stream.seek(0)
        while data := stream.read(64 * 1024):
            if sys.stdout.buffer.write(data) != len(data):
                raise OSError("Incomplete write to stdout.")
        sys.stdout.buffer.flush()
        return meta


def failure(exc):
    return f"{exc.code}: {exc}" if isinstance(exc, ParseError) else str(exc)


def main(argv=None):
    # Windows pipes and files can inherit a legacy code page. Keep embedded
    # callers' replacement streams intact and restore the original on return.
    stream = sys.stderr
    if (os.name == "nt" and stream is sys.__stderr__ and isinstance(stream, io.TextIOWrapper)
            and not stream.isatty() and stream.encoding != "utf-8"):
        encoding, errors = stream.encoding, stream.errors
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        try:
            return _run(argv)
        finally:
            stream.reconfigure(encoding=encoding, errors=errors)
    return _run(argv)


def _run(argv):
    try:
        args = _arguments(argv)
        if args.command == "doctor":
            print(json.dumps(capabilities(), indent=2))
            return 0
        if args.command == "batch":
            from .batch import run_batch
            return run_batch(args)
        destination = None if args.output == "-" else Path(args.output)
        meta = convert_one(args.input, destination, args)
        for warning in meta["warnings"]:
            print(f"{meta['status']}: {warning}", file=sys.stderr)
        return 3 if meta["status"] == "partial" else 0
    except SystemExit as exc:
        return exc.code
    except KeyboardInterrupt:
        print("Conversion interrupted.", file=sys.stderr)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"aidocprep: {failure(exc)}", file=sys.stderr)
    return 1
