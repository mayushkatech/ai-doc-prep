"""Shared location for locally installed OCR models and the Tika JAR."""

import os
from pathlib import Path


def runtime_directory() -> Path:
    """Read AIDOCPREP_RUNTIME before falling back to the checkout or user home."""
    if override := os.environ.get("AIDOCPREP_RUNTIME"):
        return Path(override).expanduser().resolve()
    root = Path(__file__).resolve().parent.parent
    if (root / "pyproject.toml").is_file() and (root / "app.py").is_file():
        return root / ".runtime"
    return Path.home() / ".aidocprep" / "runtime"
