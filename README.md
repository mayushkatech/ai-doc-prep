# AIDocPrep

AIDocPrep prepares PDFs, Office documents, emails, and scans for AI workflows. It runs locally and preserves document structure and source references. Drop in a document, inspect its detected format and extraction status, then choose **Download AI-ready JSON** to save the whole document in a versioned JSON format. The HTML preview is available separately. Select **Source details** to inspect a page region, worksheet cell, slide, or attachment path.

## Run on Windows

From this project directory, run `python app.py` and open <http://127.0.0.1:8765>. The launcher uses the project's installed virtual environment. The service listens on loopback and uses temporary files for tools that need them.

The Windows setup below uses Python 3.14. For OCR, install Tesseract with English language data and make sure it is on PATH. For legacy document conversion, put Java 17 or newer on PATH.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python setup_tika.py
.\.venv\Scripts\python setup_ocr.py
.\.venv\Scripts\python app.py
```

Open <http://127.0.0.1:8765>, select **Try a Word sample**, then choose **Download AI-ready JSON**.

Run `setup_ocr.py` once to install the checksum-verified English, Tamil, Hindi, Arabic and Indonesian Tesseract models and the English photographic recognizer in the project runtime. AIDocPrep checks each scan for Tamil and Devanagari lettering and can read them alongside English. AIDocPrep also checks isolated lines for Arabic. Photographs use local RapidOCR detection and recognition. On standalone images it can reread faint print with local contrast adjustment and suppress the color of a red stamp when recovering black text. The additional reading must agree with the page orientation before AIDocPrep uses it. For Indonesian receipts, it can reread a clipped initial when visible ink and nearby words support the correction. Extraction runs locally. If the local model set is missing, AIDocPrep uses installed system languages and reports the missing coverage. The Apache Tika setup script downloads a pinned JAR and verifies its SHA-256 digest.

## Detection and coverage

Binary signatures, ZIP package contents and compound-file streams take priority over the filename. For text, the engine checks markup, mail headers, delimiters and encoding. Ambiguous text formats use filename hints. Extension mismatches appear in the warnings.

| Input | Output and tested behavior |
| --- | --- |
| PDF | Text boxes in inferred reading order, ruled tables, page numbers and bounding boxes. English, Tamil and Hindi OCR reads image regions on mixed pages. For image-only PDFs, AIDocPrep uses OCR positions and available vector grid lines to recover table cells. Pages made of small text images retain one row per printed line, including empty cells and continuation lines. JSON includes row coordinates, column boundaries and cell OCR confidence. Repeated printed character shapes help resolve ambiguous codes. AIDocPrep rereads labelled IFSC codes and GST identifiers from the pixels and checks candidate formats. Small-print columns are reread at higher magnification. Recognized geometric emblems retain their page coordinates. OCR of unfamiliar fonts and blurred scans may still need visual review. Tables with matching headers at adjacent page boundaries can carry a possible-continuation reference. Interactive PDFs retain named fields and values, page-linked URLs, outline destinations and text annotations. Inline typography remains approximate. |
| DOCX | Main-body paragraphs, headings, table cells and merge properties, headers, footers, footnotes and endnotes. Numbered and bulleted lists retain their levels, including numbering inherited from paragraph styles. Inserted and deleted text carry separate revision marks. Nested tables retain their position within surrounding cell text, including rows and cells inside Word content controls. The package relationships locate the main body and internal imports. Bookmarks and content-control checkbox states are exported. Embedded Windows metafiles use the local Java development kit and OCR when they contain bitmap text. Unreadable imports and embedded drawings can trigger partial status. |
| XLSX | One element per populated row with sheet and cell addresses. Formula text, available cached values, formatted Excel dates, merged ranges and hidden sheet state are retained. Cell font marks and partially styled rich strings retain their text boundaries. Classic Excel notes retain their cell addresses, authors and formatted text. The export also records defined names, cell hyperlinks, list validations, conditional formatting formulas and populated hidden rows. Charts on worksheets and chart sheets retain titles, locations and available cached series values. When a series has only a range reference, the export includes that reference and reports partial extraction. Sparse coordinates stay sparse. Formulas are never executed. |
| PPTX | Slides in presentation order with text boxes, grouped shapes, tables, speaker notes and OCR for embedded raster pictures. Native chart series retain cached categories and values at their slide position. Direct run formatting is retained in text boxes, tables and notes. Legacy MS Graph objects retain numeric datasheet rows and available preview labels. Strict Open XML presentations, hidden slides, SmartArt text, native equations and embedded Excel workbooks are supported. Other unsupported shapes produce warnings. |
| EML | Decoded headers, one representation of each alternative body, including semantic formatting when available, plain-text quoted replies and recursively parsed MIME attachments, including inline pictures. Nested items retain their source paths. |
| CSV / TSV | CSV delimiter detection and Excel `sep=` directives. TSV uses tabs even when values contain commas. Both retain embedded line breaks, escaped quotes, empty cells, unequal row lengths and completed records before malformed quoting. |
| TXT / Markdown / RTF | Plain-text line breaks including carriage-return-only files, Markdown headings, nested lists, fenced code and pipe tables, plus RTF Unicode text and cell boundaries. RTF preserves headers, footers, footnotes, paragraph boundaries, direct character formatting, strikethrough, and explicit formatting resets in paragraphs and cells. Plain and delimited text support UTF-8, BOM-marked UTF-16/32, recognizable BOM-less UTF-16 and Windows-1252. |
| JSON Lines / NDJSON | Retains the exact JSON text and original line number of each valid record. Reports malformed lines and continues with later records. Two initial standalone objects or arrays identify extensionless files. Use a filename hint for single records or scalar streams. |
| Jupyter notebook | Reads v4 Markdown, code, raw cells, attachments and saved outputs in cell order. Records distinguish cell source from output, including streams, errors, rich displays and OCR from embedded raster outputs. Code is read as text. Legacy worksheets retain their cell order and worksheet identity. Saved cell tags, supported SVG and JSON displays, and fenced-code language labels are exported. |
| HTML / JSON / XML | HTML page titles, headings (including headings in lists and table cells), paragraphs, lists and tables, JSON top-level records with pointers, and XML fields with tags, attributes, empty elements and mixed text in source order, including significant whitespace. |
| PNG / JPEG / TIFF / GIF / BMP / WebP | Local OCR with frame numbers, image orientation handling and white backgrounds for transparency. |
| ZIP | Recursively parses readable members in memory, retains nested paths and reports skipped members. |
| ODT / ODS / ODP | ODF retains named bookmarks and spreadsheet named ranges. ODT reads body styles, image alternatives and master-page headers and footers. ODS retains sheet names, sparse cell addresses, repeats, formula caches and form labels. ODS and ODP resolve named text and paragraph styles for bold, italic, underline and strikethrough. ODP retains slide order, speaker notes, text and OCR for supported embedded images. |
| EPUB | Reads XHTML in the package spine order, including image descriptions, chapter paths and nested lists. |
| DOC / XLS / XLSB / PPT / MSG | Apache Tika compatibility extraction. Spreadsheet tables retain available sheet names, PPT text retains available slide numbers, and MSG preserves attachment paths. Embedded legacy PPT graph datasheets use a local Java development kit (17+) and Apache POI. |
| Additional binary documents | Apache Tika identifies binary formats, including extensionless WordPerfect. WordPerfect 4.2 extraction requires libwpd’s `wpd2text` on PATH (Debian package `libwpd-tools`). Other MIME types are best effort. |

OCR accuracy depends on scan quality. PDF column order and table detection are inferred from layout. Borderless tables, unusual reading orders and non-text figures can require review even when parsing finishes. A complete status describes execution of the selected reader, rather than a guarantee of semantic accuracy. The engine does not unlock password-protected files.

OCR elements can carry an `ocr_review` array. Each entry identifies a word in the exported text and its bounding box. A measured Tesseract score below 60 is flagged on the 0–100 scale. Comparable scores with different spellings at the same position can trigger `conflicting_readings`. A word changed by the identifier or glyph recovery logic can instead carry `reason: "revised_reading"`. Table entries include zero-based row and column indexes. PDF coordinates use page points and image coordinates use oriented pixels, measured from the top left. A high score can still accompany an incorrect reading, and words the engine completely misses have no score.

## API

POST raw bytes as `application/octet-stream` to `/api/document`. A URL-encoded filename can resolve ambiguous text formats. This returns the same JSON as **Download AI-ready JSON**. The machine-readable [v1 schema](web/schemas/aidocprep-document-v1.json) is served at `/schemas/aidocprep-document-v1.json`.

```powershell
curl.exe --fail-with-body -H "Content-Type: application/octet-stream" --data-binary "@report.pdf" "http://127.0.0.1:8765/api/document?name=report.pdf" -o report.json
```

Successful documents contain `schema_version`, `source`, `format`, `parser`, `status`, `warnings` and `elements`. Read the elements in array order. Use `rows` for tables, `runs` for character-level meaning and `source_path` to trace content inside containers. Ordered IDs are local to the conversion. The existing `/api/convert` endpoint adds `document_html` for applications that need the preview. In JSON, each element retains its text and source metadata. Where available, ordered `runs` identify the exact characters affected by formatting. Tables identify styled cells by zero-based row and column. For example, a Word strikethrough becomes `<s>30 days</s>` in HTML and a run marked `strikethrough` in JSON. A tracked deletion in DOCX becomes `<del>` and a `deletion` mark. Use the HTML or the runs when the distinction matters. The plain text includes both phrases.

DOCX extraction supports bold, italic, underline, single and double strikethrough, highlight, subscript, superscript, hyperlinks and revision marks. For legacy Word and other formats routed through Tika, available marks depend on the markup the extractor supplies. HTML and Markdown retain supported inline marks. OCR provides recognized text and available position information. It does not reliably recover typographic edits from a scanned image.

DOCX runs also retain hidden text, small caps, all caps and authored drawing descriptions. Review comments carry their source IDs, authors and dates. Comment ranges mark the affected runs, including ranges that cross paragraphs or table cells. Tracked runs carry the original change type, including moves, and any revision ID, author and date recorded by Word. Explicitly designated table header rows produce HTML header cells.

For spreadsheet ingestion, use each cell's address to locate it in a sparse row. XLSX records preserve the underlying value and available number format, so a value of `0.125` with format `0.0%` can be interpreted as 12.5%. Elapsed-time cells also expose total seconds. HTML cells expose the address, formula and available cached result in separate data attributes. For OCR, the HTML carries the available bounding boxes and confidence scores, including per-cell scores where the parser supplies them. The HTML head records conversion status and warnings for consumers reading the standalone export.

- **Complete** (HTTP 200) means the selected reader finished. Informational warnings can include a filename mismatch or irregular CSV row lengths.
- **Partial** (HTTP 200) retains recovered content and explains skipped pages, parts, attachments or configured limits.
- **Failed** returns a non-success HTTP status with a machine-readable code and explanation. Examples include `encrypted`, `damaged`, `unsupported`, `no_content`, `empty`, `limit` and `dependency`. Errors include the detected format when known.

AIDocPrep processes every PDF page and every populated worksheet row in source order. A PDF page with no extracted text has a page element identifying it as blank, unreadable, or lacking readable text. The canonical API writes records incrementally to a temporary file and returns one JSON document when conversion finishes. If the first element exceeds the inline preview limit, the browser shows an excerpt. For tables, the excerpt includes the first 10 rows and the total row count. Both downloads include the full conversion.

Standalone PDFs, XLSX workbooks and raster images can be up to 256 MiB. Other inputs and nested files can be up to 20 MiB each. Standalone XLSX worksheet XML is read row by row with a 1 GiB expanded package limit and an 80 MiB budget for other parts. Other ZIP packages have an 80 MiB expanded limit. All packages allow at most 3,000 entries. Nested processing has a four-level nesting limit, a 100-file budget and an 80 MiB aggregate input budget. Image readers process up to 100 frames. Up to two local conversions run concurrently. This service is intended for single-user use on loopback.

## Configuring the Python converter

Run the examples from the project directory. Plain TXT uses only the Python standard library. For native PDF text, tables and metadata, install `python -m pip install -r requirements-pdf.txt`. The full setup above adds the other readers and built-in OCR engines.

```python
from pathlib import Path
from converter import create_converter

