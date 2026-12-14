# Changelog

## v1.3.0

### Changes

This release combines the development milestones since v1.0.1.

- Request minimum field counts on scans and optional local OCR suggestions. Inspect alternate layouts, model evidence and unresolved values without changing the transcription. Compact labels and embedded DOCX and ODT images retain review flags.
- Count required fields in scanned regions independently of native PDF text. Keep each repeated reading with its own label and flag empty values before neighboring labels.
- Separate adjacent Word replacement values with a directional arrow and label edits inside a word or number. Map citations back to tracked runs. Honor declared HTML and XML encodings and flag conflicts.
- Preserve XML paths and attributes in retrieval and Markdown. Explain empty chunk exports. Recognize currency-coded amounts in headerless invoice rows.
- Check selected OCR identifiers with `OCRField` masks, allowed values and checksums. Inspect the original text and alternate readings in review metadata. The built-in reader checks ambiguous digits even at high confidence.
- Preserve separate HTML table values and avoid hiding meaningful email content behind a placeholder. Incremental batches refresh after changes to optional Python readers or tool availability.
- Reject malformed BOM-marked UTF-8 with a byte offset, warn on mixed encoding signals, preserve irregular pipe-separated columns and open Markdown beginning with numbered links.

- Choose `--strategy balanced`, `paragraph` or `sentence` for retrieval chunks. Control repeated headers with `--table-headers auto`, `first` or `none`. Consecutive worksheet rows can share header context inside ZIP files and email attachments. Chunk boundaries and overlap keep signs and accounting parentheses with recognized prices when they fit. Repeated headings cannot form standalone chunks.
- Use `cite_chunk` to check an individual quotation against a trusted full document. For repeated lookups, `CitationResolver` snapshots the source once, verifies each chunk and indexes table rows on first use. Citations include JSON line numbers, JSON pointers and nested worksheet entry numbers when available.
- Run `batch --incremental` to refresh a changing folder. The cache checks source and export bytes, settings, SDK version and converter code. It protects edited outputs and refreshes incomplete results. Batch summaries show attempts, writes and reuse. A temporary journal lets both batch modes verify completed exports after interruption.
- Choose reader profiles, set an explicit encoding or delimiter and decode legacy text exports with custom extensions. The CSV reader prefers pipes for ambiguous `.psv` exports and scans uneven input without splitting the whole file into lines. Check local tools, OCR models and tokenizer data with `aidocprep doctor` or `capabilities()`. Run `aidocprep --version` to identify your SDK.
- Preserve decimal-comma amounts in ledgers with missing fields. Ambiguous delimiters and unequal row lengths produce warnings. The base SDK recognizes tag-shaped fields and recovers JSON Lines records between markup errors without the XML extra. A malformed line no longer changes surrounding UTF-8 text. Multipart email preserves the plain-text alternative and readable attachments when HTML support is unavailable.
- Retain bracketed log entries, plain-text punctuation and large CSV fields. Decode escaped XLSX strings and email attachment character sets. Include warnings in Markdown even when conversion completes.
- Improve PDF column order and centered table headings. Scanned tables preserve row and column geometry. OCR review uses unrounded scores, preserves signs and percentages and leaves scores unset for unmeasured revisions. A second reading of ambiguous identifiers can flag conflicts without changing the text or score.
- Validate SDK inputs and saved document metadata, report JSON syntax locations and reject incomplete writes and truncated replays. Large standalone CSV and TSV exports process rows in batches to limit memory use. The SDK includes offline v1 schemas and avoids collisions with application modules named `converter` or `parsers`. Windows command diagnostics use UTF-8 when redirected.
- The workspace identifies the edition and available formats before upload. Lightweight builds link to the matching reader instructions. Multi-file drops clear stale outputs. The JSON preview respects UTF-8 boundaries. Keyboard users can reach results, expand entries and page through content without losing their place.
- HTTP uploads without a byte count return 411. Explicitly empty uploads return 422. CI checks clean SDK installations, Chrome behavior and parity between the wheel and lightweight image.
- Evaluate retrieval with an offline BM25 benchmark and check OCR confidence on synthetic labels. Sealed comparisons verify source locations, expected errors and OCR marks. Run `tests/quality/preflight.py` in a checkout to verify inputs or create practice files and a screen-reader worksheet.

### Migration

Existing v1 documents, chunks, public imports and regular retry manifests remain supported. Use the public `aidocprep` package for integrations. Update workspace assets and server together. Start incremental batches in a new output folder. Earlier incremental manifests without a converter fingerprint refresh once. Keep the full document with the search index and rebuild the index when regenerating chunks or changing settings. Review changed PDF ordering, OCR flags and worksheet header context.

### Known limitations

Delimiter inference, sentence boundaries, layout and OCR use heuristics. Review critical values against originals. Diagnostics check prerequisites without running the readers. Only top-level inputs use explicit text overrides. Removed inputs or unsuccessful refreshes can leave stale exports on disk. Consult the manifest and use a fresh output directory after external reader or model changes. Independent evaluation is still required. The full Docker image remains private pending legal clearance.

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
