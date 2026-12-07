# Docker parser audit, round three

On 7 December 2026, 100 offline Docker batches each processed 100 new files. The inputs span 22 filename formats from 24 upstream projects and publishers. All 10,000 input hashes were distinct from the 20,154 earlier hashes. The application returned 9,782 schema-valid exports.

| Reviewed outcome | Files | What was measured |
| --- | ---: | --- |
| Passed source checks | 9,611 | Complete exports that matched the source checks performed for those files. |
| Source comparison differs | 49 | At least one content or structure assertion differs. The per-file examples identify the comparison. |
| Partial extraction | 22 | The application exported readable content and reported an omission or fallback. |
| Detected format differs | 29 | The detected content type differs from the filename format. Some source filenames are misleading. |
| Structure only | 69 | The output received structural checks. Content fidelity remains unscored. |
| Rejected input | 218 | The application returned HTTP 422 and a reason code. |
| Reference inconclusive | 2 | The reference reader could not establish whether the output preserves the source. |

## Parser gaps

- **Strict Open XML PowerPoint.** The parser rejected all 60 presentations that used the Strict PresentationML namespace. In 45 of them, the verifier followed the presentation relationships and read nonblank native slide text. Full package conformity was outside the scope of the check. [\[HC\]gridSpacing-GidSpacing-cy-0.pptx](https://raw.githubusercontent.com/dotnet/Open-XML-SDK/431ab05cf160248cc3885a4a766026d4f8243792/test/DocumentFormat.OpenXml.Tests.Assets/assets/TestDataStorage/O14ISOStrict/PowerPoint/%5BHC%5DgridSpacing-GidSpacing-cy-0.pptx)
- **PDF hyperlinks.** Two readers counted the same number of distinct external page-and-destination pairs in each of 15 PDFs. Across these files, 0 of 376 pairs appeared as structured link targets on the corresponding output page. A printed URL can still appear in ordinary text. [rfc9552.pdf](https://www.rfc-editor.org/rfc/rfc9552.pdf)
- **PDF forms.** 25 PDFs contained 5,173 named text or button fields. Their exports contained 0 structured form-control elements. [f990pf.pdf](https://www.irs.gov/pub/irs-pdf/f990pf.pdf)
- **Excel named ranges.** The source workbook defines the name `defindedName` for `Sheet1!$A$17`. The exported elements omit that name. [SharedWorkbook.xlsx](https://raw.githubusercontent.com/dotnet/Open-XML-SDK/431ab05cf160248cc3885a4a766026d4f8243792/test/DocumentFormat.OpenXml.Tests.Assets/assets/TestDataStorage/v2FxTestFiles/asSources/spreadsheet/SharedWorkbook.xlsx)
- **Excel cell hyperlinks.** Across 5 workbooks, 7 native worksheet hyperlinks referenced external destinations that were absent from the export’s structured link fields. The ledger includes example worksheet paths and cell addresses. [chart_bar11.xlsx](https://raw.githubusercontent.com/jmcnamara/XlsxWriter/cebaa71a0aacb6dd756a35ff4686d298ac4f49c8/xlsxwriter/test/comparison/xlsx_files/chart_bar11.xlsx)

## Verification and coverage

Each upload used the original filename and bytes through the application’s HTTP document endpoint. The ledger records the URL, publisher, SHA-256, HTTP result, format, parser status, checks, and bounded diagnostic excerpts when available. It retains the initial verdict and the reviewed verdict for each file.

CSV and TSV checks compare all rows and fields. JSON checks compare decoded values and pointers. XML checks compare attributed nodes and nonblank text in order. Rich-document comparisons sample source passages, headings, cell coordinates and per-page words. Image checks cover frame provenance. OCR transcription accuracy and visual fidelity remain unscored. Some reference checks share libraries with the parser.

The three most common formats account for 6,136 files. The distribution reflects the selected documentation, data and fixtures. The pass rate applies to this corpus. Among the 218 rejected inputs, the application classified 145 as having no readable content, 72 as damaged and one as unsupported. These are parser-reported reasons.

Follow-up checks revisited 520 files for limitations in the original comparison, including missing reference samples. A second set of 265 checks examined workbook-defined names or compared PDF link counts with Poppler. Changes to content verdicts required an identical response hash.

## Docker isolation

A separate non-root downloader retrieved publisher files over allowlisted HTTPS connections into a dedicated Docker volume. GitHub source URLs record the upstream commit. The workers verified every input hash and ran the parser with networking disabled, read-only root and input mounts, no effective capabilities, seccomp, and no-new-privileges. Each worker had 1.5 CPUs, 1.5 GiB memory, a 128-process limit and a 384 MiB temporary filesystem. There were no host-directory mounts.

## Results by filename format

| Format | Files | Passed source checks | Source comparison differs | Partial extraction | Detected format differs | Structure only | Rejected input | Reference inconclusive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CSV | 100 | 100 | 0 | 0 | 0 | 0 | 0 | 0 |
| DOC | 31 | 22 | 1 | 3 | 0 | 1 | 2 | 2 |
| DOCX | 87 | 41 | 0 | 2 | 0 | 13 | 31 | 0 |
| HTML | 850 | 807 | 2 | 0 | 0 | 0 | 41 | 0 |
| IPYNB | 46 | 46 | 0 | 0 | 0 | 0 | 0 | 0 |
| JPEG | 7 | 0 | 0 | 0 | 0 | 1 | 6 | 0 |
| JSON | 2046 | 2046 | 0 | 0 | 0 | 0 | 0 | 0 |
| MD | 2045 | 2045 | 0 | 0 | 0 | 0 | 0 | 0 |
| MSG | 15 | 13 | 0 | 2 | 0 | 0 | 0 | 0 |
| PDF | 51 | 8 | 40 | 0 | 3 | 0 | 0 | 0 |
| PNG | 15 | 0 | 0 | 0 | 0 | 6 | 9 | 0 |
| PPT | 12 | 6 | 0 | 3 | 0 | 1 | 2 | 0 |
| PPTX | 121 | 43 | 1 | 4 | 0 | 5 | 68 | 0 |
| RST | 531 | 499 | 0 | 0 | 0 | 27 | 5 | 0 |
| RTF | 10 | 6 | 0 | 0 | 0 | 1 | 3 | 0 |
| TIFF | 8 | 0 | 0 | 0 | 0 | 3 | 5 | 0 |
| TSV | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| TXT | 2045 | 2026 | 0 | 0 | 19 | 0 | 0 | 0 |
| XLS | 15 | 13 | 0 | 0 | 0 | 2 | 0 | 0 |
| XLSX | 180 | 131 | 5 | 7 | 0 | 7 | 30 | 0 |
| XML | 1774 | 1753 | 0 | 0 | 7 | 0 | 14 | 0 |
| ZIP | 5 | 0 | 0 | 1 | 0 | 2 | 2 | 0 |

The per-file results include source links. The summary includes the ledger checksum and all 100 batch totals. [Per-file results](files.jsonl) · [Machine-readable summary](summary.json)

## Verified cleanup

Docker removed the dedicated volume containing the selected originals and unused candidates. The final inventory showed zero containers and zero image tags for this round. The host staging directory was removed. The three retained audit files contain results and bounded evidence.
