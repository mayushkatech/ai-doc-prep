"""Describe the workspace profile without loading optional readers or exposing host paths."""

import hashlib
import os
import stat
from importlib.util import find_spec
from pathlib import Path
from shutil import which

_BASE = ("TXT", "CSV", "TSV", "JSON", "JSONL")
_LEAN = (*_BASE, "XML", "basic DOCX")
_READERS = (*_BASE, "XML", "DOCX", "XLSX", "PPTX", "PDF", "images with OCR",
            "Markdown", "HTML", "RTF", "OpenDocument", "EPUB", "EML", "ZIP",
            "IPYNB", "Org", "RST", "legacy Office", "MSG", "WordPerfect")


def edition() -> str:
    profile = os.environ.get("AIDOCPREP_EDITION")
    return profile if profile in {"lean", "readers", "readers-heic", "full"} else "python"


def _spec(module):
    try:
        return find_spec(module)
    except (ImportError, OSError, ValueError):
        # An unavailable module, or one loaded without a spec, is not evidence
        # that a reader can be installed or imported in a fresh process.
        return None


def available_formats(profile: str) -> list[str]:
    """Docker builds have fixed inventories. Report a conservative subset on a Python host."""
    if profile == "lean":
        return list(_LEAN)
    if profile == "readers":
        return list(_READERS)
    if profile in {"readers-heic", "full"}:
        return [*_READERS, "HEIC"]

    def installed(*modules: str) -> bool:
        return all(_spec(module) is not None for module in modules)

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


# Match the setup scripts without importing top-level modules from the working
# directory. The Docker reader builds use a reduced JAR and a different pin.
_LANGUAGES = {
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "tam": "4b9ce85987f629dd31eaf87443a1646452a43cdf91fcf05e017382ad595dcb9e",
    "hin": "bd2e65a2184af08a167b0be2439e91fa5edbc4394399ca2f692b843ae26e78d6",
    "ara": "ab9d157d8e38ca00e7e39c7d5363a5239e053f5b0dbdb3167dde9d8124335896",
    "ind": "1f6596041ffb4cd5094e5f98764db43cfde04edb8f02b988f90ebc1353ac73b8",
}
_TIKA = "c59db2203a85f3019f863ae2ece714d786d35f1c2e5852f9f0f7bf8382345857"
_DOCKER_TIKA = "0d93a666faa10df5f594a9838691fe8cb5ba5ccb6f2c8c52dbf73014280fa093"
_RAPID_OCR = {
    "PP-OCRv6_det_small.onnx": "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
    "PP-OCRv6_rec_small.onnx": "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884",
    "ch_ppocr_mobile_v2.0_cls_mobile.onnx": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
}


def _asset(path, digest):
    try:
        if path is None:
            return "missing"
        if not stat.S_ISREG(path.stat().st_mode):
            return "invalid"
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        return "verified" if actual == digest else "invalid"
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "unreadable"


def _runtime_assets(profile):
    try:
        from .parsers import runtime
    except (OSError, RuntimeError, ValueError):
        # The configured runtime or home directory could not be resolved.
        return "unreadable", dict.fromkeys((*_LANGUAGES, "photo_model", "photo_keys"), "unreadable")
    tika = _asset(runtime.JAR, _TIKA if profile == "python" else _DOCKER_TIKA)
    models = {lang: _asset(runtime.DIRECTORY / f"{lang}.traineddata", digest)
              for lang, digest in _LANGUAGES.items()}
    models["photo_model"] = _asset(runtime.PHOTO_MODEL, runtime.PHOTO_SHA)
    models["photo_keys"] = _asset(runtime.PHOTO_KEYS, runtime.PHOTO_KEYS_SHA)
    return tika, models


def _package_dir(name):
    origin = getattr(_spec(name), "origin", None)
    return Path(origin).parent if isinstance(origin, str) else None


