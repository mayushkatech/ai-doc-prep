# Changelog

## v1.3.0

### Changes

- Choose balanced, paragraph or sentence packing and control repeated table headers. Use `cite_chunk` to validate source spans and recover exact quotations.
- Measure citation retrieval with an offline BM25 benchmark on labelled synthetic questions.
- Keep keyboard focus on newly displayed elements when paging or expanding a preview. Preserve open details and focus if the user moves while content loads.
- Honor selected CSV and TSV delimiters after a tag-shaped first field. Include uppercase extensions in lightweight image comparisons.
- Verify a sealed set before conversion with `tests/quality/preflight.py`. Generate a separate practice folder and worksheet for screen-reader testing.

### Migration

Existing v1 documents, chunks and default packing remain supported. Rebuild an index when changing chunk settings. Keep the full source JSON with your index for citation verification.

### Known limitations

Sentence boundaries are heuristic. Source consistency checks require a trusted document. Synthetic results do not establish performance on unseen real-world documents. The full Docker image remains private pending legal clearance.

## v1.2.0

### Changes

- Improve reading order on multi-column PDFs and recognition of centered table headings. Preserve geometry for scanned table rows, columns and reviewed words.
- Preserve punctuation in amounts and percentages. Evaluate low-confidence readings before rounding and leave unmeasured revised cell scores unset. Add a synthetic OCR confidence diagnostic.

### Migration

Review refreshed exports for changes to ordering, tables and OCR flags. Readers can use the optional geometry metadata. Existing document schema v1 remains supported.

### Known limitations

Column and table recognition use layout heuristics. High-confidence OCR mistakes and missed text still need source review.

## v1.1.0

### Changes

- Choose a text, table or lightweight reader profile. Set an encoding and delimiter for top-level inputs in the SDK, CLI and batch commands.
- Check installed reader prerequisites, model checksums and tokenizer data with `aidocprep doctor` or `capabilities()`.

### Migration

All new settings are optional. Choose a named profile or an explicit format list. Omit the encoding for automatic detection and record-level recovery.

### Known limitations

Diagnostics do not execute readers. Validate optional tools with representative inputs. Text overrides apply only to the outer file.

## v1.0.3

### Changes

- Refresh changing input folders with `batch --incremental`. Complete exports are reused after checking both source and output digests. Edited exports are protected.

### Migration

Start incremental conversion in a new output directory. Existing retry manifests keep their original behavior.

### Known limitations

Removed inputs and unsuccessful refreshes can leave stale exports. Check the manifest before consuming files. Use a fresh directory after replacing external models or tools.

## v1.0.2

### Changes

- Invalid JSON Lines records no longer change surrounding UTF-8 text. Named tabular files with tag-like fields and JSON Lines with an initial markup error can recover their data.
- XLSX reader handles escaped spreadsheet text. Email text attachments respect MIME character sets. Markdown includes warnings on completed conversions. Numeric transaction rows no longer repeat as inferred chunk headers.
- Qualification checks bind each OCR review mark to its source and compare expected error formats. CI compares SDK and lightweight Docker exports offline and preserves empty Git settings in Windows archive tests.
- CSV warns about competing delimiters and preserves decimal-comma amounts when a consistent alternative fits. Bracketed log lines and table identifiers no longer require valid JSON.
- The SDK validates filename and payload types before writing output. JSON syntax errors include line and column when available. Large table exports encode rows in batches.
- Paragraphs with spaced commas in TXT notes keep their punctuation. Converting large CSV and TSV fields preserves the host application's CSV field limit.
- Document replay checks element IDs, required fields and metadata. Markdown export rejects metadata that disagrees with the saved document.
- Uploads without a byte count return HTTP 411. An explicitly empty file still returns HTTP 422.
- Keyboard users land on the conversion result. The JSON preview stops at a complete UTF-8 character and displays its size warning above the preview.
- Run `aidocprep --version` to identify the installed SDK. Command help covers defaults, examples and exit codes. Errors explain how to set up OCR and tokenization. Redirected Windows diagnostics use UTF-8.
- The lightweight image links to the matching source revision for additional readers. CI checks Chrome and clean SDK installations on Python 3.12 and 3.13. Rate-limited Office builds can retrieve Maven components from a mirror with the original checksum pins.
- JSON streaming raises `OSError` on incomplete writes. Reading a truncated stream to the end now raises `ValueError` in both `saved_elements` and Markdown export.
- Batch summaries distinguish attempted files, new writes and reused exports. A retry explains how to refresh edited documents.
- The workspace rejects multiple files together, clears old exports and reports how many files were dropped.
- The SDK resolves readers and conversion code inside `aidocprep`. An application can now use its own `converter.py` or `parsers` package.
- The workspace shows the active edition, version and readers. Lightweight Docker users get local build instructions when a document or attachment needs extra readers.
- The PyPI quick start works with a text file created in an empty directory. Both Python distributions include the v1 document and chunk schemas for offline validation.

### Migration

Public imports from `aidocprep` and the original `converter` module still work. Applications using the private `parsers` package should switch to the public SDK. Existing documents, chunks and batch manifests need no changes. Use a new output directory to regenerate previously complete or partial documents. Update the workspace server and web files together.

### Known limitations

Retry verifies existing exports without checking for edits to the original inputs. The browser converts one file at a time. Use the CLI for folders. The full Docker image remains private pending legal clearance. HEIC decoding requires an explicit local build.

## v1.0.1

### Changes

