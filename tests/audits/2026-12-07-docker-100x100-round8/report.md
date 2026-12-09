# Docker parser audit, round eight

Round 8 began on 7 December 2026. Its 100 offline Docker batches processed 100 new files each. The corpus includes 20 filename formats from 22 upstream projects and publishers. Every SHA-256 and source URL was distinct from the earlier audits. The parser returned 9,932 schema-valid exports, and 8,349 files passed their recorded source checks.

| Reviewed outcome | Files |
| --- | ---: |
| Passed source checks | 8,349 |
| Source comparison differs | 1,518 |
| Partial extraction | 14 |
| Detected format differs | 5 |
| Structure only | 46 |
| Rejected input | 68 |

## Parser gaps

- **HTML page titles.** In 492 files, the title in the source HTML head was absent from the exported JSON after normalizing whitespace and case. Body content and headings were checked separately. [breadcrumb-navigation--download.html](https://raw.githubusercontent.com/mdn/css-examples/65b08d2236b304d50d28a807a48c35f6889d902d/css-cookbook/breadcrumb-navigation--download.html)
- **Markdown code languages.** Across 944 documents, 3,691 fenced blocks had matching code after trimming trailing line breaks. Their exported code elements omitted the source language labels. Pandoc independently read the labels from the originals. [index.md](https://raw.githubusercontent.com/mdn/translated-content/9b2be34a931eeb5eeffb05216f95cb851a064c0f/files/ko/web/api/canvas_api/tutorial/applying_styles_and_colors/index.md)
- **Notebook cell tags.** In 2 notebooks, 3 authored tag values were absent from all exported keys and string values for their corresponding cells. [ordinal_regression.ipynb](https://raw.githubusercontent.com/statsmodels/statsmodels/8662f4f756c93df73b366871f876978c678cf10b/examples/notebooks/ordinal_regression.ipynb)
- **Excel conditional formatting.** The worksheets contained 3 formula-based conditional formatting rules with target ranges. The 3 affected workbook exports had no corresponding rule or conditional-format marker. [conditional_fmt_origin.xlsx](https://raw.githubusercontent.com/LibreOffice/core/ee635c00431ee7fe912e2dd5362afd6135a747c8/sc/qa/unit/data/xlsx/conditional_fmt_origin.xlsx)
- **Excel row visibility.** The exports included data from 8 explicitly hidden worksheet rows across 4 files. Those exports lacked a field marking the rows as hidden. [tdf164417.xlsx](https://raw.githubusercontent.com/LibreOffice/core/ee635c00431ee7fe912e2dd5362afd6135a747c8/sc/qa/unit/data/xlsx/tdf164417.xlsx)
- **PDF bookmarks.** In 34 PDFs, 928 outline entries pointed to valid destination pages. The exports contained no bookmark or outline field or element type. Page text was scored separately. [rfc8733.pdf](https://www.rfc-editor.org/rfc/rfc8733.pdf)
- **Word bookmarks.** The native documents contained paired bookmark starts and ends. In one Word document, three nonreserved bookmark names were absent from all exported keys and string values. [tdf108493.docx](https://raw.githubusercontent.com/LibreOffice/core/ee635c00431ee7fe912e2dd5362afd6135a747c8/sw/qa/extras/ooxmlexport/data/tdf108493.docx)
- **Excel validation lists.** One workbook export omitted validation markers for three literal list rules. [tdf160371.xlsx](https://raw.githubusercontent.com/LibreOffice/core/ee635c00431ee7fe912e2dd5362afd6135a747c8/sc/qa/unit/data/xlsx/tdf160371.xlsx)
- **Excel named ranges.** Across 2 workbooks, 27 native range names were absent from every exported key and string value. [totalsRowShown.xlsx](https://raw.githubusercontent.com/LibreOffice/core/ee635c00431ee7fe912e2dd5362afd6135a747c8/sc/qa/unit/data/xlsx/totalsRowShown.xlsx)
- **Excel hyperlinks.** One workbook contained a native hyperlink whose destination was absent from the structured link fields. [hyperlink_formula.xlsx](https://raw.githubusercontent.com/LibreOffice/core/ee635c00431ee7fe912e2dd5362afd6135a747c8/sc/qa/unit/data/xlsx/hyperlink_formula.xlsx)
- **PDF forms.** Across 25 PDFs, field trees contained 7,599 named text or button fields. Their exports contained zero structured form-control elements. [f990--2012.pdf](https://www.irs.gov/pub/irs-prior/f990--2012.pdf)
- **PDF hyperlinks.** Two readers agreed on the number of external page-and-destination pairs in each of 41 PDFs. All 1,244 pairs lacked a matching structured link target on the exported page. [superconductivity.pdf](https://raw.githubusercontent.com/GoogleCloudPlatform/python-docs-samples/9680e9f000ce18fb1761c4bf005444a2c2d0a126/documentai/snippets/resources/superconductivity.pdf)

## What the results measure

The downloader fetched 93,689,601 bytes of selected originals. Markdown, JSON and reStructuredText accounted for 7,666 files. The mix of documentation, datasets and test fixtures affects the pass rate and the reasons for rejection. Schema validation establishes that an export conforms to the application’s JSON schema.

Checks compared full CSV rows, decoded JSON values and pointers, and sampled passages, cell coordinates and per-page words for richer formats. Follow-up checks examined HTML titles, notebook metadata and stream outputs, code-block language labels, bookmarks, navigation destinations, spreadsheet rules and link targets. A content pass describes the assertions recorded for the individual file. Visual layout and OCR accuracy were outside the checks.

The initial pass and each reviewed verdict appear in the ledger. Follow-up runs revisited 1,474 files for content checks and 3,933 for format-specific checks. Three additional files received a code-block and prose check. A separate review compared HTML page titles and verified 96 sampled cells from an OpenDocument spreadsheet whose XML exceeded the size limit of the first reference reader. Changes to verdicts based on a replay required the original response hash. Source comparison flags include reference disagreements and confirmed omissions. The evidence for each confirmed gap appears above.

Of 1,355 CSV files, 1,354 passed the row-and-cell checks. The parser detected the remaining CSV as plain text. The added HTML page-title check affects comparisons with earlier pass rates.

## Isolation and provenance

The downloader used HTTPS with an allowlist of hosts and named upstream repositories. GitHub URLs include the commit used. A disposable Docker volume held candidate and selected originals. Each batch ran as UID 65534 with loopback-only networking, a read-only root filesystem and corpus, zero effective capabilities, seccomp, no-new-privileges and no Docker socket. Each worker had 1.5 CPUs, 1.5 GiB of memory and a 384 MiB temporary filesystem. The parser received original bytes and filenames through its normal HTTP document endpoint.

## Results by filename format

| Format | Files | Passed source checks | Source comparison differs | Partial extraction | Detected format differs | Structure only | Rejected input |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BMP | 8 | 0 | 0 | 0 | 0 | 8 | 0 |
| CSV | 1355 | 1354 | 0 | 0 | 1 | 0 | 0 |
| DOC | 12 | 8 | 1 | 2 | 0 | 1 | 0 |
| DOCX | 65 | 45 | 1 | 10 | 0 | 3 | 6 |
| HTML | 529 | 27 | 492 | 0 | 0 | 1 | 9 |
| IPYNB | 74 | 72 | 2 | 0 | 0 | 0 | 0 |
| JPEG | 8 | 0 | 0 | 0 | 0 | 8 | 0 |
| JSON | 3070 | 3070 | 0 | 0 | 0 | 0 | 0 |
| MD | 3070 | 2119 | 944 | 0 | 4 | 3 | 0 |
| ODP | 20 | 9 | 0 | 0 | 0 | 0 | 11 |
| ODS | 25 | 22 | 0 | 0 | 0 | 2 | 1 |
| ODT | 8 | 3 | 1 | 0 | 0 | 2 | 2 |
| PDF | 71 | 4 | 66 | 0 | 0 | 0 | 1 |
| PNG | 12 | 0 | 0 | 0 | 0 | 3 | 9 |
| PPT | 5 | 4 | 0 | 0 | 0 | 0 | 1 |
| PPTX | 45 | 24 | 0 | 1 | 0 | 10 | 10 |
| RST | 1526 | 1526 | 0 | 0 | 0 | 0 | 0 |
| RTF | 22 | 10 | 0 | 1 | 0 | 4 | 7 |
| XLS | 10 | 9 | 0 | 0 | 0 | 1 | 0 |
| XLSX | 65 | 43 | 11 | 0 | 0 | 0 | 11 |

The ledger contains source links, SHA-256 values, parser results and bounded comparison evidence. The summary includes rejection codes, publisher counts, all batch totals and the ledger checksum. [Per-file results](files.jsonl) · [Machine-readable summary](summary.json)

## Verified cleanup

Cleanup was verified on 8 December 2026. The disposable Docker volume holding all 11,825 candidates was removed. No round 8 containers, image tags or temporary host staging directory remained. The retained files contain audit results and bounded comparison evidence.