def _tools():
    tools = {name: which(name) is not None for name in ("java", "javac", "tesseract", "wpd2text")}
    # pypandoc-binary can supply an executable even when PATH does not.
    override = os.environ.get("PYPANDOC_PANDOC")
    tools["pandoc"] = which(override or "pandoc") is not None
    if not override and not tools["pandoc"] and (package := _package_dir("pypandoc")):
        tools["pandoc"] = which(str(package / "files" / "pandoc")) is not None
    return tools


def capabilities() -> dict:
    """Check local prerequisites without importing readers, running tools or downloading assets.

    Groups describe detected prerequisites. Conversion may still fail. OCR
    checks the pinned models only. System language packs are not enumerated.
    """
    from . import __version__
    from .tokenizer import _ENCODINGS, _cache_path, _setup_hint

    profile = edition()
    tools = _tools()
    tika, models = _runtime_assets(profile)
    rapid = _package_dir("rapidocr")
    for name, digest in _RAPID_OCR.items():
        models[name] = _asset(rapid / "models" / name if rapid else None, digest)

    vocabularies = {}
    for name, (digest, _) in _ENCODINGS.items():
        try:
            vocabularies[name] = _asset(_cache_path(name), digest)
        except RuntimeError:
            vocabularies[name] = "disabled"
        except (OSError, ValueError):
            vocabularies[name] = "unreadable"

    assets = {**models, **vocabularies, "tika": tika}
    ready = {**tools, **{key: status == "verified" for key, status in assets.items()}}
    groups = {}
    full = 'Run python -m pip install "aidocprep[full]".'

    def group(key, modules=(), needs=(), hint=full):
        missing = [module for module in modules if _spec(module) is None]
        missing.extend(name for name in needs if not ready[name])
        if profile != "python" and not key.startswith("chunks"):
            hint = docker_hint(key)
        groups[key] = {"ready": not missing, "missing": missing, "hint": hint if missing else None}

    html = ("bs4", "html5lib")
    group("base")
    group("xml_docx", ("defusedxml",))
    group("xlsx", ("defusedxml", "openpyxl"))
    group("pptx", ("defusedxml", "pptx", "lxml", "PIL"))
    group("native_pdf", ("PIL", "pdfplumber", "pdfminer", "pypdf", "pypdfium2"),
          hint='Run python -m pip install "aidocprep[pdf]" and use --ocr off for native text.')
    group("html", html)
    group("markdown", (*html, "markdown_it"))
    group("rtf", ("striprtf",))
    group("epub_opendocument", (*html, "defusedxml"))
    group("notebook", (*html, "markdown_it", "nbformat", "jsonschema", "defusedxml", "PIL"))
    group("org_rst", (*html, "pypandoc"), ("pandoc",), full + " Check Pandoc or PYPANDOC_PANDOC.")
    group("legacy_office", (*html, "olefile", "xlrd", "openpyxl", "defusedxml"),
          ("java", "javac", "tika"), full + " Install JDK 17+ on PATH and run python -m setup_tika.")
    group("wordperfect_42", needs=("java", "tika", "wpd2text"),
          hint="Install JDK 17+ and libwpd-tools on PATH and run python -m setup_tika.")
    group("ocr", ("PIL", "zxingcpp", "tifffile", "numpy"), ("tesseract", *_LANGUAGES),
          full + " Install Tesseract with English data on PATH and run python -m setup_ocr.")
    group("photo_ocr", ("PIL", "rapidocr", "onnxruntime", "cv2", "numpy", "zxingcpp"),
          ("photo_model", "photo_keys", *_RAPID_OCR), full + " Run python -m setup_ocr.")
    group("heic", ("PIL", "pillow_heif"), hint=full + " For text recognition also check the OCR group.")
    for name, status in vocabularies.items():
        hint = _setup_hint(name)
        if status == "disabled":
            hint = "Set TIKTOKEN_CACHE_DIR to a local directory. " + hint
        if profile != "python":
            hint = "Use the Python SDK on the host. " + hint
        group(f"chunks_{name}", ("tiktoken",), (name,), hint)

    return {"version": __version__, "edition": profile, "formats": available_formats(profile),
            "tools": tools, "ocr_models": models, "tika": tika, "vocabularies": vocabularies,
            "groups": groups}
