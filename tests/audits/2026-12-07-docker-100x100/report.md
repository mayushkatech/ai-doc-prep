# Docker parser audit · 7 December 2026

**100 batches of 100 distinct documents covered 35 formats.** The parser returned 9,915 schema-valid JSON documents, including 25 marked partial, and rejected 85 inputs. Across all 10,000 files, 9,685 passed the source checks recorded for them.

| Reviewed outcome | Files | Interpretation |
| --- | ---: | --- |
| Passed source checks | 9,685 | Compared with source content, coordinates, headings, values, or labelled passages. |
| Structure only | 152 | A valid export was available. The file had only structural checks or lacked independently checked content. |
| Source comparison differs | 41 | At least one original content assertion remains flagged. Some comparisons depend on rendering or tokenization. |
| Detected format differs | 12 | Output format differed from the filename extension. Content can legitimately identify a different format. |
| Partial extraction | 25 | The parser returned recovered content and reported an omission or fallback. |
| Rejected input | 85 | HTTP 422. The parser reported no readable content for 80 inputs and damaged content for five. Some inputs contain only graphics or empty structures. |

## Findings

- **PDF forms.** Across 13 IRS PDFs the source field trees contain 608 named text or button fields. The exports contain zero structured form controls and provide no dedicated field-name or state keys. On Form 1040-ES alone, 118 native fields lack a structured representation. [IRS sample](https://www.irs.gov/pub/irs-pdf/f1040es.pdf)
- **Word package detection.** The package relationships in *alternate_document_path.docx* point to an existing Word body at `word/document2.xml`. The converter rejected the file because its standard main-part lookup expects `word/document.xml`. [Source file](https://raw.githubusercontent.com/jgm/pandoc/5a8411a8c8103d96a15992e7cacb5e23306c01e9/test/docx/alternate_document_path.docx)
- **Slide graphics and charts.** The parser marked five PowerPoint exports partial. Recorded warnings include skipped SmartArt, unsupported chart series, and an unavailable embedded object. [SmartArt example](https://raw.githubusercontent.com/scanny/python-pptx/278b47b1dedd5b46ee84c286e77cdfb0bf4594be/features/steps/test_files/shp-shapes.pptx)
- **Notebooks.** Eleven notebook exports were partial. The recorded cases include older notebook versions retained as JSON and saved attachments or output representations the parser could not read. [Legacy notebook example](https://raw.githubusercontent.com/jupyter/nbformat/cfb73afdd2a7f358953f2a34f747fd0d0e9d6288/tests/test3_worksheet_with_no_cells.ipynb)

## Verification and limits

The collection container retrieved files from upstream projects and publishers over HTTPS. Input SHA-256 values excluded every file in the previous two audit ledgers. The selected originals totalled 157,200,531 bytes. The source URLs and input hashes are recorded per file. The corpus is weighted toward developer documentation and localization data. Markdown, JSON, XML and reStructuredText account for 7,789 files. HEIC has one sample. Coverage and check depth vary by format.

CSV comparisons used all parsed rows and cells. JSON comparisons used nested values and pointers. XML comparisons checked nonblank text, tails and attributed nodes. Other formats used source-specific checks such as workbook coordinates, slide text, attachment ownership and selected PDF page words. Image structure checks alone give no measure of OCR accuracy. Warnings in the ledger are bounded to three per document.

The first pass flagged 124 content comparisons. A targeted review covered 105 files. In 83 reStructuredText files the verifier had mistaken the source marker `::` for two printable colons. Replaying the identical response confirmed the rendered single colon. Those 83 now count as passes. Three RFC PDFs contained separated or hyphenated words in the replay. Their full response hashes differed from the first run, so they retain their original comparison flags. The per-file ledger preserves both verdicts.

## Isolation

A separate container fetched the corpus into a disposable Docker-managed volume. Each batch ran the application and verifier inside a fresh, non-root Linux container. The parser exposed its HTTP endpoint only on container loopback. Each worker checked that the root and corpus filesystems were read-only, network access was limited to loopback, effective capabilities were zero, privilege escalation was disabled, the seccomp filter was active, and the Docker socket was absent. Docker limited each worker to 1.5 CPUs, 1.5 GiB memory and 128 processes. A size-limited tmpfs held its temporary files. There were no host-directory mounts. These observations describe the run configuration. They do not certify host integrity. [Docker security model](https://docs.docker.com/engine/security/)

## Results by format

| Format | Files | Passed source checks | Structure only | Source differs | Format differs | Partial | Rejected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BMP | 4 | 0 | 3 | 0 | 0 | 0 | 1 |
| CSV | 624 | 623 | 0 | 0 | 0 | 0 | 1 |
| DOC | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| DOCX | 95 | 74 | 6 | 0 | 0 | 5 | 10 |
| EML | 13 | 10 | 0 | 0 | 0 | 3 | 0 |
| EPUB | 14 | 10 | 0 | 4 | 0 | 0 | 0 |
| GIF | 5 | 0 | 0 | 0 | 0 | 0 | 5 |
| HEIC | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| HTML | 1007 | 920 | 64 | 1 | 0 | 0 | 22 |
| IPYNB | 59 | 40 | 7 | 0 | 1 | 11 | 0 |
| JPEG | 6 | 0 | 1 | 0 | 0 | 0 | 5 |
| JSON | 2223 | 2223 | 0 | 0 | 0 | 0 | 0 |
| JSONL | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| MD | 2222 | 2192 | 27 | 3 | 0 | 0 | 0 |
| MSG | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| ODP | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| ODS | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| ODT | 36 | 27 | 2 | 4 | 0 | 0 | 3 |
| ORG | 9 | 7 | 0 | 1 | 0 | 0 | 1 |
| PDF | 27 | 10 | 0 | 16 | 0 | 0 | 1 |
| PNG | 8 | 0 | 3 | 0 | 0 | 0 | 5 |
| PPT | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| PPTX | 65 | 20 | 18 | 2 | 0 | 5 | 20 |
| RST | 1322 | 1303 | 14 | 5 | 0 | 0 | 0 |
| RTF | 23 | 15 | 0 | 5 | 1 | 1 | 1 |
| TIFF | 12 | 0 | 7 | 0 | 0 | 0 | 5 |
| TSV | 7 | 7 | 0 | 0 | 0 | 0 | 0 |
| TXT | 127 | 117 | 0 | 0 | 10 | 0 | 0 |
| WEBP | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| WPD | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| XLS | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| XLSB | 6 | 6 | 0 | 0 | 0 | 0 | 0 |
| XLSX | 7 | 7 | 0 | 0 | 0 | 0 | 0 |
| XML | 2022 | 2022 | 0 | 0 | 0 | 0 | 0 |
| ZIP | 4 | 4 | 0 | 0 | 0 | 0 | 0 |

The [file ledger](files.jsonl) has one searchable JSON record per original. The [batch summary](summary.json) includes counts for all 100 iterations, isolation settings and the SHA-256 of the ledger.

## Cleanup

After result verification, the campaign containers, the Docker volume holding all sample files, the three audit image tags and the host staging directory were removed. Follow-up inventory checks confirmed their absence. The retained artifacts are the report, batch summary and per-file findings.
