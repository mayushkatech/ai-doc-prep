# Docker parser audit, round five

On 7 December 2026, 100 offline Docker batches processed 100 new files each. The corpus includes 23 filename formats from 24 upstream projects and publishers. Every SHA-256 and source URL was distinct from the earlier audits. The parser returned 9,729 schema-valid exports, and 9,325 files passed their recorded source checks.

| Reviewed outcome | Files |
| --- | ---: |
| Passed source checks | 9,325 |
| Source comparison differs | 48 |
| Partial extraction | 18 |
| Detected format differs | 264 |
| Structure only | 73 |
| Rejected input | 271 |
| Reference inconclusive | 1 |

## Parser gaps

- **XML detected as Markdown.** An independent XML reader parsed 246 documents that the application classified as Markdown. Each contained a Markdown-style heading in the first 8,192 characters, and each export contained zero elements with XML paths. [IndentedTextWriter.xml](https://raw.githubusercontent.com/dotnet/dotnet-api-docs/ce24e147916d7c9a969c007eed7269aaee10e477/xml/System.CodeDom.Compiler/IndentedTextWriter.xml)
- **Excel row visibility.** The exports included data from 11 explicitly hidden worksheet rows across 2 files. Those exports lacked a field marking the rows as hidden. [tdf145057.xlsx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sc/qa/unit/data/xlsx/tdf145057.xlsx)
- **Plain-text fidelity.** The parser selected Markdown for 15 files supplied as TXT. Across those files, 44 hash-prefixed source lines became headings and the whitespace-normalized full text differed. This matters when the original punctuation must survive conversion. [CMakeLists.txt](https://raw.githubusercontent.com/tensorflow/examples/7bb89121bc0375c048e8c186d0a0805595c67c3c/lite/examples/native_api/android_play_services/cc_api/app/src/main/cpp/CMakeLists.txt)
- **PDF bookmarks.** In 9 PDFs, 227 outline entries pointed to valid destination pages. The exports contained no bookmark or outline field or element type. Page text was scored separately. [rfc9115.pdf](https://www.rfc-editor.org/rfc/rfc9115.pdf)
- **Word bookmarks.** The native documents contained paired bookmark starts and ends. Across 4 DOCX files, 12 nonreserved bookmark names were absent from all exported keys and string values. [lvlPicBulletId.docx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sw/qa/extras/ooxmlexport/data/lvlPicBulletId.docx)
- **Excel named ranges.** Across 3 workbooks, 24 native range names were absent from every exported key and string value. [orderOfCNumFmtElements.xlsx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sc/qa/unit/data/xlsx/orderOfCNumFmtElements.xlsx)
- **Excel hyperlinks.** In one workbook, 10 native cell hyperlinks pointed to destinations missing from the structured link fields. [tdf171828_fail_to_import_file.xlsx](https://raw.githubusercontent.com/LibreOffice/core/f964418d5d0ac0147b70d2d4d0de16c9b760a307/sc/qa/unit/data/xlsx/tdf171828_fail_to_import_file.xlsx)
- **PDF forms.** Across 20 PDFs, field trees contained 5,102 named text or button fields. Their exports contained zero structured form-control elements. [f990--2020.pdf](https://www.irs.gov/pub/irs-prior/f990--2020.pdf)
- **PDF hyperlinks.** Two readers agreed on the number of external page-and-destination pairs in each of 17 PDFs. All 615 pairs lacked a matching structured link target on the exported page. [rfc9113.pdf](https://www.rfc-editor.org/rfc/rfc9113.pdf)
- **XML entity declarations.** The parser reported 164 KDE syntax definitions as damaged with `EntitiesForbidden`. A second XML reader accepted all 164 as well-formed with entity resolution and network access disabled. Each file declared internal entities. The rejection message obscures the reason these files are unsupported. [context.xml](https://raw.githubusercontent.com/KDE/syntax-highlighting/7b9614cd4604e74eebd98f121d3d0df6577d3e68/data/syntax/context.xml)

## What the results measure

The downloader fetched 150,992,319 bytes of selected originals. The three most common formats accounted for 8,468 files. The mix of documentation, datasets and test fixtures affects the pass rate and the reasons for rejection. Schema validation establishes that an export conforms to the application’s JSON schema.

Checks compared decoded JSON values and pointers, XML text and attributes, and sampled passages, cell coordinates or per-page words for richer formats. Follow-up checks examined hidden rows, named bookmarks, checkboxes, navigation destinations and link targets. A content pass describes the assertions recorded for the individual file. Image checks cover frame provenance. OCR transcription accuracy and visual layout were unscored.

The initial pass and each reviewed verdict appear in the ledger. Follow-up runs revisited 2,367 files for content checks and 520 for package or PDF checks. An independent reader also checked 164 rejected XML files. Changes to verdicts based on a replay required the original response hash. Source comparison flags include reference disagreements and confirmed omissions. The evidence for each confirmed gap appears above.

## Isolation and provenance

The downloader used HTTPS with an allowlist of hosts and named upstream repositories. GitHub URLs include the commit used. A disposable Docker volume held candidate and selected originals. Each batch ran as UID 65534 with loopback-only networking, a read-only root filesystem and corpus, zero effective capabilities, seccomp, no-new-privileges and no Docker socket. Each worker had 1.5 CPUs, 1.5 GiB of memory and a 384 MiB temporary filesystem. The parser received original bytes and filenames through its normal HTTP document endpoint.

## Results by filename format

| Format | Files | Passed source checks | Source comparison differs | Partial extraction | Detected format differs | Structure only | Rejected input | Reference inconclusive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BMP | 6 | 0 | 0 | 0 | 0 | 3 | 3 | 0 |
| DOC | 16 | 11 | 2 | 1 | 1 | 1 | 0 | 0 |
| DOCX | 67 | 42 | 3 | 8 | 0 | 4 | 10 | 0 |
| GIF | 7 | 0 | 0 | 0 | 0 | 3 | 4 | 0 |
| HTML | 47 | 39 | 0 | 0 | 0 | 0 | 8 | 0 |
| IPYNB | 90 | 87 | 0 | 2 | 0 | 1 | 0 | 0 |
| JPEG | 12 | 0 | 0 | 0 | 0 | 7 | 5 | 0 |
| JSON | 2929 | 2926 | 0 | 0 | 0 | 0 | 3 | 0 |
| MD | 3260 | 3259 | 1 | 0 | 0 | 0 | 0 | 0 |
| ODP | 20 | 8 | 0 | 3 | 0 | 0 | 9 | 0 |
| ODS | 25 | 17 | 1 | 0 | 0 | 2 | 5 | 0 |
| ODT | 35 | 20 | 0 | 1 | 0 | 7 | 7 | 0 |
| PDF | 35 | 0 | 35 | 0 | 0 | 0 | 0 | 0 |
| PNG | 19 | 0 | 0 | 0 | 0 | 8 | 11 | 0 |
| PPT | 18 | 8 | 0 | 1 | 0 | 5 | 3 | 1 |
| PPTX | 45 | 18 | 0 | 0 | 0 | 10 | 17 | 0 |
| RST | 2279 | 2272 | 1 | 0 | 0 | 5 | 1 | 0 |
| RTF | 22 | 11 | 0 | 0 | 0 | 8 | 3 | 0 |
| TIFF | 13 | 0 | 0 | 1 | 0 | 6 | 6 | 0 |
| TXT | 59 | 44 | 0 | 0 | 15 | 0 | 0 | 0 |
| XLS | 10 | 4 | 0 | 1 | 1 | 3 | 1 | 0 |
| XLSX | 65 | 48 | 5 | 0 | 1 | 0 | 11 | 0 |
| XML | 921 | 511 | 0 | 0 | 246 | 0 | 164 | 0 |

The ledger contains source links, SHA-256 values, parser results and bounded comparison evidence. The summary includes rejection codes, publisher counts, all batch totals and the ledger checksum. [Per-file results](files.jsonl) · [Machine-readable summary](summary.json)

## Verified cleanup

The disposable volume containing the downloaded originals and unused candidates was removed. The final inventory showed zero containers and zero image tags for this round. The temporary host staging directory was removed. The retained audit files contain results and bounded evidence.