- Use PaddlePaddle's pinned English ONNX weights and extract their matching alphabet for photo OCR.
- Publish the lightweight Linux amd64 image as `ghcr.io/mayushkatech/aidocprep-lean:1.0.1` and as a Docker archive with the same manifest. Both support text, CSV, TSV, JSON, JSONL, XML and basic DOCX without bundled HEVC.
- Add one-command local builds for PDF, OCR and Office readers, with HEIC decoding available by explicit opt-in.
- Check SDK upgrades and rollbacks from 1.0.0, verify anonymous registry pulls and retry transient Tika download errors in CI.
- Build a private full container with a decoder-only HEIC reader, still-image OpenCV, Debian Pandoc and an Office-focused Tika JAR.
- Record system, Python, Java and model inputs, collect matching source archives and check every image layer for excluded content.
- Verify the proposed source archive, native library provenance and replacement builds. Rehearse signed image and source delivery locally while distribution of the full image stays disabled.

### Migration

For photo OCR, install the full Python extras and rerun `python -m setup_ocr`. Existing installations need the new model and matching dictionary. Keep the previous environment and its runtime files for rollback. Document and chunk schemas are unchanged.

### Known limitations

Photo OCR can split a printed line across several elements or repeat a character where detected regions overlap. Check adjacent elements and their positions against the source before relying on an extracted phrase.

The full image and additional reader builds remain private. See [distribution status](https://github.com/mayushkatech/ai-doc-prep/blob/v1.0.1/container/DISTRIBUTION.md) for details. The v1.0.0 tag and historical files remain unchanged.

## v1.0.0

### Changes

- Establish compatibility guarantees for the Python SDK, CLI, local HTTP endpoints, document v1 and chunk v1.
- Route headerless WordPerfect 4.2 files with recognized settings and paired bold controls to libwpd so formatting bytes stay out of the text.
- Recheck low-confidence printed identifiers with two adjacent separators against the source pixels at two scales. Revised readings retain their source box and review flag.
- Add versioned beta examples, a two-way wheel upgrade check and a separate local qualification procedure for unseen documents.
- Generate the Word demo from three original XML parts and exclude test fixtures and audit data from source downloads.
- Preserve cell addresses and type information across sparse rows in HTML exports of legacy spreadsheets.

### Migration

Upgrade the wheel or checkout from 0.3.0. Keep existing v1 JSON and chunk files. No conversion or schema migration is required. The workspace still defaults to three parts. Request Markdown explicitly. Check complete, partial and failed results separately. Keep the previous wheel and back up batch outputs before switching versions.

### Known limitations

- Full runtime qualification targets Python 3.14 on Windows and Ubuntu. Other Python versions permitted by package metadata need separate verification.
- OCR, table detection and reading order are estimates. Verify critical identifiers and amounts against the source. Spreadsheet formulas are not recalculated.
- Chunks need the complete document in memory and an explicitly installed vocabulary. A single large table can dominate memory use.
- The workspace is for local single-user use. Source downloads omit the test corpus. Redistribution of an unfiltered repository copy or a prebuilt container image remains on hold.

## v0.3.0 (beta prerelease)

### Changes

- Download compact Markdown for the complete extraction from the workspace or write it from the Python SDK.
- Convert files and folders with the aidocprep command. Retry failed batch entries from the local manifest.
- Generate JSON Lines for retrieval with token budgets, document digests and source spans. Install a vocabulary explicitly before converting offline.
- Navigate flagged OCR readings in the full document, including those outside the preview.
- Build a local Linux x86-64 workspace image with a read-only root filesystem and temporary conversion storage.

### Migration

Existing SDK imports, v1 JSON and the three conversion endpoints remain compatible. The browser requests a fourth workspace part with `include_markdown=1`. Callers that omit the flag keep the original three parts. Upgrade the checkout and reload the workspace together. The installed CLI defaults to JSON on stdout. Treat exit 3 as a partial extraction and inspect stderr before using the result.

### Known limitations

- Markdown omits detailed formatting and confidence metadata. Keep JSON for auditing.
- Chunks require the full document in memory. Context and overlap can shrink to accommodate the token limit. A budget too small for one character fails.
- OCR confidence is approximate. Repeated words without exact character offsets can require checking the displayed source box.
- Batch processing is sequential. Use a fresh output directory for a new run. Keep the manifest for retries.
- The container is for local builds. Distribution of the image and full repository archive remains on hold.

## v0.2.0 (beta prerelease)

This candidate targets Python 3.14 on Windows and Ubuntu Linux.

### Changes

- Filtered explicitly hidden HTML and improved detection of text that resembles binary files, mail or delimited data.
- Added native PDF reading order around spanning headings and borderless table detection for repeated row and column layouts.
- Preserved Word list starts and restarts, and placed text box paragraphs at their source anchors.
- Recovered uncached Excel chart data from local worksheet cells where possible. Unresolved references retain a warning and partial status.
- Added checks against the printed characters in scanned amounts and identifiers. Inspect flagged words and locations in `ocr_review`.
- Switched to row-by-row HTML output for tables. The workspace can now show a preview while preparing downloads.

### Migration

Existing SDK imports, the v1 document schema and all three HTTP routes remain available. If you compare exports across versions, check for changes in element order, table boundaries and chart status. Element IDs belong to a single conversion.

The browser workspace requires a checkout. It opts into progressive delivery with `/api/workspace?name=file.csv&progressive=1`. The default response still contains exactly `preview`, `document` and `html`. Wait for all three parts before using downloads.

### Known limitations

- HTML visibility checks cover attributes and inline styles only. Ambiguous PDF rows can remain paragraphs. Floating Word text follows source order, which can differ from page layout.
- Chart recovery accepts bounded local A1 references only. It never calculates formulas or opens external workbooks.
- OCR can miss words or misread numbers. Results can depend on local fonts and models. Verify critical values against the source.
- A large CSV still forms one table in memory. A preview can show just an excerpt, even when extraction is complete.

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
