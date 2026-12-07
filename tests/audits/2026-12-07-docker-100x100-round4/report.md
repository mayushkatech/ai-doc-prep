# Docker parser audit, round four

On 7 December 2026, 100 offline Docker batches processed 100 new files each. The corpus includes 27 filename formats from 26 upstream projects and publishers. Every SHA-256 and source URL was distinct from the earlier audits. The parser returned 9,827 schema-valid exports, and 9,314 files passed their recorded source checks.

| Reviewed outcome | Files |
| --- | ---: |
| Passed source checks | 9,314 |
| Source comparison differs | 53 |
| Partial extraction | 28 |
| Detected format differs | 368 |
| Structure only | 64 |
| Rejected input | 173 |

## Parser gaps

- **XML detected as Markdown.** An independent XML reader parsed 194 documents that the application classified as Markdown. Each contained a Markdown-style heading in the first 8,192 characters, and each export contained zero elements with XML paths. [Conversion.xml](https://raw.githubusercontent.com/dotnet/dotnet-api-docs/ce24e147916d7c9a969c007eed7269aaee10e477/xml/Microsoft.VisualBasic/Conversion.xml)
- **Plain-text fidelity.** The parser selected Markdown for 148 files supplied as TXT. Across those files, 5,953 hash-prefixed source lines became headings and the whitespace-normalized full text differed. This matters when the original punctuation must survive conversion. [regextst.txt](https://raw.githubusercontent.com/unicode-org/icu/503a4bfe7f9160bfd644cb8a77014dac9bfd635f/icu4c/source/test/testdata/regextst.txt)
- **PDF bookmarks.** In 12 PDFs, 511 outline entries pointed to valid destination pages. The exports contained no bookmark or outline field or element type. Page text was scored separately. [rfc9311.pdf](https://www.rfc-editor.org/rfc/rfc9311.pdf)
- **Word bookmarks.** The native documents contained paired bookmark starts and ends. Across 9 DOCX files, 120 nonreserved bookmark names were absent from all exported keys and string values. [OpenDoPE Specification v3 WD 2026 09 18.docx](https://raw.githubusercontent.com/plutext/docx4j/568acb4171238d85e6a3301bdba5efe2be3222df/docs/OpenDoPE%20Specification%20v3%20WD%202026%2009%2018.docx)
- **Excel validation lists.** One workbook defines a cell range with a fixed list of permitted values. Its export contained no corresponding validation or dropdown marker. [stress002.xlsx](https://raw.githubusercontent.com/apache/poi/2e87c6f045a251a5687016b3d1726ff55996195b/test-data/integration/stress002.xlsx)
- **Excel named ranges.** Across 2 workbooks, 594 native range names were absent from every exported key and string value. [stress002.xlsx](https://raw.githubusercontent.com/apache/poi/2e87c6f045a251a5687016b3d1726ff55996195b/test-data/integration/stress002.xlsx)
- **Excel hyperlinks.** Across 2 workbooks, 44 native cell hyperlinks pointed to destinations missing from the structured link fields. [52716.xlsx](https://raw.githubusercontent.com/apache/poi/2e87c6f045a251a5687016b3d1726ff55996195b/test-data/spreadsheet/52716.xlsx)
- **PDF forms.** Across 20 PDFs, field trees contained 5,248 named text or button fields. Their exports contained zero structured form-control elements. [f990--2021.pdf](https://www.irs.gov/pub/irs-prior/f990--2021.pdf)
- **PDF hyperlinks.** Two readers agreed on the number of external page-and-destination pairs in each of 17 PDFs. All 579 pairs lacked a matching structured link target on the exported page. [rfc9317.pdf](https://www.rfc-editor.org/rfc/rfc9317.pdf)
- **Recoverable text in rejected Office files.** The parser rejected 2 files whose main Word body or linked slides contained 5 nonblank native text nodes. This measures recoverable text in the submitted packages. [strict.pptx](https://raw.githubusercontent.com/plutext/docx4j/568acb4171238d85e6a3301bdba5efe2be3222df/docx4j-core-tests/src/test/resources/anon/strict.pptx)

## What the results measure

Rejections include 108 DuckDB test inputs named CSV that the application identified as binary data. These are recorded as unsupported inputs. Their filenames alone do not establish that they contain readable CSV.

The downloader fetched 153,987,998 bytes of selected originals. The three most common formats accounted for 7,753 files. The mix of documentation, datasets and test fixtures affects the pass rate and the reasons for rejection. Schema validation establishes that an export conforms to the application’s JSON schema.

Checks compared full CSV and TSV rows, decoded JSON values and pointers, XML text and attributes, or sampled passages, cell coordinates and per-page words for richer formats. Follow-up checks examined authored bookmarks, navigation destinations, spreadsheet rules and link targets. A content pass describes the assertions recorded for the individual file. Image checks cover frame provenance. OCR transcription accuracy and visual layout were unscored.

The initial pass and each reviewed verdict appear in the ledger. Follow-up runs revisited 244 files for content checks and 628 for package or PDF checks. Changes to verdicts based on a replay required the original response hash. Source comparison flags include reference disagreements and confirmed omissions. The evidence for each confirmed gap appears above.

## Isolation and provenance

The downloader used HTTPS with an allowlist of hosts and named upstream repositories. GitHub URLs include the commit used. A disposable Docker volume held candidate and selected originals. Each batch ran as UID 65534 with loopback-only networking, a read-only root filesystem and corpus, zero effective capabilities, seccomp, no-new-privileges and no Docker socket. Each worker had 1.5 CPUs, 1.5 GiB of memory and a 384 MiB temporary filesystem. The parser received original bytes and filenames through its normal HTTP document endpoint.

## Results by filename format

| Format | Files | Passed source checks | Source comparison differs | Partial extraction | Detected format differs | Structure only | Rejected input |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BMP | 6 | 0 | 0 | 0 | 0 | 2 | 4 |
| CSV | 174 | 42 | 2 | 1 | 21 | 0 | 108 |
| DOC | 15 | 11 | 1 | 2 | 0 | 1 | 0 |
| DOCX | 110 | 67 | 7 | 6 | 0 | 7 | 23 |
| EPUB | 20 | 16 | 0 | 0 | 3 | 0 | 1 |
| GIF | 7 | 0 | 0 | 5 | 0 | 0 | 2 |
| HTML | 124 | 122 | 1 | 0 | 0 | 1 | 0 |
| IPYNB | 42 | 33 | 0 | 8 | 0 | 1 | 0 |
| JPEG | 7 | 0 | 0 | 0 | 0 | 2 | 5 |
| JSON | 1312 | 1311 | 0 | 0 | 0 | 0 | 1 |
| MD | 3312 | 3306 | 0 | 0 | 0 | 6 | 0 |
| MSG | 6 | 4 | 0 | 1 | 0 | 0 | 1 |
| ODP | 1 | 0 | 0 | 1 | 0 | 0 | 0 |
| ODS | 3 | 1 | 0 | 0 | 0 | 1 | 1 |
| ODT | 13 | 11 | 0 | 1 | 0 | 0 | 1 |
| PDF | 52 | 14 | 38 | 0 | 0 | 0 | 0 |
| PNG | 9 | 0 | 0 | 0 | 0 | 0 | 9 |
| PPT | 13 | 9 | 0 | 2 | 0 | 2 | 0 |
| PPTX | 35 | 3 | 0 | 0 | 0 | 30 | 2 |
| RST | 2295 | 2293 | 1 | 0 | 0 | 1 | 0 |
| TIFF | 8 | 0 | 0 | 0 | 0 | 0 | 8 |
| TSV | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| TXT | 175 | 25 | 0 | 0 | 150 | 0 | 0 |
| WEBP | 5 | 0 | 0 | 0 | 0 | 4 | 1 |
| XLS | 18 | 11 | 0 | 1 | 0 | 6 | 0 |
| XLSX | 91 | 83 | 3 | 0 | 0 | 0 | 5 |
| XML | 2146 | 1951 | 0 | 0 | 194 | 0 | 1 |

The ledger contains source links, SHA-256 values, parser results and bounded comparison evidence. The summary includes rejection codes, publisher counts, all batch totals and the ledger checksum. [Per-file results](files.jsonl) · [Machine-readable summary](summary.json)

## Verified cleanup

The disposable volume containing the downloaded originals and unused candidates was removed. The final inventory showed zero containers and zero image tags for this round. The temporary host staging directory was removed. The retained audit files contain results and bounded evidence.
