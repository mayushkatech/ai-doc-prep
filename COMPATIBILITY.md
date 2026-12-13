# Compatibility and upgrades

Version 1.0.0 starts the stable 1.x line. A client using the interfaces below can upgrade within 1.x without changing its calls or rewriting its saved documents. This also applies to the reviewed 0.3.0 examples linked below. Package, document, chunk and batch versions are distinct.

Patch releases fix defects. Minor releases may add optional capabilities. Readers can improve text, order, formatting and warnings in either kind of release. Pin the application, dependencies, models and fonts if you need to reproduce an earlier extraction. A breaking change requires a new major version of the affected contract, a changelog entry and a migration guide covering old data and rollback. A new schema gets a new URL. Existing v1 URLs keep their v1 meaning. Deprecations are documented before removal.

## Platforms

| Environment | Evidence and support |
| --- | --- |
| Windows 11 x64, CPython 3.14 | Local Windows test target with Python-only and full profiles |
| Ubuntu 24.04 x86-64, CPython 3.14 | Local Linux test target with both profiles, including the full Java and OCR runtime |
| Windows Server 2025 and Ubuntu 24.04, CPython 3.14 | [Hosted CI matrix](.github/workflows/ci.yml). Check both profiles at the proposed release commit before distribution. |
| Other systems and Python versions | Package metadata permits Python 3.12 and later. Compatibility outside the tested matrix is unverified. Optional wheels and external tools may be unavailable. |