reader = create_converter(formats=["txt", "pdf"], ocr="off", preview=False)
document = reader.convert("notes.txt", b"First paragraph.\n\nSecond paragraph.")
with open("report.json", "wb") as out:
    reader.write_document("report.pdf", Path("report.pdf").read_bytes(), out)
```

The converter selects the reader by detected content. A disabled format produces an `unsupported` error. In a ZIP or email, that member generates a warning and the other members can still be read. Enable the container format and each attachment format you want to extract. A picture used internally by a PDF or slide follows the enclosing reader’s OCR setting. The original `convert` and `write_document` functions and the web app use the full default configuration.

### Adding or replacing a reader

A `ParserSpec` supplies a metadata label and a zero-argument loader. The loader returns a function that yields document elements. Loaders run on first use within each top-level conversion. Children share the loaded readers and limits. Custom detectors are ordered pairs of a format ID and a predicate taking the filename and bytes. Built-in file signatures take precedence.

```python
from converter import ParserSpec, create_converter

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

## Regression tests

Use the Python 3.14 environment from the Windows setup. The pinned test dependencies require at least Python 3.12.

```powershell
.\.venv\Scripts\python -m pip install -r requirements-test.txt
.\.venv\Scripts\python -m unittest discover -s tests -v
```

Tests generate synthetic PDFs, images, MIME messages, modern Office files and malformed inputs. Compatibility tests use small binary fixtures from Apache Tika, with attribution in [the fixture directory](tests/fixtures/tika/SOURCES.md). Live OCR and Java compatibility tests run when their runtimes are installed.


