# Docker parser audit, round two

On 7 December 2026, 100 isolated batches processed 100 files each. All 10,000 input hashes were new across the three earlier audits. The sample includes 34 filename formats from 25 upstream projects and publishers. The application returned 9,811 schema-valid exports. 9,455 files passed the source checks performed for them.

| Reviewed outcome | Files | Interpretation |
| --- | ---: | --- |
| Passed source checks | 9,455 | The complete export passed the content assertions recorded for the file. |
| Structure only | 197 | The export passed structural validation. Content fidelity is unscored. |
| Source comparison differs | 68 | At least one content or heading-role comparison remains flagged. |
| Detected format differs | 36 | The parser detected a different format from the filename extension. Some source names are misleading. |
| Partial extraction | 53 | The parser exported readable content and reported an omission or fallback. |
| Rejected input | 189 | The endpoint returned HTTP 422. The ledger records the reason. |
| Reference inconclusive | 2 | The reference comparison could not establish whether the export preserves the source content. |

## Confirmed gaps

- **Fillable PDFs.** Across 25 IRS forms, the PDF field trees contained 2,543 named text or button fields. The exports contained 0 structured form controls. Form 4562 alone had 277 native fields. Printed labels may still appear as ordinary text. [IRS Form 4562](https://www.irs.gov/pub/irs-pdf/f4562.pdf)
- **WordPerfect 4.2.** The parser identified the format of a preservation sample supplied with a .doc extension, then rejected it for lack of a reader. On the same bytes, libwpd’s wpd2text decoded 72 words. [Open Preservation Foundation sample](https://raw.githubusercontent.com/openpreserve/format-corpus/366f068cec399d0cdfd61fa473de3ab6dc858098/office/wordprocessing/WordPerfect42/testWordPerfect_42.doc)
- **Excel chart sheets.** Two workbooks contain a native chart sheet and a separate chart part. Both exports were partial, and the parser warned that it stopped on the chart tab. [Apache POI chart sheet](https://raw.githubusercontent.com/apache/poi/2e87c6f045a251a5687016b3d1726ff55996195b/test-data/spreadsheet/chart_sheet.xlsx) · [Second workbook](https://raw.githubusercontent.com/apache/poi/2e87c6f045a251a5687016b3d1726ff55996195b/test-data/spreadsheet/47813.xlsx)
- **Nested HTML headings.** In a W3C disclosure-card example, the parser retained the article title inside a list item and lost its heading role. The same pattern appeared for two headings inside table cells in a separate HTML file. [W3C disclosure card](https://raw.githubusercontent.com/w3c/aria-practices/f14b2490a6728cda85fd7feafbd148b3c3eaf038/content/patterns/disclosure/examples/disclosure-card.html) · [Table example](https://raw.githubusercontent.com/w3c/xslt30-test/fddf1cf920087e791f13315d68dfbe874d97dc56/tests/attr/validation/validation-0202-out/I15.html)
- **Word vector graphics.** The parser reported an image loader failure in a partial DOCX export. The source relationship resolves to an embedded 82,876-byte EMF drawing. [Pandoc DOCX sample](https://raw.githubusercontent.com/jgm/pandoc/5a8411a8c8103d96a15992e7cacb5e23306c01e9/test/docx/image_with_textbox_caption.docx)

## Coverage and interpretation

The source files totalled 135,305,118 bytes. Markdown, XML and JSON account for 5,693 files. JSON Lines and Org have one each. The sample is weighted toward developer documentation, test fixtures and datasets. Its pass rate measures this corpus.

The verifier compared CSV and TSV rows, nested JSON values and pointers, and XML text nodes and attributes. Other formats used selected evidence such as headings, page words, cell coordinates or slide text. Some references share reader libraries with the application. Image checks covered frame provenance. OCR transcription accuracy, visual layout and complete Office rendering were outside the measured scope.

The parser rejected 120 files as having no readable content, 63 as damaged, four as encrypted and two as unsupported. The upstream collections include empty, protected and deliberately malformed examples. Each comparison flag is a review candidate. Only the findings above have the additional evidence described there.

## Follow-up verification

The initial pass returned 9,116 source-check passes. A second pass revisited 497 files, including Markdown, HTML and spreadsheets that initially had only structural checks. Follow-up verdicts for those exports required an identical response hash. The checks used slide text from numbered PowerPoint slides and the declared Outlook code page and body format. Two slide decks yielded no eligible authored text and remain inconclusive.

Three additional comparisons checked a Markdown list item, a BigTIFF frame and a legacy Word document. One PowerPoint file exceeded the first 65-second request timeout and passed 75 source checks on a separate run in 59.1 seconds. The ledger retains the initial verdict as well as the reviewed outcome. [Retried slide deck](https://raw.githubusercontent.com/apache/poi/2e87c6f045a251a5687016b3d1726ff55996195b/test-data/slideshow/keyframes.pptx)

## Docker isolation

A dedicated container downloaded from allowlisted HTTPS hosts into a disposable Docker volume. Every batch verified its input hashes and ran the application over container loopback as UID 65534. Workers checked that the root and corpus were read-only, loopback was the only interface, effective capabilities were zero, seccomp and no-new-privileges were active, and the Docker socket was absent. The worker had a 384 MiB temporary filesystem, 1.5 CPUs, 1.5 GiB of memory and a 128-process limit. Downloaded originals stayed in Docker-managed storage.

## Results by filename format

| Format | Files | Passed | Structure only | Source differs | Format differs | Partial | Rejected | Inconclusive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BMP | 7 | 0 | 3 | 0 | 0 | 0 | 4 | 0 |
| CSV | 974 | 970 | 0 | 0 | 4 | 0 | 0 | 0 |
| DOC | 21 | 13 | 2 | 0 | 2 | 1 | 3 | 0 |
| DOCX | 200 | 155 | 11 | 0 | 0 | 22 | 12 | 0 |
| EML | 7 | 4 | 1 | 0 | 0 | 2 | 0 | 0 |
| EPUB | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| GIF | 7 | 0 | 2 | 0 | 0 | 1 | 4 | 0 |
| HEIC | 7 | 0 | 0 | 0 | 0 | 0 | 7 | 0 |
| HTML | 971 | 920 | 16 | 32 | 0 | 0 | 3 | 0 |
| IPYNB | 171 | 162 | 5 | 0 | 0 | 4 | 0 | 0 |
| JPEG | 11 | 0 | 6 | 0 | 0 | 0 | 5 | 0 |
| JSON | 1832 | 1830 | 0 | 0 | 0 | 0 | 2 | 0 |
| JSONL | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| MD | 1931 | 1883 | 47 | 0 | 1 | 0 | 0 | 0 |
| MSG | 22 | 20 | 0 | 0 | 0 | 0 | 2 | 0 |
| ODP | 2 | 1 | 0 | 0 | 0 | 0 | 1 | 0 |
| ODS | 3 | 2 | 0 | 0 | 0 | 0 | 1 | 0 |
| ODT | 46 | 40 | 2 | 1 | 1 | 1 | 1 | 0 |
| ORG | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| PDF | 90 | 54 | 0 | 32 | 1 | 0 | 3 | 0 |
| PNG | 12 | 0 | 7 | 0 | 0 | 0 | 5 | 0 |
| PPT | 20 | 10 | 0 | 0 | 0 | 5 | 3 | 2 |
| PPTX | 73 | 42 | 9 | 0 | 0 | 10 | 12 | 0 |
| RST | 446 | 380 | 56 | 3 | 0 | 0 | 7 | 0 |
| RTF | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 |
| TIFF | 9 | 0 | 5 | 0 | 0 | 0 | 4 | 0 |
| TSV | 25 | 25 | 0 | 0 | 0 | 0 | 0 | 0 |
| TXT | 855 | 843 | 0 | 0 | 12 | 0 | 0 | 0 |
| WEBP | 9 | 0 | 7 | 0 | 0 | 1 | 1 | 0 |
| XLS | 19 | 12 | 4 | 0 | 1 | 0 | 2 | 0 |
| XLSB | 4 | 0 | 2 | 0 | 0 | 1 | 1 | 0 |
| XLSX | 270 | 204 | 6 | 0 | 1 | 3 | 56 | 0 |
| XML | 1930 | 1871 | 0 | 0 | 13 | 0 | 46 | 0 |
| ZIP | 15 | 4 | 5 | 0 | 0 | 2 | 4 | 0 |

The per-file ledger records each source URL, input hash, batch, parser outcome and verification evidence. The summary includes publisher counts, all 100 batch totals, and the ledger checksum. [Per-file results](files.jsonl) · [Machine-readable summary](summary.json)

## Verified cleanup

Docker removed the volume holding all downloaded originals. Final inventories showed zero containers and zero image tags for this round. The temporary host staging directory was removed. The retained audit files contain results, source references and bounded diagnostic excerpts.
