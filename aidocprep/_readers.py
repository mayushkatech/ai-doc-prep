"""Describe the workspace profile without loading optional readers or exposing host paths."""

import os
from importlib.util import find_spec
from shutil import which

_BASE = ("TXT", "CSV", "TSV", "JSON", "JSONL")
_LEAN = (*_BASE, "XML", "basic DOCX")
_READERS = (*_BASE, "XML", "DOCX", "XLSX", "PPTX", "PDF", "images with OCR",
            "Markdown", "HTML", "RTF", "OpenDocument", "EPUB", "EML", "ZIP",
            "IPYNB", "Org", "RST", "legacy Office", "MSG", "WordPerfect")


def edition() -> str:
    profile = os.environ.get("AIDOCPREP_EDITION")
    return profile if profile in {"lean", "readers", "readers-heic", "full"} else "python"


def available_formats(profile: str) -> list[str]:
    """Docker builds have fixed inventories. Report a conservative subset on a Python host."""
    if profile == "lean":
        return list(_LEAN)
    if profile == "readers":
        return list(_READERS)
    if profile in {"readers-heic", "full"}:
        return [*_READERS, "HEIC"]

    def installed(*modules: str) -> bool:
        return all(find_spec(module) is not None for module in modules)

    formats = [*_BASE, "EML", "ZIP"]
    if installed("defusedxml"):
        formats.extend(["XML", "basic DOCX"])
        if installed("openpyxl"):
            formats.append("XLSX")
        if installed("pptx", "lxml"):
            formats.append("PPTX")
    if installed("PIL", "pdfplumber", "pypdf"):
        formats.append("native PDF")
    if installed("PIL", "zxingcpp", "tifffile") and which("tesseract"):
        formats.append("images with OCR")
        if installed("pillow_heif"):
            formats.append("HEIC")
    if installed("bs4", "html5lib"):
        formats.append("HTML")
        if installed("markdown_it"):
            formats.append("Markdown")
    if installed("striprtf"):
        formats.append("RTF")
    return formats


def docker_hint(fmt: str | None) -> str | None:
    profile = edition()
    if profile == "python":
        return None
    if fmt == "heic" and profile in {"lean", "readers"}:
        return ("Missing dependency for HEIC (pillow-heif). Convert to PNG or JPEG and use "
                "the local readers build, or opt in to the separate local HEIC build.")
    if profile == "lean":
        return ("Missing dependency in lightweight Docker. Build the additional readers on the host "
                "from the project folder with docker buildx bake -f container/readers.json.")
    return "Missing dependency in this Docker image. Check the local build instructions in container/README.md."