### Public document corpus

With AIDocPrep running, run `.\.venv\Scripts\python tests/verify_corpus.py --fetch` to download missing public samples, verify their hashes and test the HTTP API. Subsequent runs use the cached files. Use `--non-pdf` for the 48 non-PDF samples. Add `--anonymous` to submit all documents under the same extensionless filename. The live check validates each AI document against the v1 schema and compares its elements with the preview response. Each sample has a content or structure assertion in addition to format, completion and document-order checks. The [corpus manifest](tests/corpus_sources.json) records the source, any transformation and the expected digest.

The corpus spans 49 files across 32 formats, including government documents, a conference deck, technical specifications, public datasets and upstream compatibility fixtures. A LibreOffice Word fixture checks the exact ranges and formatting of review comments. The six image encodings use the same published scan, and the binary Census workbook was exported from the source XLSX with Excel. Keeping the content fixed makes cross-format differences visible.


The initial implementation passed 26 of the 40 document checks. The updated readers passed all 40 with their original filenames. Examples include an exact four-year budget table recovered from both PPT and PPTX, all 41 slides of a FOSDEM talk in source order, and all 22 EPUB spine entries associated with their chapter files. The assertions check specific content and structure in these samples. OCR checks use known phrases from the scanned page.

## License

AIDocPrep is available under the [MIT License](LICENSE). Third-party fixtures retain their upstream terms. See the [Apache Tika fixture notices](tests/fixtures/tika/SOURCES.md) and the [public corpus manifest](tests/corpus_sources.json) for source attribution.
