# Docker parser audit, round seven

On 7 December 2026, 100 offline Docker batches processed 100 new files each. The corpus includes 19 filename formats from 22 upstream projects and publishers. Every SHA-256 and source URL was distinct from the earlier audits. The parser returned 9,911 schema-valid exports, and 7,745 files passed their recorded source checks.

| Reviewed outcome | Files |
| --- | ---: |
| Passed source checks | 7,745 |
| Source comparison differs | 2,082 |
| Partial extraction | 22 |
| Detected format differs | 3 |
| Structure only | 58 |
| Rejected input | 89 |
| Reference inconclusive | 1 |

## Parser gaps

- **Markdown code languages.** Across 2,030 documents, 17,678 fenced blocks had matching code after trimming trailing line breaks. Their exported code elements omitted the source language labels. Pandoc independently read the labels from the originals. [everything-about-arrays.md](https://raw.githubusercontent.com/MicrosoftDocs/PowerShell-Docs/c142a568eefad9841eb4beb39b0265ffff9a182c/reference/docs-conceptual/learn/deep-dives/everything-about-arrays.md)
- **Excel conditional formatting.** The worksheets contained 4 formula-based conditional formatting rules with target ranges. The 2 affected workbook exports had no corresponding rule or conditional-format marker. [tdf167019.xlsx](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sc/qa/unit/data/xlsx/tdf167019.xlsx)
- **Excel row visibility.** The exports included data from 14 explicitly hidden worksheet rows across 4 files. Those exports lacked a field marking the rows as hidden. [autofilter-colors.xlsx](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sc/qa/unit/data/xlsx/autofilter-colors.xlsx)
- **PDF annotation text.** One PDF annotation contained text that was absent from all exported strings after normalizing whitespace and case. [lesson-1.pdf](https://raw.githubusercontent.com/microsoft/ML-For-Beginners/8e5c0dfffdb56181450363f9ccd880bc69737ae8/1-Introduction/1-intro-to-ML/lesson-1.pdf)
- **Word checkbox states.** In 2 files, the Word document body contained 3 checkbox controls with explicit checked or unchecked states. The exports lacked a checkbox, checked-state or form-control marker. [sdt-duplicated-id.docx](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sw/qa/extras/ooxmlexport/data/sdt-duplicated-id.docx)
- **OpenDocument bookmarks.** The exports of 2 files omitted 7 named bookmarks found in the originals. [tdf101856.odt](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sw/qa/extras/odfexport/data/tdf101856.odt)
- **OpenDocument named ranges.** In one spreadsheet, five range names with native cell addresses were absent from the exported keys and strings. [SolverModel.ods](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sc/qa/unit/data/ods/SolverModel.ods)
- **Word bookmarks.** The native documents contained paired bookmark starts and ends. In one DOCX file, two nonreserved bookmark names were absent from all exported keys and string values. [tdf108505.docx](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sw/qa/extras/ooxmlexport/data/tdf108505.docx)
- **Excel named ranges.** In one workbook, a native range name was absent from every exported key and string value. [tdf70455.xlsx](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sc/qa/unit/data/xlsx/tdf70455.xlsx)
- **Excel hyperlinks.** One workbook contained a native cell hyperlink whose destination was missing from the structured link fields. [tdf79972.xlsx](https://raw.githubusercontent.com/LibreOffice/core/3a47cd1083001f4031d953d5f3d123541f7f78ca/sc/qa/unit/data/xlsx/tdf79972.xlsx)
- **PDF forms.** Across 32 PDFs, field trees contained 10,493 named text or button fields. Their exports contained zero structured form-control elements. [f990--2016.pdf](https://www.irs.gov/pub/irs-prior/f990--2016.pdf)
- **PDF hyperlinks.** Two readers agreed on the number of external page-and-destination pairs in each of 2 PDFs. All 45 pairs lacked a matching structured link target on the exported page. [lesson-2.pdf](https://raw.githubusercontent.com/microsoft/ML-For-Beginners/8e5c0dfffdb56181450363f9ccd880bc69737ae8/1-Introduction/2-history-of-ML/lesson-2.pdf)

## What the results measure

Three samples named PDF contained UTF-8 plain text and lacked a PDF signature. The parser detected text, and the full normalized text matched in all three exports. They appear under format differences. A separate strict JSON reader also rejected both inputs the parser reported as damaged JSON.

The downloader fetched 123,050,728 bytes of selected originals. Markdown, JSON and reStructuredText accounted for 9,390 files. The mix of documentation, datasets and test fixtures affects the pass rate and the reasons for rejection. Schema validation establishes that an export conforms to the application’s JSON schema.

Checks compared full CSV rows, decoded JSON values and pointers, notebook cells, and sampled passages, spreadsheet coordinates or PDF words. Follow-up checks examined saved notebook streams and metadata, code-block language labels, bookmarks, spreadsheet rules and link targets. The ledger records the scope for each file. Image checks covered frame references. Visual layout and OCR accuracy were unscored.

The initial pass and each reviewed verdict appear in the ledger. Follow-up runs revisited 177 files for content checks and screened 5,494 for format-specific checks. Another 14 Markdown or reStructuredText files received a code-block and prose check. The reStructuredText parser and that check share the Pandoc reader. Changes to verdicts based on a replay required the original response hash. Source comparison flags include reference disagreements and confirmed omissions. The evidence for each confirmed gap appears above.

Across 211 notebooks, all 472 checked cell IDs and all 300 saved stream outputs matched by the recorded checks. All 23 CSVs passed the row-and-cell comparison. For one legacy presentation, the independent slide reader found no authored text to compare with the OCR result. An additional workbook-package check stopped at a failed ZIP checksum. That workbook already had a partial-extraction verdict.

## Isolation and provenance

The downloader used HTTPS with an allowlist of hosts and named upstream repositories. GitHub URLs include the commit used. A disposable Docker volume held candidate and selected originals. Each batch ran as UID 65534 with loopback-only networking, a read-only root filesystem and corpus, zero effective capabilities, seccomp, no-new-privileges and no Docker socket. Each worker had 1.5 CPUs, 1.5 GiB of memory and a 384 MiB temporary filesystem. The parser received original bytes and filenames through its normal HTTP document endpoint.

## Results by filename format

| Format | Files | Passed source checks | Source comparison differs | Partial extraction | Detected format differs | Structure only | Rejected input | Reference inconclusive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BMP | 6 | 0 | 0 | 0 | 0 | 6 | 0 | 0 |
| CSV | 23 | 23 | 0 | 0 | 0 | 0 | 0 | 0 |
| DOCX | 65 | 36 | 3 | 7 | 0 | 7 | 12 | 0 |
| IPYNB | 211 | 204 | 0 | 6 | 0 | 1 | 0 | 0 |
| JPEG | 16 | 0 | 0 | 0 | 0 | 10 | 6 | 0 |
| JSON | 3870 | 3868 | 0 | 0 | 0 | 0 | 2 | 0 |
| MD | 5021 | 2991 | 2030 | 0 | 0 | 0 | 0 | 0 |
| ODP | 20 | 9 | 0 | 3 | 0 | 4 | 4 | 0 |
| ODS | 25 | 14 | 1 | 0 | 0 | 2 | 8 | 0 |
| ODT | 35 | 11 | 6 | 3 | 0 | 11 | 4 | 0 |
| PDF | 42 | 5 | 34 | 0 | 3 | 0 | 0 | 0 |
| PNG | 7 | 0 | 0 | 0 | 0 | 4 | 3 | 0 |
| PPT | 8 | 5 | 0 | 0 | 0 | 1 | 1 | 1 |
| PPTX | 45 | 15 | 0 | 1 | 0 | 4 | 25 | 0 |
| RST | 499 | 495 | 0 | 0 | 0 | 1 | 3 | 0 |
| RTF | 22 | 13 | 0 | 1 | 0 | 3 | 5 | 0 |
| TXT | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| XLS | 13 | 10 | 0 | 0 | 0 | 3 | 0 | 0 |
| XLSX | 65 | 39 | 8 | 1 | 0 | 1 | 16 | 0 |

The ledger contains source links, SHA-256 values, parser results and bounded comparison evidence. The summary includes rejection codes, publisher counts, all batch totals and the ledger checksum. [Per-file results](files.jsonl) · [Machine-readable summary](summary.json)

## Verified cleanup

The disposable volume holding all 10,241 candidates, including the 10,000 tested files, was removed. The final inventory showed zero round 7 containers and image tags. The temporary host staging directory was removed. The three retained files contain audit results and bounded comparison evidence.
