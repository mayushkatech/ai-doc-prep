"""Shared location for locally installed OCR models and the Tika JAR."""

import hashlib
import os
from pathlib import Path


def runtime_directory() -> Path:
    """Read AIDOCPREP_RUNTIME before falling back to the checkout or user home."""
    if override := os.environ.get("AIDOCPREP_RUNTIME"):
        return Path(override).expanduser().resolve()
    root = Path(__file__).resolve().parents[2]
    if (root / "pyproject.toml").is_file() and (root / "app.py").is_file():
        return root / ".runtime"
    return Path.home() / ".aidocprep" / "runtime"


JAR_NAME = "tika-app-3.4.0.jar"
JAR = runtime_directory() / JAR_NAME
DIRECTORY = JAR.parent / "tessdata"
PHOTO_MODEL = DIRECTORY.parent / "photo-ocr" / "en_PP-OCRv5_rec_mobile.onnx"
PHOTO_KEYS = PHOTO_MODEL.with_suffix(".txt")
PHOTO_SHA = "b5f833dfc5d0eb71da397b4efa06ebeee9b431b690a47d6af40d77d8eabc557f"
PHOTO_KEYS_SHA = "e025a66d31f327ba0c232e03f407ae8d105e1e709e7ccb3f408aa778c24e70d6"


def verified(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest
