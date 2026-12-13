# Changelog

## v0.1.0 (beta prerelease)

This SDK candidate targets Python 3.14 on Windows and Ubuntu Linux. The wheel and source distribution support standard-library TXT conversion, a `pdf` extra for native PDFs and a `full` extra for the other Python readers.

### Changes

- Added `from aidocprep import create_converter` and packaged the reader modules, Java sources and local setup helpers.
- Improved cropped PDF tables, including scanned tables, and corrected text detection for files starting with `BM`.
- Preserved Word list levels inherited from styles and Excel chart references when cached values are missing.
- Bounded large workspace previews while keeping the complete JSON and HTML downloads available.

### Migration

Existing `from converter import ...` imports, the v1 document schema and HTTP routes continue to work. Install the SDK in a fresh virtual environment. Use a Git checkout for the browser workspace and samples.

Installed SDKs look in `~/.aidocprep/runtime` for local assets. Run `python -m setup_ocr` or `python -m setup_tika` as needed, or set `AIDOCPREP_RUNTIME` to an existing verified runtime directory. A checkout still defaults to its own `.runtime` directory.

### Known limitations

- Scans and older formats may need separately installed tools, language files, models or a JDK and Tika. The archives omit external binaries and models.
- Review warnings and partial results. OCR can misread text, and a chart range alone cannot supply missing numeric values.
- A preview can omit later elements. Use the downloads for the complete conversion. The workspace is intended for one local user.

This candidate is for review. Publication requires successful platform checks, review of each artifact and separate maintainer authorization.
