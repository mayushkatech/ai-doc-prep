# AIDocPrep

AIDocPrep converts PDFs, Office files, emails and scans into ordered JSON, HTML, Markdown and source-linked chunks on your computer. Use the Python SDK in your own code or open the browser workspace to inspect page regions, worksheet cells, slides and attachment paths. Check the extraction status and warnings before using the result.

## Quick start

Start in an empty directory to try the Python SDK and command line from [PyPI](https://pypi.org/project/aidocprep/). If you want to test changes from the [Git checkout](https://github.com/mayushkatech/ai-doc-prep), use the [checkout installation commands](#installation-options). To try the browser without installing Python, skip to the [lightweight Docker workspace](#lightweight-docker-workspace).

The tested targets are Python 3.14 on Windows and Ubuntu Linux. The package accepts Python 3.12 and newer. See [compatibility and upgrades](#compatibility-and-upgrades) for details. Create and activate a virtual environment once.

**Windows PowerShell** with the Python launcher

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If script execution is restricted, use `.\.venv\Scripts\python.exe` in place of `python` below.

**Ubuntu** with Python 3.14 and its `venv` module installed

```bash
python3.14 -m venv .venv
source .venv/bin/activate
```

### Python SDK

Install the SDK in your environment. Converting text needs only the standard library.

```sh
python -m pip install aidocprep
```

Run `python` and paste this example. It prints `complete e1 First paragraph.`

```python
from aidocprep import create_converter

reader = create_converter("txt", preview=False)
doc = reader.convert("notes.txt", b"First paragraph.\n\nSecond paragraph.")
first = doc["elements"][0]
print(doc["status"], first["id"], first["text"])
```

Type `exit()` to return to the shell. Run `python -m pip show aidocprep` to check the installed version and location. You can now [try the CLI](#command-line) or add optional readers.

#### Installation options

Choose one column. PyPI works in any folder. Run checkout commands from the repository root. For a local wheel, download it and `SHA256SUMS` from the same [SDK release](https://github.com/mayushkatech/ai-doc-prep/releases). Verify the checksum, replace `VERSION` with the version number in the filename and run the command in the download directory.

| Profile | From PyPI | From a checkout | From a local wheel |
| --- | --- | --- | --- |
| Minimal, including TXT | `python -m pip install aidocprep` | `python -m pip install .` | `python -m pip install ./aidocprep-VERSION-py3-none-any.whl` |
| Native PDF text and tables | `python -m pip install "aidocprep[pdf]"` | `python -m pip install ".[pdf]"` | `python -m pip install "./aidocprep-VERSION-py3-none-any.whl[pdf]"` |
| Full Python readers | `python -m pip install "aidocprep[full]"` | `python -m pip install ".[full]"` | `python -m pip install "./aidocprep-VERSION-py3-none-any.whl[full]"` |
| Retrieval chunks | `python -m pip install "aidocprep[chunks]"` | `python -m pip install ".[chunks]"` | `python -m pip install "./aidocprep-VERSION-py3-none-any.whl[chunks]"` |

To pin a PyPI release, replace `VERSION` in `"aidocprep[full,chunks]==VERSION"` with its version number. For a source distribution, substitute `aidocprep-VERSION.tar.gz` for the wheel filename. Both SDK archives include the command line and setup helpers. The browser and Word sample require a checkout, the GitHub source ZIP or tarball, or a container. GitHub source downloads exclude the test corpus and contributor tooling. For those, use a shallow checkout of `main`.

For native PDFs, use `create_converter("pdf", ocr="off")`. The full profile adds Office, image and other readers. Scans and legacy files can also need [external tools](#ocr-and-legacy-documents).

### Command line

The SDK install provides `aidocprep`. Use `python -m aidocprep` to select the interpreter explicitly. From an empty working directory with the SDK installed, create a text file and print it as Markdown.

```sh
python -c "with open('note.txt', 'xb') as f: f.write(b'Delivery is due on Tuesday.')"
python -m aidocprep convert note.txt --format md
```

Expect a `# note.txt` heading and the delivery sentence. The first command only creates a new file. To repeat the conversion, run just the second command.

**Checkout only** — For the Word demo, install the full readers and run these commands from the repository root with new output paths.

```sh
aidocprep convert web/samples/payment-terms.docx --format md
aidocprep convert web/samples/payment-terms.docx --format html -o terms.html
aidocprep convert web/samples/payment-terms.docx --ocr off -o terms.json
```

The default is JSON on stdout. Use `--format json|html|md|chunks` and `--output PATH` to create a file. Choose `--ocr auto` (default) or `--ocr off`. Diagnostics and warnings go to stderr. File exports are staged next to the destination, then published only if that name is free. Use `--output` when protecting existing files matters. Shell redirection can truncate a file before the program starts.

| Exit | Meaning |
| --- | --- |
| 0 | Complete |
| 1 | Conversion, file or output failure |
| 2 | Invalid arguments |
| 3 | Partial extraction with recovered content |

For folders, use a separate output tree. A batch walks regular files in deterministic order, skips links and processes one input at a time. A file named `invoices/april.pdf` produces `invoices/april.pdf.md` for Markdown. The manifest records relative paths, warnings and status. A failure takes priority over a partial result.

```sh
aidocprep batch input-folder --output export-folder --format md
aidocprep batch input-folder --output export-folder --format md --retry-failed
```

Keep `manifest.json` with the outputs. Fix the failure and rerun with `--retry-failed`, the same folders and the same conversion options. Only failed and pending entries are retried. Starting in 1.3.0, the stderr summary lists how many files this run attempted, how many exports it wrote (including partial exports) and how many it reused from the manifest.

A retry verifies the SHA-256 digest of every previous complete or partial **export**. It does not compare the current source bytes. If an export changed or vanished, restore the original or choose a new output directory. **For edited or new documents, including repaired partial inputs, start a fresh batch in a new output directory without `--retry-failed`.**

For a changing folder, start with `aidocprep batch documents -o exports --incremental` and repeat that command after each change. This mode requires 1.3.0 or later. It hashes the source bytes and the export before reusing a complete conversion. New, changed, missing, partial or failed results are regenerated. Changes to the conversion settings, SDK version, bundled converter code, optional Python reader availability or versions, or detected tool availability refresh the cache. A batch created before the code fingerprint was added refreshes once on the next run. Use a fresh output directory after replacing model files or native executables in place.

Keep the incremental manifest with the exports. Removed sources leave their exports on disk. A failed refresh can also leave an older file, so use the manifest to identify current results. A modified export blocks refresh to protect your edits. Use separate output directories for different formats and for the two batch modes.

Ctrl+C saves progress. After a forced stop, leave the manifest and its hidden `.aidocprep-*.progress` journal together. Rerun the same incremental command or use `--retry-failed` for a regular batch. The reader checks the file identity and checksum before accepting a recovered export. An interrupted write can leave a temporary file. If the filesystem still shows multiple links to a file, review the links before retrying. If an older batch has a pending output without recovery evidence, review that file or use a new output directory. Only incremental mode can replace an existing, verified export. Batch preflight rejects overlapping trees and case-insensitive output collisions.

### Markdown and retrieval chunks

Use Markdown for compact reading. Use JSON when you need precise locations, revision metadata or OCR evidence. The SDK writes a full Markdown export from the same binary JSON spool without repeating extraction.

```python
from tempfile import TemporaryFile
from aidocprep import write_document, write_markdown

with TemporaryFile() as document, open("note.md", "xb") as output:
    meta, count = write_document("note.txt", b"Delivery is due on Tuesday.", document)
    write_markdown(document, meta, output)
```

#### Create retrieval chunks from text

Start in a writable directory with a virtual environment. Set a persistent vocabulary cache before setup and again in any new shell used for conversion. Choose the command for your shell.

**PowerShell**

```powershell
$env:TIKTOKEN_CACHE_DIR = Join-Path $HOME ".cache/aidocprep/tiktoken"
```

**Bash**

```bash
export TIKTOKEN_CACHE_DIR="$HOME/.cache/aidocprep/tiktoken"
```

Run the first two commands online. The last two create a new input and write one UTF-8 JSON line to `passage.jsonl`. These work without a checkout or Word readers.

```sh
python -m pip install "aidocprep[chunks]"
python -m aidocprep.tokenizer o200k_base
python -c "with open('passage.txt', 'xb') as f: f.write(b'Delivery is due on Tuesday.')"
python -m aidocprep convert passage.txt --format chunks --limit 512 --overlap 64 -o passage.jsonl
```

For a local wheel or checkout, replace the first command with the matching [installation option](#installation-options). Missing or corrupt cache data stops chunk creation. Conversion never downloads a replacement. Without a cache override, tiktoken uses temporary storage that the OS can clear.

For the alternative vocabulary, run `python -m aidocprep.tokenizer cl100k_base` and pass `--tokenizer cl100k_base`. The limit is 1 to 1,000,000 tokens. Overlap must be an integer from zero to one less than the limit. Specify both when choosing a limit of 64 or less.

```python
from aidocprep import convert, iter_chunks

doc = convert("note.txt", b"Delivery is due on Tuesday.", preview=False)
for chunk in iter_chunks(doc, limit=512, overlap=64):
    print(chunk["text"], chunk["spans"])
```

`write_chunks(doc, binary_output, **options)` writes UTF-8 JSON Lines and returns the number of chunks. Pass the complete v1 document. The [chunk schema](https://raw.githubusercontent.com/mayushkatech/ai-doc-prep/v1.0.1/web/schemas/aidocprep-chunks-v1.json) describes one line. The document digest covers compact, sorted-key UTF-8 JSON without `document_html`. Each line includes its own digest, tokenizer, count, extraction status and source spans. To reconstruct text, take spans with role `content` in order, slice `chunk["text"][span["chunk_start"]:span["chunk_end"]]` and concatenate by `element_id`. The result matches the original element text. All offsets are zero-based Unicode code points with exclusive ends. Ignore repeated context and overlap during reconstruction.

Headings and table headers consume the same budget as body text. Overlap is a maximum. Chunk boundaries and overlap keep recognized prices with their signs and accounting parentheses when the full expression fits. For example, a chunk can carry `-$12.50` or `(12,50 EUR)`. A very small budget can still split a price. Every emitted chunk includes new source content. Empty elements produce no text spans. Keep the source JSON for empty elements and warnings. Chunking loads the complete document in memory.

Worksheet citations distinguish the source row from the displayed table row (`display_row`). Unverified cell addresses are omitted. Consecutive XLSX and ODS rows can share headers inside a ZIP or email. A `source_entry` number distinguishes worksheets from separate attachments even when names match. It records traversal order within one conversion and can change after edits. Older nested elements without this number stay separate.

### Chunk boundaries and source citations

With the 1.3.0 SDK, the default `--strategy balanced` packs related elements together within the token budget. Use `paragraph` to separate body elements and `sentence` to prefer punctuation when splitting long passages. A token limit can still force a split. The default `--table-headers auto` infers repeated headers. Use `first` when row one contains the headings or `none` for headerless data. Consecutive worksheet rows can share a header within one sheet. A gap in row numbers, a different table reference or a new sheet starts a separate group. Header context is omitted when it cannot fit alongside content.

Rows containing amounts such as `USD 10.00` count as data during automatic header detection. When both leading rows contain amounts with uppercase three-letter codes such as `SEK 10.00`, automatic detection also treats them as data. An explicit `first` still takes precedence.

XML Markdown shows indexed paths, attributes and empty elements. Chunks include a label such as `/order[1]/part[1] qty="4"` when it fits with the complete value. The label is context outside the quoted span. Both citation APIs return `xml_path`, `xml_content`, `tag` and `attributes` when available, including for older plain chunks. An XML file containing only empty flags has no text to chunk. The SDK returns zero chunks. CLI chunk exports fail with guidance to choose JSON or Markdown.

```python
from aidocprep import CitationResolver, convert, iter_chunks

doc = convert("note.txt", b"Delivery is due on Tuesday. Bring the receipt.")
resolver = CitationResolver(doc)
chunks = iter_chunks(doc, strategy="sentence", table_headers="none", limit=8, overlap=0)
for chunk in chunks:
    for citation in resolver.cite(chunk):
        print(citation["source"], citation["element_id"], citation["quote"])
```

Keep the trusted full document alongside your search index. For a single result use `cite_chunk(doc, chunk)`. For multiple results, create one `CitationResolver(doc)` per document. It snapshots the data without the HTML preview and indexes each table on first use. Recreate it after editing the source. Both APIs verify the document and chunk hashes, text, span locations and source offsets. A mismatch raises `ValueError`. Set `include_context=True` to include repeated headings, table headers and overlap. Verification needs no tokenizer. It checks consistency and cannot establish authorship. See the [offline retrieval benchmark](https://github.com/mayushkatech/ai-doc-prep/blob/main/tests/quality/README.md#retrieval).

Both citation APIs return the original JSON Lines `line` number or JSON `pointer` when present on the source record. Use `line` to locate records after a skipped line. An empty pointer identifies the root JSON value. These fields come from the trusted document and do not change the saved v1 chunk format.

### Lightweight Docker workspace

The public image runs on Linux amd64 and supports TXT, CSV, TSV, JSON, JSONL, XML and basic DOCX. Start the workspace from any directory.

```sh
docker pull ghcr.io/mayushkatech/aidocprep-lean:1.0.1
docker run --rm --pull=never --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 ghcr.io/mayushkatech/aidocprep-lean:1.0.1
```

Open [the workspace](http://127.0.0.1:8766) on your computer or [try the API](#api) from another terminal. Keep it on loopback because it has no authentication. You can also [download the same image as a Docker archive](https://github.com/mayushkatech/ai-doc-prep/releases/tag/docker-v1.0.1).

For OCR, PDF, spreadsheets and additional readers without HEVC, run `docker buildx bake -f container/readers.json` from the extracted source or checkout. HEIC decoding is a separate local opt-in. Use the [Docker 1.0.1 guide](https://github.com/mayushkatech/ai-doc-prep/blob/docker-v1.0.1/container/README.md) with the released source or the [current container guide](https://github.com/mayushkatech/ai-doc-prep/blob/main/container/README.md) with `main`. The local tags include the source version.

### Browser workspace

Select one file at a time. In the 1.3.0 workspace the page lists the edition and available readers before upload. Dropping multiple files clears the selection and previous downloads without submitting any of those files. Use [batch conversion](#command-line) for a folder. On the published 1.0.1 image a multiple-file drop selects only the first file.

From the Git checkout, install the full Python dependencies and start the local server. The Word sample works without Java or OCR.

```sh
python -m pip install -r requirements.txt
python app.py --port 8765
```

Open <http://127.0.0.1:8765> and select **Try a Word sample**. Expect **Complete** and two elements. Choose **Download AI-ready JSON**. In `payment-terms.docx.json`, the first paragraph marks `30 days` with `strikethrough` and `15 days` with `underline`. **Save HTML preview** saves the formatted document. **Download Markdown** saves the entire extraction as UTF-8, including content beyond the preview. Use **Elements** → **Source details** to inspect locations. For a scan with flagged readings, choose **Review in Elements**. Use **Previous** and **Next** or the left and right arrow keys on the focused reading. Compare the highlighted text or cell with the original at the indicated box. Review is read-only. **End review** returns to the normal elements view. Press Ctrl+C in the terminal to stop the server.

### OCR and legacy documents

Install only the tools you need. On Windows, put Tesseract with English data on `PATH` for scans and a JDK 17 or newer (`java` and `javac`) on `PATH` for Apache Tika and Office helpers. On Ubuntu, the following installs both, plus multilingual test fonts and `wpd2text` for WordPerfect 4.2.

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-eng openjdk-21-jdk-headless fonts-noto-core libwpd-tools
```

With the full Python dependencies installed, run the corresponding setup commands before starting conversion. Both work in the checkout and with the installed SDK. Each downloads missing assets and verifies SHA-256 hashes.

```sh
python -m setup_ocr
python -m setup_tika
```

Upgrading a full installation to 1.0.1 requires rerunning the OCR helper. It installs PaddlePaddle’s English model and its matching character dictionary. Install the full extras first so PyYAML is available for the dictionary extraction.

The helpers and readers use `.runtime/` when imported from the checkout and `~/.aidocprep/runtime/` under your home directory when installed. To share assets or choose another writable directory, set `AIDOCPREP_RUNTIME` **before setup and conversion**. Use the same absolute path in both sessions. Restart the workspace after changing assets.

OCR setup installs English, Tamil, Hindi, Arabic and Indonesian Tesseract models and an English photographic recognizer. AIDocPrep checks scans for Tamil and Devanagari alongside English and checks isolated lines for Arabic. Without local language models, it checks system languages and warns about missing coverage. Photographs use local RapidOCR detection and recognition. For standalone images, AIDocPrep can reread faint print, suppress red stamps over black text and check the orientation of a second reading. On Indonesian receipts it can reread a clipped initial when ink and nearby words support the correction. Tika setup installs the Apache Tika 3.4.0 JAR.

## Detection and coverage

Strong binary signatures, ZIP package contents and compound-file streams take priority over the filename. A `BM` or `MZ` prefix can also begin ordinary text. The reader checks file structure, encoding, markup, mail headers and delimiters to distinguish cases such as Markdown pipe tables and delimited records. Ambiguous text formats use filename hints. Extension mismatches appear in the warnings.

| Input | Output and tested behavior |
| --- | --- |
| PDF | Native text boxes retain page numbers and bounding boxes. The reader infers column order around spanning headings. Ruled tables take priority. Repeated row and column alignments can identify a borderless table. Ambiguous rows can remain paragraphs. English, Tamil and Hindi OCR reads image regions on mixed pages. For image-only PDFs, AIDocPrep uses OCR positions and available vector grid lines to recover table cells. Pages made of small text images retain one row per printed line, including empty cells and continuation lines. JSON includes row coordinates, column boundaries and cell OCR confidence. Repeated printed character shapes help resolve ambiguous codes. AIDocPrep rereads labelled IFSC codes and GST identifiers from the pixels and checks candidate formats. Small-print columns are reread at higher magnification. Recognized geometric emblems retain their page coordinates. OCR of unfamiliar fonts and blurred scans may still need visual review. Tables with matching headers at adjacent page boundaries can carry a possible-continuation reference. Interactive PDFs retain named fields and values, page-linked URLs, outline destinations and text annotations. Inline typography remains approximate. |
| DOCX | Main-body paragraphs, headings, table cells and merge properties, headers, footers, footnotes and endnotes. Lists retain levels and style inheritance. Numbered items use `list_ordinal` for starts and restarts. Text box paragraphs appear at their source anchors with available shape IDs and positions. Floating boxes can appear in a different order on the printed page. Inserted and deleted text carry separate revision marks. Nested tables retain their position within surrounding cell text, including rows and cells inside Word content controls. The package relationships locate the main body and internal imports. Bookmarks and content-control checkbox states are exported. Embedded Windows metafiles use the local Java development kit and OCR when they contain bitmap text. Unreadable imports and embedded drawings can trigger partial status. |
| XLSX | One element per populated row with sheet and cell addresses. Formula text, available cached values, formatted Excel dates, merged ranges and hidden sheet state are retained. Cell font marks and partially styled rich strings retain their text boundaries. Classic Excel notes retain their cell addresses, authors and formatted text. The export also records defined names, cell hyperlinks, list validations, conditional formatting formulas and populated hidden rows. Charts on worksheets and chart sheets retain titles, locations and available cached series values. For missing chart caches, the reader looks up local A1 references and uses stored cell values or cached formula results. Unresolved references stay in the export with a warning and partial status. Sparse coordinates stay sparse. Formulas are never executed. |
| PPTX | Slides in presentation order with text boxes, grouped shapes, tables, speaker notes and OCR for embedded raster pictures. Native chart series retain cached categories and values at their slide position. Direct run formatting is retained in text boxes, tables and notes. Legacy MS Graph objects retain numeric datasheet rows and available preview labels. Strict Open XML presentations, hidden slides, SmartArt text, native equations and embedded Excel workbooks are supported. Other unsupported shapes produce warnings. |
| EML | Decoded headers, one representation of each alternative body, including semantic formatting when available, plain-text quoted replies and recursively parsed MIME attachments, including inline pictures. Without the HTML reader, a multipart message uses an available plain-text alternative and reports a warning. An unreadable HTML-only body yields a partial result when other content is available. Supported attachments are still processed. Nested items retain their source paths. |
| CSV / TSV | CSV warns when multiple delimiters fit the sample. For a `.psv` file, the reader checks pipe boundaries even when a wide first record, missing trailing cell or unfinished quote could make commas in names look like separators. An explicit delimiter or a `sep=` directive still takes priority. Verify ambiguous amounts against the source. Add a first line such as `sep=;` or `sep=,` to specify the separator. TSV uses tabs even when values contain commas. Both retain embedded line breaks, escaped quotes, empty cells, unequal row lengths and completed records before malformed quoting. |
| TXT / Markdown / RTF | Plain-text line breaks including carriage-return-only files, Markdown headings, nested lists, fenced code and pipe tables, plus RTF Unicode text and cell boundaries. RTF preserves headers, footers, footnotes, paragraph boundaries, direct character formatting, strikethrough, and explicit formatting resets in paragraphs and cells. Plain and delimited text support UTF-8, BOM-marked UTF-16/32, recognizable BOM-less UTF-16 and Windows-1252. An invalid UTF-8 byte after a UTF-8 marker produces an error with its zero-based byte offset. A Windows-1252 fallback with mixed encoding signals returns partial results. Verify the source and choose an explicit encoding. |
| JSON Lines / NDJSON | Retains the exact JSON text and original line number of each valid record. Reports malformed lines and continues with later records. Two initial standalone objects or arrays identify extensionless files. Use a filename hint for single records or scalar streams. |
| Jupyter notebook | Reads v4 Markdown, code, raw cells, attachments and saved outputs in cell order. Records distinguish cell source from output, including streams, errors, rich displays and OCR from embedded raster outputs. Code is read as text. Legacy worksheets retain their cell order and worksheet identity. Saved cell tags, supported SVG and JSON displays, and fenced-code language labels are exported. |
| HTML / JSON / XML | HTML titles, headings (including those in lists and table cells), paragraphs, lists and tables. The reader skips `hidden` and inline `display:none` content. Inline `visibility:hidden` keeps table slots and allows explicitly visible descendants. It ignores stylesheets and scripts. JSON retains top-level records with pointers. XML retains tags, attributes, empty elements and mixed text in source order, including significant whitespace. |
| PNG / JPEG / TIFF / GIF / BMP / WebP | Local OCR with frame numbers, image orientation handling and white backgrounds for transparency. |
| ZIP | Recursively parses readable members in memory, retains nested paths and reports skipped members. |
| ODT / ODS / ODP | ODF retains named bookmarks and spreadsheet named ranges. ODT reads body styles, image alternatives and master-page headers and footers. ODS retains sheet names, sparse cell addresses, repeats, formula caches and form labels. ODS and ODP resolve named text and paragraph styles for bold, italic, underline and strikethrough. ODP retains slide order, speaker notes, text and OCR for supported embedded images. |
| EPUB | Reads XHTML in the package spine order, including image descriptions, chapter paths and nested lists. |
| DOC / XLS / XLSB / PPT / MSG | Apache Tika compatibility extraction. Spreadsheet tables retain available sheet names, PPT text retains available slide numbers, and MSG preserves attachment paths. Embedded legacy PPT graph datasheets use a local Java development kit (17+) and Apache POI. |
| Additional binary documents | Apache Tika identifies binary formats, including extensionless WordPerfect. WordPerfect 4.2 extraction requires libwpd’s `wpd2text` on PATH (Debian package `libwpd-tools`). Other MIME types are best effort. |

OCR can compare printed amounts and identifiers against the shapes of characters in the scan. Results depend on scan quality and can vary with the availability of matching local fonts such as Consolas. AIDocPrep bundles no fonts. PDF column order and table detection are inferred from layout. Borderless tables, unusual reading orders and non-text figures can require review even when parsing finishes. A complete status means the selected reader finished. Verify critical values against the source. The engine does not unlock password-protected files.

Photo OCR can split one printed line across several elements. Overlapping regions can repeat a character even at high confidence. When matching a phrase, check adjacent elements in reading order and compare their positions with the original image.

OCR elements can carry an `ocr_review` array. Each entry identifies a reading or missing field and its bounding box. A measured Tesseract score below 60 is flagged on the 0–100 scale. Comparable scores with different spellings at the same position can trigger `conflicting_readings`. A word changed by the identifier or glyph recovery logic can instead carry `reason: "revised_reading"`. Table entries include zero-based row and column indexes. PDF coordinates use page points and image coordinates use oriented pixels, measured from the top left. A high score can still accompany an incorrect reading, and words the engine completely misses have no score.

## API

In the 1.3.0 workspace, `GET /api/capabilities` returns the application `version`, the active `edition` and a `formats` array of display labels. The lightweight Docker build reports `lean` and seven readers. Release builds also report a source `revision` so the workspace links to the matching reader recipe. Local Python reports a conservative list based on installed dependencies. Use the list for guidance and let the converter detect the content, including any nested documents. Earlier workspaces can return 404 for this route.

POST raw bytes as `application/octet-stream` to `/api/document`. A URL-encoded filename can resolve ambiguous text formats. With the lightweight Docker workspace running, send a text sample from a second PowerShell window. In Bash, use `curl` in place of `curl.exe`. For `python app.py --port 8765` from a checkout, change the URL port from `8766` to `8765`.

```powershell
curl.exe --fail-with-body -H "Content-Type: application/octet-stream" --data-binary "Delivery is due on Tuesday." "http://127.0.0.1:8766/api/document?name=note.txt"
```

Expect `"status":"complete"` and one paragraph. For a local file, replace the sample sentence with `"@note.txt"`. Check `status` and `warnings` even after HTTP 200. Partial results can omit content, such as a PDF inside a ZIP on the lightweight image. See the [Python and Node.js retry examples](#local-http-and-saved-data).

The response has the same format as **Download AI-ready JSON**. The [document schema](https://raw.githubusercontent.com/mayushkatech/ai-doc-prep/v1.0.1/web/schemas/aidocprep-document-v1.json) and [chunk schema](https://raw.githubusercontent.com/mayushkatech/ai-doc-prep/v1.0.1/web/schemas/aidocprep-chunks-v1.json) are also served under `/schemas/` by the workspace.

**Offline schemas** — Both JSON files ship with the SDK starting in 1.3.0. With 1.0.1, use the links above.

```python
import json
from importlib.resources import files

schemas = files("aidocprep") / "schemas"
document_schema = json.loads((schemas / "aidocprep-document-v1.json").read_bytes())
chunk_schema = json.loads((schemas / "aidocprep-chunks-v1.json").read_bytes())
```

By default, `POST /api/workspace` returns a multipart response with exactly three parts. The bounded `preview` comes first, followed by the full JSON `document` and the full `html` export.

To opt into progressive delivery, POST the bytes of `file.csv` to `/api/workspace?name=file.csv&progressive=1`. After extraction, the server sends the preview with its byte length before building the full HTML. Add `&include_markdown=1` to request a fourth part named `markdown` with media type `text/markdown`. The browser requests both options and keeps downloads disabled until it receives and validates all four parts. If the transfer stops early, retry the conversion.

Successful documents contain `schema_version`, `source`, `format`, `parser`, `status`, `warnings` and `elements`. Read the elements in array order. Use `rows` for tables, `runs` for character-level meaning and `source_path` to trace content inside containers. Ordered IDs are local to the conversion. The existing `/api/convert` endpoint adds `document_html` for applications that need the preview. In JSON, each element retains its text and source metadata. Where available, ordered `runs` identify the exact characters affected by formatting. Tables identify styled cells by zero-based row and column. For example, a Word strikethrough becomes `<s>30 days</s>` in HTML and a run marked `strikethrough` in JSON. A tracked deletion in DOCX becomes `<del>` and a `deletion` mark. Use the HTML or the runs when the distinction matters. The plain text includes both phrases.

DOCX extraction supports bold, italic, underline, single and double strikethrough, highlight, subscript, superscript, hyperlinks and revision marks. For legacy Word and other formats routed through Tika, available marks depend on the markup the extractor supplies. HTML and Markdown retain supported inline marks. OCR provides recognized text and available position information. It does not reliably recover typographic edits from a scanned image.

DOCX runs also retain hidden text, small caps, all caps and authored drawing descriptions. Review comments carry their source IDs, authors and dates. Comment ranges mark the affected runs, including ranges that cross paragraphs or table cells. Tracked runs carry the original change type, including moves, and any revision ID, author and date recorded by Word. Explicitly designated table header rows produce HTML header cells.

The text export separates adjacent deleted and inserted values. For example, `Payment due within 30 → 15 days.` shows the old and new values in source order. The arrow always points toward the insertion. It has its own run with `role="revision_boundary"`. Citations crossing a change include `revision_runs` with run indices and element offsets clipped to the quote. Formatted cells include zero-based row and column numbers. Word sometimes records only the changed digits. A change from 30 to 35 can appear as `3[deleted 0][inserted 5]`. Deletions stay visible and generate a warning even when there is no paired insertion. Check the revision metadata before choosing a value.

For spreadsheet ingestion, use each cell's address to locate it in a sparse row. XLSX records preserve the underlying value and available number format, so a value of `0.125` with format `0.0%` can be interpreted as 12.5%. Elapsed-time cells also expose total seconds. For uncached chart data, the reader accepts single cells or one-dimensional ranges of up to 10,000 points, with limits of 50,000 points and 8,388,608 characters per workbook. It never opens external workbooks. HTML cells expose the address, formula and available cached result in separate data attributes. For OCR, the HTML carries the available bounding boxes and confidence scores, including per-cell scores where the parser supplies them. The HTML head records conversion status and warnings for consumers reading the standalone export.

- **Complete** (HTTP 200) means the selected reader finished. Informational warnings can include a filename mismatch or irregular CSV row lengths.
- **Partial** (HTTP 200) retains recovered content and explains skipped pages, parts, attachments or configured limits.
- **Failed** returns a non-success HTTP status with a machine-readable code and explanation. Examples include `encrypted`, `damaged`, `unsupported`, `no_content`, `empty`, `limit` and `dependency`. Errors include the detected format when known.

AIDocPrep processes every PDF page and every populated worksheet row in source order. A PDF page with no extracted text has a page element identifying it as blank, unreadable, or lacking readable text. The canonical API writes records incrementally to a temporary file and returns one JSON document when conversion finishes.

The workspace preview includes up to 120 whole elements from the first 256 KiB of JSON. If the first element exceeds that limit, the browser shows a separate excerpt. For tables, the excerpt shows up to 10 rows and 10 columns plus the total row count. The JSON tab previews at most 50,000 bytes and stops before an incomplete UTF-8 character. All workspace downloads include the full conversion.

For large standalone CSV and TSV files, use `write_document`, the workspace or CLI JSON, HTML and Markdown exports. They process rows in batches while preserving the single v1 table. They can make multiple passes and still need memory for the input, decoded text and largest record. Calling `convert`, reading that table with `saved_elements`, converting nested files or creating retrieval chunks can still load the entire table.

Standalone PDFs, XLSX workbooks and raster images can be up to 256 MiB. Other inputs and nested files can be up to 20 MiB each. Standalone XLSX worksheet XML is read row by row with a 1 GiB expanded package limit and an 80 MiB budget for other parts. Other ZIP packages have an 80 MiB expanded limit. All packages allow at most 3,000 entries. Nested processing has a four-level nesting limit, a 100-file budget and an 80 MiB aggregate input budget. Image readers process up to 100 frames. Up to two local conversions run concurrently. This service is intended for single-user use on loopback.

## Configuring the Python converter

The examples work from a checkout or with an installed SDK. Existing `from converter import ...` imports still work. To stream JSON to a binary file and read its elements back, use `write_document` and `saved_elements`. This example uses an in-memory file.

```python
from io import BytesIO
from aidocprep import create_converter, saved_elements

reader = create_converter(formats=["txt", "pdf"], ocr="off", preview=False)
out = BytesIO()
metadata, count = reader.write_document("notes.txt", b"One.\n\nTwo.", out)
assert metadata["status"] == "complete" and count == 2
assert [e["text"] for e in saved_elements(out)] == ["One.", "Two."]
```

The converter selects the reader by detected content. A disabled format produces an `unsupported` error. In a ZIP or email, that member generates a warning and the other members can still be read. Enable the container format and each attachment format you want to extract. A picture used internally by a PDF or slide follows the enclosing reader’s OCR setting. The original `convert` and `write_document` functions and the web app use the full default configuration.

### Adding or replacing a reader

A `ParserSpec` supplies a metadata label and a zero-argument loader. The loader returns a function that yields document elements. Loaders run on first use within each top-level conversion. Children share the loaded readers and limits. Custom detectors are ordered pairs of a format ID and a predicate taking the filename and bytes. Built-in file signatures take precedence.

```python
from aidocprep import ParserSpec, create_converter

def read_note(data, context):
    yield {"type": "paragraph", "text": data.removeprefix(b"NOTE!").decode("utf-8")}

reader = create_converter(
    formats=["note", "txt", "zip"],
    parsers={"note": ParserSpec("note-reader", lambda: read_note)},
    detectors=[("note", lambda name, data: data.startswith(b"NOTE!"))],
)
assert reader.convert("attachment", b"NOTE!Hello")["elements"][0]["text"] == "Hello"
```

Register under a built-in format ID such as `"txt"` to replace its reader. Use `context.report.skip(reason)` for partial results and `yield from context.child(name, payload)` for attachments. The core supplies document-wide element IDs.

### Choosing OCR

- `ocr="auto"` selects the existing local OCR pipeline when scanning is needed.
- `ocr="off"` keeps native content and records warnings for skipped scan regions. Image-only PDF pages keep their positions.
- `ocr=provider_factory` calls your factory on the first recognition request in each top-level conversion. It returns a callable accepting a Pillow image and yielding dictionaries with `text`, a pixel-space `bbox` of `(left, top, right, bottom)`, and optional `confidence` from 0 to 100. Coordinates start at the top left of the supplied raster. The converter maps these boxes into PDF page coordinates and shares the provider with nested documents.

Inline DOCX and ODT image text uses the existing run format, which records text and image provenance. Standalone raster and PDF OCR elements also retain block coordinates and supplied confidence.

The Apache Tika reader may dispatch its own embedded parsers and OCR inside Java. It reports `unsupported` when a format allowlist, parser customization or nondefault OCR policy would require control over that dispatch. The default full converter continues to support its legacy formats.

## Compatibility and upgrades

Version 1.0.0 starts the stable 1.x line. A client using the interfaces below can upgrade within 1.x without changing its calls or rewriting its saved documents. This also applies to the reviewed 0.3.0 examples in the Git checkout. Package, document, chunk and batch versions are distinct.

Patch releases fix defects. Minor releases may add optional capabilities. Readers can improve text, order, formatting and warnings in either kind of release. Pin the application, dependencies, models and fonts if you need to reproduce an earlier extraction. A breaking change requires a new major version of the affected contract, a changelog entry and a migration guide covering old data and rollback. A new schema gets a new URL. Existing v1 URLs keep their v1 meaning. Deprecations are documented before removal.

### Platforms

| Environment | Evidence and support |
| --- | --- |
| Windows 11 x64, CPython 3.14 | Local Windows test target with Python-only and full profiles |
| Ubuntu 24.04 x86-64, CPython 3.14 | Local Linux test target with both profiles, including the full Java and OCR runtime |
| Windows Server 2025 and Ubuntu 24.04, CPython 3.14 | Hosted CI matrix in the checkout's `.github/workflows/ci.yml`. Check both profiles at the proposed release commit before distribution. |
| Windows Server 2025 and Ubuntu 24.04, CPython 3.12 and 3.13 | Smoke tests for the minimal SDK, CLI and packaged schemas from the wheel and source distribution |
| Other systems and Python versions | Package metadata permits Python 3.12 and later. Compatibility outside the tested matrix is unverified. Optional wheels and external tools may be unavailable. |

The [installation guide](#quick-start) separates the dependency-free SDK from PDF, full and chunk features. A wheel upgrade does not install the browser workspace, Java, OCR programs, language data or tokenizer vocabularies.

### Reading order and OCR review

The built-in reader checks up to eight identifier crops and makes at most two extra OCR calls for ambiguous characters per raster. It prioritizes failed labeled identifiers and can reread highly scored digit strings at higher contrast. A `conflicting_readings` entry can indicate inconsistent digit shapes or competing readings such as O and 0. Where available, `alternative` records the second reading separately from the original text and score. Two readings can agree on an incorrect value.

#### Validate identifiers in the Python SDK

Pass `ocr_fields` to `create_converter` when you know the type of identifier a scan should contain. This example checks the value after a label and a separate table column.

```python
from pathlib import Path
from aidocprep import OCRField, create_converter

reader = create_converter(ocr_fields=[
    OCRField(label="Reference code", pattern="AA99", allowed_values={"OO21", "DP18"}),
    OCRField(column=0, start_row=1, pattern="9999"),
])
doc = reader.convert("scan.png", Path("scan.png").read_bytes())
for element in doc["elements"]:
    for mark in element.get("ocr_review", []):
        print(mark.get("field"), mark["text"], mark.get("field_issue"), mark["bbox"])
```

Masks use `A` for an uppercase ASCII letter, `9` for a digit and `X` for an ASCII letter or digit. Separators `-./_:` match literally. The case-insensitive label selects the following identifier in the same OCR block. Columns and rows are zero-based. The default start row skips one header. Without a label or column, the rule checks each whole OCR text block as a single identifier. Use this option for isolated crops. Rules can also use `checksum=` with a local, side-effect-free callable that accepts the original string and returns a boolean. Leading zeros are preserved.

A `field_issue` can indicate a missing or split value, a format mismatch, an unknown identifier, a failed checksum or a check that could not run. The review box can span a word, provider block, row or cell depending on the available geometry. The converter keeps the recognized text for review. A valid-looking value can still be wrong. Verify important fields against the original.

Labels accept optional trailing `:` or `#`, compact values such as `Ref:0021` and horizontal whitespace, including nonbreaking spaces. A missing value cannot borrow the next configured label. At a shared starting position the longest label takes precedence. Repeated identifiers keep their own review coordinates when known. Word and ODT inline pictures keep the image path, frame and pixel coordinates with their review flags.

When a form has a known minimum number of occurrences per scanned page or image frame, request a coverage check. Suggestions are optional and require a pattern.

```python
from pathlib import Path
from aidocprep import OCRField, create_converter

field = OCRField(label="Reference code", pattern="AA99", min_occurrences=12, suggest=True)
reader = create_converter(ocr_fields=[field], preview=False)
doc = reader.convert("references.png", Path("references.png").read_bytes())
for element in doc["elements"]:
    for check in element.get("ocr_field_checks", []):
        print(check["field"], check["initial"], check["located"], check["missing"], check["unresolved"])
        for reading in check["readings"]:
            print(reading["text"], reading.get("suggestion"), reading.get("suggestion_status"))
```

The first OCR element carries coverage for rules with a minimum or suggestions. When a label falls short, the built-in reader tries one alternate line layout per raster. It reports the alternate associations separately if more values are located. Verify these against the original even when their format matches. A shortfall after retry makes the document partial. Missing values and failed rules count as unresolved even when a suggestion is available. On mixed PDF pages the count covers the scanned areas together. Visible native PDF lines are excluded from the OCR pass and remain in the document. An empty OCR result on a scanned area still triggers a required-field check. Column and whole-block checks use their existing layout. Custom providers retain control of recognition and never trigger the built-in retries.

For up to 12 invalid values with usable coordinates per raster, `suggest=True` runs two local RapidOCR recognizers from the full installation. Only constrained letter or digit positions permit lookalike substitutions such as O and 0. A suggestion must satisfy all configured checks and have at least two votes across the primary and both model readings. Inspect `recognition_evidence` for model outputs. Scores are specific to each reader. Missing models, unsuitable crops, exhausted budgets or disagreement leave the suggestion unset. Text, retrieval chunks and citations retain the original transcription. A wrong pattern can favor a wrong suggestion. Confirm every change against the image.

Starting in 1.3.0, the native PDF reader follows continuous columns across paragraph gaps and can associate centered column headings with aligned rows. For scanned tables, use `row_bboxes` and `column_edges` when present to locate cells. A null cell confidence means the final text has no measured score. Review critical values against the source even when no warning appears. The [quality checks](https://github.com/mayushkatech/ai-doc-prep/blob/main/tests/quality/README.md) include a reproducible English OCR diagnostic.

### Reader profiles and offline diagnostics

These options require the 1.3.0 or later SDK. For an unpublished version, install the wheel built from this checkout. Run `aidocprep doctor` or call `aidocprep.capabilities()` for a local JSON-compatible inventory. Look under `groups` for `ready`, `missing` and setup hints. It checks module availability, executable locations and pinned asset hashes without downloading anything. Test a representative document to check actual execution, system language packs and output quality.

```sh
aidocprep convert ledger.csv --profile tables --encoding windows-1252 --delimiter semicolon
```

```python
from pathlib import Path
from aidocprep import create_converter

reader = create_converter(profile="tables", encoding="windows-1252", delimiter=";")
document = reader.convert("ledger.csv", Path("ledger.csv").read_bytes())
```

The default `auto` enables all registered parsers. `text` allows TXT, CSV, TSV, JSON and JSONL. `lean` adds XML and DOCX to that list. `tables` allows CSV, TSV, XLSX and ODS. Choose one named profile or a custom `formats` list. Profiles restrict readers at all nesting levels. Content detection and dependency requirements still apply.

Use `--encoding` for strict top-level TXT, CSV, TSV, JSON, JSONL, Markdown and HTML decoding. Examples include UTF-8, UTF-16, Latin-1, Windows-1250 through 1258, Shift JIS and GB18030. For a Shift JIS pipe-separated export, use the Python SDK on the host. The lightweight HTTP workspace supports Shift JIS and GB18030 XML declarations. It has no manual encoding override or HTML reader. Try `aidocprep convert export.psv --profile tables --encoding shift-jis --delimiter pipe`. A decoding error fails that file. Omit this option for automatic decoding and recovery of malformed JSON Lines. For CSV and TSV the SDK accepts a comma, semicolon, tab or pipe character. The CLI also accepts `comma`, `semicolon`, `tab` or `pipe`. An explicit delimiter overrides a CSV `sep=` line. Attachments retain their own decoding rules.

Automatic decoding checks XML declarations and HTML head metadata in the first 8 KiB. A byte order mark or explicit HTML codec takes precedence over conflicting metadata and triggers a partial warning. Contradictory explicit and byte order settings fail. Unsupported or conflicting declarations without an override and invalid bytes under the selected codec produce an error. MIME HTML attachments use their own encoding.

### Stable Python imports

Import from `aidocprep`. Starting in 1.3.0, the SDK loads its own modules even when your application contains `converter.py` or a `parsers` package. With earlier releases, run examples in a folder without those names. Existing direct imports of the original converter functions and types from `converter` remain supported wherever that name resolves to the SDK's compatibility module.

| Interface | Contract |
| --- | --- |
| `create_converter(formats, *, parsers, detectors, ocr, preview, profile, encoding, delimiter)` | All arguments are optional. The default enables built-in readers, automatic local OCR and HTML. Returns a `Converter`. |
| `capabilities()` | Return an offline inventory of local reader prerequisites and setup hints. |
| `convert(name, data, *, preview=True)` and `Converter.convert` | Pass a string filename and bytes. For a `pathlib.Path`, use `convert(path.name, path.read_bytes())`. Invalid input types raise `TypeError` before parsing or streaming output. Return a document dictionary. The instance method inherits its preview setting unless overridden. Use `preview=False` for the canonical schema. |
| `write_document(name, data, output)` and `Converter.write_document` | Write one complete document to a binary stream and return metadata and element count. A short write raises `OSError`. Discard unfinished output after an exception. |
| `saved_elements`, `document_html`, `write_markdown` | Replay an SDK spool or render ordered content. Replay checks sequential IDs and required element fields. Read `saved_elements` to exhaustion to check the trailer. Pass `expected_meta=meta` to compare metadata from `write_document`. Markdown checks this automatically. Incomplete spools and mismatches raise `ValueError`. Discard unfinished exports after errors. |
| `iter_chunks`, `write_chunks` | Consume the full document and produce chunk dictionaries or UTF-8 JSON Lines with source references. |
| `CitationResolver(document).cite(chunk, *, include_context=False)` | Reuse a verified document snapshot across lookups. |
| `cite_chunk(document, chunk, *, include_context=False)` | Validate a chunk against the complete source document and return the exact quotes with their locations. |
| `ParseError` | Inspect `code` and optional format information in `fmt`. Local file errors may raise `OSError`. Invalid arguments and missing tokenizer data can also fail before conversion. |

For [custom readers](#adding-or-replacing-a-reader), keep using `ParserSpec(label, loader)`, detector pairs and the documented reader arguments. Readers yield elements and can use `context.child` and `context.report.skip`. The converter assigns IDs. For [custom OCR](#choosing-ocr), provide a factory returning a callable that accepts a Pillow image and yields text with pixel boxes and optional confidence. The factory is lazy and shared within a conversion. Internal registry types, parser modules and browser DOM selectors are implementation details.

### Command-line guarantees

The console command and `python -m aidocprep` accept the same arguments. Starting in 1.3.0, use `aidocprep --version` to identify the installed build. Run `aidocprep convert --help` or `aidocprep batch --help` for examples and defaults. Windows programs that capture stderr should decode the bytes as UTF-8.

- `convert INPUT [-o OUTPUT]` writes to stdout by default. Use `-` for stdout or provide a new file path.
- `batch INPUT_DIR -o OUTPUT_DIR [--retry-failed | --incremental]` writes a separate output tree with a versioned manifest. Keep the input tree, output tree, settings and previously successful files unchanged for retries. Preserve the manifest with the files.
- Both accept `--output` for `-o`, `--format json|html|md|chunks` (default JSON), `--ocr auto|off` (default auto), `--profile`, `--encoding` and `--delimiter`. Chunk options are `--limit`, `--overlap`, `--tokenizer`, `--strategy` and `--table-headers`. Defaults are 512, 64, `o200k_base`, `balanced` and `auto`. The alternative vocabulary is `cl100k_base`. Keep overlap below the limit, for example `--limit 32 --overlap 0`.
- Exit 0 means complete, 1 means failure, 2 means invalid usage and 3 means partial recovery. In batches, failure takes precedence over partial recovery. Diagnostics go to stderr. Message wording can change.

### Local HTTP and saved data

POST raw bytes with `Content-Type: application/octet-stream`, a byte `Content-Length` and an optional URL-encoded `name` query parameter. HTTP 200 can carry either `complete` or `partial`. Inspect `status` and `warnings` before consuming the result.

Pass bytes to your HTTP client so it can calculate the length. Chunked uploads and requests without a length return HTTP 411 (`length_required`). A genuine zero-byte file returns HTTP 422 (`empty`). JSON syntax errors include a one-based line and column when available.

The examples use port 8765 for the local Python workspace. For the lightweight Docker command above use 8766. Both examples retain two valid records and flag line 2 for review. Retry only HTTP 429 with code `busy`, at most twice after the initial request. A partial conversion needs review of its warnings. Correct the media type or input before retrying 415 or 422.

**Python**

```python
from contextlib import closing
from http.client import HTTPConnection
import json
import time

def extract(payload):
    for attempt in range(3):
        with closing(HTTPConnection("127.0.0.1", 8765, timeout=30)) as client:
            client.request("POST", "/api/document?name=rows.jsonl", payload,
                           {"Content-Type": "application/octet-stream"})
            response = client.getresponse()
            result = json.load(response)
        if response.status == 200:
            return result
        if response.status != 429 or result.get("code") != "busy" or attempt == 2:
            raise RuntimeError(response.status, result.get("code"), result.get("error"))
        time.sleep(2 ** attempt)

doc = extract(b'{"id":1}\ninvalid\n{"id":3}')
print(doc["status"], doc["warnings"], len(doc["elements"]))
```

**Node.js** with built-in fetch, saved as `convert.mjs`

```js
import { setTimeout as sleep } from "node:timers/promises";

async function extract(payload) {
  for (let attempt = 0; attempt < 3; attempt++) {
    const response = await fetch("http://127.0.0.1:8765/api/document?name=rows.jsonl", {
      method: "POST", headers: {"Content-Type": "application/octet-stream"},
      body: payload, signal: AbortSignal.timeout(30000)
    });
    const result = await response.json();
    if (response.status === 200) return result;
    if (response.status !== 429 || result.code !== "busy" || attempt === 2) {
      throw new Error([response.status, result.code, result.error].join(" "));
    }
    await sleep(1000 * 2 ** attempt);
  }
}

const doc = await extract(Buffer.from('{"id":1}\ninvalid\n{"id":3}'));
console.log(doc.status, doc.warnings, doc.elements.length);
```

| Route | Successful response |
| --- | --- |
| `/api/document` | Document v1 JSON with `schema_version` equal to `"1.0"` |
| `/api/convert` | Document plus `document_html`. Remove that extra property before canonical validation. |
| `/api/workspace` | Multipart form data in order with `preview`, `document` and `html`. Only `include_markdown=1` adds a fourth part, `markdown`. With `progressive=1` the preview has its own byte length. Require a complete final boundary before saving exports. |

The document contains the full element array. The preview can contain a bounded prefix and a separate excerpt. Use the complete exports for downstream processing. JSON failures carry `status: "failed"`, a machine-readable `code`, an `error` description and sometimes `format`. Handle 400 for malformed values, 411 for missing length, 413 for upload limits, 415 for media type, 422 for conversion errors, 429 for busy and 500 for local I/O. Treat an interrupted response as a failed transfer. Preserve unfamiliar error codes for diagnostics.

GET `/schemas/aidocprep-document-v1.json` or the legacy alias `/schemas/folio-document-v1.json` for the same document schema. Element IDs start at `e1` and follow array order within one export. Keep the original document alongside any citations. IDs may change on re-extraction. Retain nested `source_path` components, page or slide numbers and cell addresses when present.

GET `/schemas/aidocprep-chunks-v1.json` for the separate chunk schema. Each line is a v1 object with its document digest, chunk ID, token counts and spans. Offsets are zero-based Unicode code points with exclusive ends. Join only `content` spans by element ID in stream order to reconstruct text. Overlap and repeated context are additional reading aids. Honor closed objects in both schemas and tolerate extra properties only where permitted.

For EPUB, use `part` for the chapter path and `spine_index` for its one-based reading position. An outer attachment path remains in `source_path`. Notebook `notebook_cell` and `output_index` are one-based. Use `part` to distinguish cell source from saved output. TXT paragraphs can contain multiple lines. Use `splitlines()` on their text if you need logical lines. Terminal newline preservation is unspecified.

### Upgrading from 1.0.0 or 1.0.1

Keep the existing environment and OCR files for rollback. [Install the new SDK](#installation-options) in a fresh environment with the same extras. When upgrading from 1.0.0 with English photo OCR, run `python -m setup_ocr` with the full extras installed and a new `AIDOCPREP_RUNTIME` directory. Keep the model together with its matching alphabet. The 1.0.1 OCR files can be reused. Existing v1 documents, chunks and batch manifests require no migration. To roll back, switch back to the old environment and runtime directory.

### Upgrade from 0.3.0 and roll back

1. Preserve the old environment, wheel, source files, batch outputs and manifest. [Install the new SDK](#installation-options) in a fresh environment with the same extras and configure the same local resources.
2. Update the workspace checkout and reload the browser together. No changes to the v1 client or saved JSON are required. In the Git checkout, compare the [complete document](https://github.com/mayushkatech/ai-doc-prep/blob/v1.0.1/tests/compatibility/v0.3.0/complete.json), [partial document](https://github.com/mayushkatech/ai-doc-prep/blob/v1.0.1/tests/compatibility/v0.3.0/partial.json), [partial chunks](https://github.com/mayushkatech/ai-doc-prep/blob/v1.0.1/tests/compatibility/v0.3.0/partial.chunks.jsonl) and [failed response](https://github.com/mayushkatech/ai-doc-prep/blob/v1.0.1/tests/compatibility/v0.3.0/failed.json).
3. To roll back, restore the earlier environment and checkout or reinstall the retained 0.3.0 wheel and its dependencies. Use the saved outputs. Avoid mixing new batch work into an older output directory.

### Rehearse an upgrade

In a full Git checkout, build a wheel with `python -m pip install build` and `python -m build --wheel`. Choose the command for your previous version to test upgrade and rollback in a disposable environment. Replace `VERSION` with the version number of the wheel in `dist/` and adjust the paths to the downloaded baseline wheels.

```sh
python tests/compatibility/rehearse_upgrade.py ../aidocprep-1.0.1-py3-none-any.whl ./dist/aidocprep-VERSION-py3-none-any.whl
python tests/compatibility/rehearse_upgrade.py ../aidocprep-1.0.0-py3-none-any.whl ./dist/aidocprep-VERSION-py3-none-any.whl
python tests/compatibility/rehearse_upgrade.py ../aidocprep-0.3.0-py3-none-any.whl ./dist/aidocprep-VERSION-py3-none-any.whl
```

Use `--pillow-wheel PATH` with a matching local Pillow wheel for the installed OCR provider probe. The checkout's [compatibility tests](https://github.com/mayushkatech/ai-doc-prep/blob/main/tests/compatibility/README.md) also exercise both versioned schemas and the optional tokenizer.

## Contributing and support

See the [contributor guide](https://github.com/mayushkatech/ai-doc-prep/blob/main/CONTRIBUTING.md) for a smaller checkout, regression tests, package checks and a synthetic bug report. Tests generate PDFs, images, MIME messages, modern Office files and malformed inputs. The full suite also exercises local OCR and Java when installed. The [measurement guide](https://github.com/mayushkatech/ai-doc-prep/blob/main/tests/quality/README.md) explains how to score synthetic examples and compare large-file memory use and preview times.

Report suspected vulnerabilities privately to [sundararaj@mayushkatech.com](mailto:sundararaj@mayushkatech.com). Follow the [security guide](https://github.com/mayushkatech/ai-doc-prep/blob/main/SECURITY.md) and keep real documents, extracted text, logs and downloads out of reports. The workspace is for one local user and has no authentication. It uses temporary files during conversion.

### Public document corpus

The [current corpus](https://github.com/mayushkatech/ai-doc-prep/blob/main/tests/corpus_sources.json) has **49 documents across 32 formats**. The verifier checks the v1 schema, ordered IDs, agreement between the JSON and preview responses, and selected content or structure in each document. A LibreOffice Word fixture checks comment ranges and formatting. Six image encodings use the same published scan. The current checkout uses original DOC, PPT, RTF, XLS and XLSB samples. Benchmark downloads are optional and checksum-verified. See [corpus setup](https://github.com/mayushkatech/ai-doc-prep/blob/main/CONTRIBUTING.md#optional-package-and-corpus-checks).

The **historical 40-document check** went from 26 to 40 passes with original filenames. It covered a four-year budget table in PPT and PPTX, 41 slides in source order and 22 EPUB spine entries with their chapter files. Those results apply only to the earlier set. Report current results out of 49 and keep named and extensionless runs separate.

## License

The [MIT License](https://github.com/mayushkatech/ai-doc-prep/blob/main/LICENSE) covers AIDocPrep's own code. See [third-party notices](https://github.com/mayushkatech/ai-doc-prep/blob/main/THIRD_PARTY_NOTICES.md) and [Apache Tika fixture attribution](https://github.com/mayushkatech/ai-doc-prep/blob/main/tests/fixtures/tika/SOURCES.md) for the terms that apply to each component. Both SDK archives include `LICENSE` and `THIRD_PARTY_NOTICES.md`.

The [software bills of materials](https://github.com/mayushkatech/ai-doc-prep/tree/main/sbom) separate the SDK, lightweight container, private full build and optional installations. The full local image, model caches and downloaded samples are outside the distribution. Older commits and the v1.0.0 Git tag retain earlier test documents and audit data. The published v1.0.0 release archives exclude the tests.
