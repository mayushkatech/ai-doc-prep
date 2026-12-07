# Docker parser audit, round six

On 7 December 2026, 100 offline Docker batches processed 100 new files each. The corpus includes 17 filename formats from 18 upstream projects and publishers. Every SHA-256 and source URL was distinct from the earlier audits. The parser returned 9,912 schema-valid exports, and 8,765 files passed their recorded source checks.

| Reviewed outcome | Files |
| --- | ---: |
| Passed source checks | 8,765 |
| Source comparison differs | 1,089 |
| Partial extraction | 8 |
| Detected format differs | 4 |
| Structure only | 46 |
| Rejected input | 88 |

## Parser gaps

- **Markdown code languages.** Across 937 documents, 3,978 fenced blocks had matching source and exported code after trimming trailing line breaks. The corresponding code elements omitted the source language labels. Pandoc independently read the labels from the originals. [basic-stateful-set.md](https://raw.githubusercontent.com/kubernetes/website/1a529eb007f229af0261883815156abdab496655/content/en/docs/tutorials/stateful-application/basic-stateful-set.md)
- **Excel conditional formatting.** The worksheets contained 40 formula-based conditional formatting rules with target ranges. The 8 affected workbook exports had no corresponding rule or conditional-format marker. [formats.xlsx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sc/qa/unit/data/xlsx/formats.xlsx)
- **Excel row visibility.** The exports included data from 43 explicitly hidden worksheet rows across 5 files. Those exports lacked a field marking the rows as hidden. [cool14390_chart_external_ref.xlsx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sc/qa/unit/data/xlsx/cool14390_chart_external_ref.xlsx)
- **OpenDocument bookmarks.** The exports of 26 files omitted 1,031 named bookmarks found in the originals. [OpenDocument-v1.4-csd01-part1-introduction.odt](https://raw.githubusercontent.com/oasis-tcs/odf-tc/16a59d945875bd74834e82e166bebded316478da/docs/odf1.4/csd01/part1-introduction/OpenDocument-v1.4-csd01-part1-introduction.odt)
- **OpenDocument named ranges.** Across 8 files, 13 range names with native cell addresses were absent from the exported keys and strings. [tdf156815.ods](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sc/qa/unit/data/ods/tdf156815.ods)
- **Plain-text fidelity.** The parser read one TXT file as Markdown. It turned 22 hash-prefixed lines into headings, changing the punctuation in the extracted text. [rllicense.txt](https://raw.githubusercontent.com/docutils/docutils/1373d3861c8376a0ef29fa3c1758de3b72e66eb7/sandbox/dreamcatcher/rlpdf/rllicense.txt)
- **PDF bookmarks.** In 26 PDFs, 692 outline entries pointed to valid destination pages. The exports contained no bookmark or outline field or element type. Page text was scored separately. [rfc8811.pdf](https://www.rfc-editor.org/rfc/rfc8811.pdf)
- **Word bookmarks.** The native documents contained paired bookmark starts and ends. Across 2 DOCX files, 3 nonreserved bookmark names were absent from all exported keys and string values. [fdo76163.docx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sw/qa/extras/ooxmlexport/data/fdo76163.docx)
- **PowerPoint slide visibility.** In 2 presentations, the export included elements from 2 slides marked hidden by the original presentation. Their output elements lacked a slide visibility marker. [hidden.pptx](https://raw.githubusercontent.com/jgm/pandoc/5a8411a8c8103d96a15992e7cacb5e23306c01e9/test/pptx-reader/hidden.pptx)
- **Excel named ranges.** One workbook contained a native range name that was absent from every exported key and string value. [tdf130959.xlsx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sc/qa/unit/data/xlsx/tdf130959.xlsx)
- **PDF forms.** Across 28 PDFs, field trees contained 8,032 named text or button fields. Their exports contained zero structured form-control elements. [f990--2022.pdf](https://www.irs.gov/pub/irs-prior/f990--2022.pdf)
- **PDF hyperlinks.** Two readers agreed on the number of external page-and-destination pairs in each of 42 PDFs. All 1,418 pairs lacked a matching structured link target on the exported page. [rfc8829.pdf](https://www.rfc-editor.org/rfc/rfc8829.pdf)
- **Recoverable text in rejected Office files.** The parser rejected one presentation whose linked slides contained a nonblank native text node. [tdf129372.pptx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sd/qa/unit/data/pptx/tdf129372.pptx)

## What the results measure

The downloader fetched 79,267,280 bytes of selected originals. Markdown, JSON and reStructuredText accounted for 9,100 files. All 92 CSV files passed the full row-and-cell comparison. The mix of documentation, datasets and test fixtures affects the pass rate and the reasons for rejection. Schema validation establishes that an export conforms to the application’s JSON schema.

Checks compared full CSV rows, decoded JSON values and pointers, XML text and attributes, or sampled passages, cell coordinates and per-page words for richer formats. Follow-up checks examined code-block language labels, bookmarks, navigation destinations, spreadsheet rules and link targets. A content pass describes the assertions recorded for the individual file. Visual layout and OCR accuracy were outside the checks.

The initial pass and each reviewed verdict appear in the ledger. Follow-up runs revisited 2,272 files for content checks and 3,880 for format-specific checks. A further check compared code blocks and simple prose in 142 Markdown and reStructuredText files. For reStructuredText, the application and that check share the Pandoc reader. Changes to verdicts based on a replay required the original response hash. Fourteen PDF replays returned a different hash, so those replays did not establish further omissions. Source comparison flags include reference disagreements and confirmed omissions. The evidence for each confirmed gap appears above.

A code-language comparison was added this round. Its results and the format mix affect comparisons with earlier pass rates.

## Isolation and provenance

The downloader used HTTPS with an allowlist of hosts and named upstream repositories. GitHub URLs include the commit used. A disposable Docker volume held candidate and selected originals. Each batch ran as UID 65534 with loopback-only networking, a read-only root filesystem and corpus, zero effective capabilities, seccomp, no-new-privileges and no Docker socket. Each worker had 1.5 CPUs, 1.5 GiB of memory and a 384 MiB temporary filesystem. The parser received original bytes and filenames through its normal HTTP document endpoint.

## Results by filename format

| Format | Files | Passed source checks | Source comparison differs | Partial extraction | Detected format differs | Structure only | Rejected input |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CSV | 92 | 92 | 0 | 0 | 0 | 0 | 0 |
| DOCX | 68 | 45 | 2 | 1 | 0 | 7 | 13 |
| HTML | 9 | 9 | 0 | 0 | 0 | 0 | 0 |
| JSON | 3034 | 3033 | 0 | 0 | 0 | 0 | 1 |
| MD | 3451 | 2491 | 958 | 0 | 0 | 2 | 0 |
| ODP | 23 | 11 | 0 | 2 | 0 | 1 | 9 |
| ODS | 52 | 40 | 8 | 0 | 0 | 2 | 2 |
| ODT | 106 | 65 | 30 | 0 | 0 | 4 | 7 |
| PDF | 68 | 0 | 68 | 0 | 0 | 0 | 0 |
| PPT | 8 | 4 | 0 | 0 | 0 | 2 | 2 |
| PPTX | 77 | 48 | 3 | 3 | 0 | 3 | 20 |
| RST | 2615 | 2573 | 7 | 0 | 0 | 22 | 13 |
| RTF | 22 | 12 | 0 | 2 | 0 | 2 | 6 |
| TXT | 100 | 95 | 0 | 0 | 4 | 0 | 1 |
| XLS | 10 | 9 | 0 | 0 | 0 | 1 | 0 |
| XLSX | 65 | 38 | 13 | 0 | 0 | 0 | 14 |
| XML | 200 | 200 | 0 | 0 | 0 | 0 | 0 |

The ledger contains source links, SHA-256 values, parser results and bounded comparison evidence. The summary includes rejection codes, publisher counts, all batch totals and the ledger checksum. [Per-file results](files.jsonl) · [Machine-readable summary](summary.json)

## Verified cleanup

The disposable volume holding all 12,569 downloaded candidates was removed. The final inventory showed zero round 6 containers and image tags. The temporary host staging directory was removed. The three retained files contain audit results and bounded comparison evidence.
