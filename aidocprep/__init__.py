"""Public Python interface for local document conversion."""

from .converter import (
    Converter,
    ParseError,
    ParserSpec,
    convert,
    create_converter,
    document_html,
    saved_elements,
    write_document,
)
from .parsers.markdown_export import write_markdown
from .chunks import iter_chunks, write_chunks

__version__ = "1.0.2"

__all__ = [
    "Converter",
    "ParseError",
    "ParserSpec",
    "convert",
    "create_converter",
    "document_html",
    "saved_elements",
    "write_document",
    "write_markdown",
    "iter_chunks",
    "write_chunks",
]
