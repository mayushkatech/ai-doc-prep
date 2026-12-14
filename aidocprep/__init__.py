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
from .parsers.ocr_fields import OCRField
from ._readers import capabilities
from .chunks import iter_chunks, write_chunks
from .retrieval import CitationResolver, cite_chunk

__version__ = "1.3.0"

__all__ = [
    "Converter",
    "OCRField",
    "capabilities",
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
    "cite_chunk",
    "CitationResolver",
]