The [installation guide](README.md#quick-start) separates the dependency-free SDK from PDF, full and chunk features. A wheel upgrade does not install the browser workspace, Java, OCR programs, language data or tokenizer vocabularies.

## Python

Import from `aidocprep`. Existing direct imports of the original converter functions and types from `converter` remain supported.

| Interface | Contract |
| --- | --- |
| `create_converter(formats, *, parsers, detectors, ocr, preview)` | All arguments are optional. The default enables built-in readers, automatic local OCR and HTML. Returns a `Converter`. |
| `convert(name, data, *, preview=True)` and `Converter.convert` | Accept filename and bytes. Return a document dictionary. The instance method inherits its preview setting unless overridden. Use `preview=False` for the canonical schema. |
| `write_document(name, data, output)` and `Converter.write_document` | Write one complete document to a binary stream and return metadata and element count. Discard unfinished output after an exception. |
| `saved_elements`, `document_html`, `write_markdown` | Replay an SDK spool or render ordered content. Retain the original JSON for metadata and audit. |
| `iter_chunks`, `write_chunks` | Consume the full document and produce chunk dictionaries or UTF-8 JSON Lines with source references. |
| `ParseError` | Inspect `code` and optional format information in `fmt`. Local file errors may raise `OSError`. Invalid arguments and missing tokenizer data can also fail before conversion. |

For [custom readers](README.md#adding-or-replacing-a-reader), keep using `ParserSpec(label, loader)`, detector pairs and the documented reader arguments. Readers yield elements and can use `context.child` and `context.report.skip`. The converter assigns IDs. For [custom OCR](README.md#choosing-ocr), provide a factory returning a callable that accepts a Pillow image and yields text with pixel boxes and optional confidence. The factory is lazy and shared within a conversion. Internal registry types, parser modules and browser DOM selectors are implementation details.

## Command line

The console command and `python -m aidocprep` accept the same arguments.

- `convert INPUT [-o OUTPUT]` writes to stdout by default. Use `-` for stdout or provide a new file path.
- `batch INPUT_DIR -o OUTPUT_DIR [--retry-failed]` writes a separate output tree with a versioned manifest. Keep the input tree, output tree, settings and previously successful files unchanged for retries. Preserve the manifest with the files.
- Both accept `--output` for `-o`, `--format json|html|md|chunks` (default JSON) and `--ocr auto|off` (default auto). Chunk options are `--limit`, `--overlap` and `--tokenizer`. Defaults are 512, 64 and `o200k_base`. The alternative vocabulary is `cl100k_base`.
- Exit 0 means complete, 1 means failure, 2 means invalid usage and 3 means partial recovery. In batches, failure takes precedence over partial recovery. Diagnostics go to stderr. Message wording can change.

## Local HTTP and saved data

POST raw bytes with `Content-Type: application/octet-stream`, a byte `Content-Length` and an optional URL-encoded `name` query parameter. HTTP 200 can carry either `complete` or `partial`. Inspect `status` and `warnings` before consuming the result.

| Route | Successful response |
| --- | --- |
| `/api/document` | [Document v1](web/schemas/aidocprep-document-v1.json) JSON with `schema_version` equal to `"1.0"` |
| `/api/convert` | Document plus `document_html`. Remove that extra property before canonical validation. |
| `/api/workspace` | Multipart form data in order with `preview`, `document` and `html`. Only `include_markdown=1` adds a fourth part, `markdown`. With `progressive=1` the preview has its own byte length. Require a complete final boundary before saving exports. |

The document contains the full element array. The preview can contain a bounded prefix and a separate excerpt. Use the complete exports for downstream processing. JSON failures carry `status: "failed"`, a machine-readable `code`, an `error` description and sometimes `format`. Handle 400 for malformed values, 413 for upload limits, 415 for media type, 422 for conversion errors, 429 for busy and 500 for local I/O. Treat an interrupted response as a failed transfer. Preserve unfamiliar error codes for diagnostics.

GET `/schemas/aidocprep-document-v1.json` or the legacy alias `/schemas/folio-document-v1.json` for the same document schema. Element IDs start at `e1` and follow array order within one export. Keep the original document alongside any citations. IDs may change on re-extraction. Retain nested `source_path` components, page or slide numbers and cell addresses when present.

GET `/schemas/aidocprep-chunks-v1.json` for the separate [chunk schema](web/schemas/aidocprep-chunks-v1.json). Each line is a v1 object with its document digest, chunk ID, token counts and spans. Offsets are zero-based Unicode code points with exclusive ends. Join only `content` spans by element ID in stream order to reconstruct text. Overlap and repeated context are additional reading aids. Honor closed objects in both schemas and tolerate extra properties only where permitted.

For EPUB, use `part` for the chapter path and `spine_index` for its one-based reading position. An outer attachment path remains in `source_path`. Notebook `notebook_cell` and `output_index` are one-based. Use `part` to distinguish cell source from saved output. TXT paragraphs can contain multiple lines. Use `splitlines()` on their text if you need logical lines. Terminal newline preservation is unspecified.

## Upgrade from 0.3.0 and roll back

1. Preserve the old environment, wheel, source files, batch outputs and manifest. Make a fresh environment for 1.0.0. Install the same extras and configure the same local resources. For an existing minimal environment use `python -m pip install --upgrade ./aidocprep-1.0.0-py3-none-any.whl`.
2. Update the workspace checkout and reload the browser together. No changes to the v1 client or saved JSON are required. Compare the [complete document](tests/compatibility/v0.3.0/complete.json), [partial document](tests/compatibility/v0.3.0/partial.json), [partial chunks](tests/compatibility/v0.3.0/partial.chunks.jsonl) and [failed response](tests/compatibility/v0.3.0/failed.json).
3. To roll back, restore the earlier environment and checkout or reinstall the retained 0.3.0 wheel and its dependencies. Use the saved outputs. Avoid mixing new batch work into an older output directory.

From the 1.0.0 checkout, rehearse both directions with two local wheels in a disposable environment. Adjust paths to the archives.

```sh
python tests/compatibility/rehearse_upgrade.py ../aidocprep-0.3.0-py3-none-any.whl ./dist/aidocprep-1.0.0-py3-none-any.whl
```

Use `--pillow-wheel PATH` with a matching local Pillow wheel for the installed OCR provider probe. The [compatibility tests](tests/compatibility/README.md) also exercise both versioned schemas and the optional tokenizer.
