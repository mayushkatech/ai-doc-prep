# Public document parser audit · 7 December 2026

All 54 uploads across 35 format families returned HTTP 200, reported complete, and produced schema-valid document data. Source comparisons found gaps in nine files. The other 45 passed the features listed below. Seven of the nine affected files encode the same scanned page.

## Confirmed gaps

| Input | Source evidence and observed output | Consequence |
| --- | --- | --- |
| IRS Form W-9, page 1 | The PDF defines 15 text fields and eight unchecked checkboxes. The export carries the printed labels but omits field identities and checkbox states. It also inserts the opening instruction between the two halves of the heading *Part II Certification* (e23–e24). | An AI consumer cannot reconstruct the form controls or rely on the heading boundary. This sample was blank. |
| CPython floating-point tutorial | The source puts the prompt `>>> 1 / 10` and its output `0.1` on separate lines under a Sphinx doctest directive. Element e20 joins them in one paragraph. An ordinary literal block in e18 keeps its line breaks. | A reader or code-indexing tool loses the distinction between example input and output. |
| Leptonica magazine scan, seven encodings | The author note reads *chair* and *United Kingdom*. OCR emits *cbair* or *abair* and *United K. ingdom*. The OCR review metadata flags the misread word in all seven outputs. | Exact-text search can miss both the role and country even though the title, byline and eight ordered landmarks passed. |

The two visual comparisons use the [W-9 page render](../../output/parser-audit-2026-12-07/w9-page1.png) and [scanned magazine page](../../output/parser-audit-2026-12-07/scan-review.png).

## Inputs and verification

The run used 42 fresh downloads, six local copies verified against the repository’s SHA-256 pins, and six image re-encodings of the downloaded Leptonica TIFF. Downloads came from publishers, standards bodies, government sites, and upstream project repositories or their release infrastructure. The six local copies comprise four GovDocs archive members, the Census XLSB conversion, and the previously pinned currency archive.

The currency archive URL tracks a moving branch. Its new bytes differed from the repository pin. Both copies were tested separately. All 450 rows of the current archive’s currency CSV matched, including cell order and member path.

Each file went through the local HTTP conversion endpoint at revision `cafd272`. The JSON document was checked against the v1 schema after removing the added HTML preview field. The 49 existing corpus fixtures passed the repository’s content checks. The scope ranges from all cells or records to one known passage. A spot check leaves the rest of the file unverified. The image results measure one English scan, and the blank W-9 leaves filled, signed and flattened forms untested.

The [per-file JSON ledger](2026-12-07-public-documents.json) records provenance, SHA-256 digests, parser, duration, warnings, checks and findings. The [local evidence folder](../../output/parser-audit-2026-12-07/) contains the inputs, complete responses and review scripts. The repository’s existing [corpus checks](../verify_corpus.py) define the baseline assertions.

## Results by document

| Document and source | Result | What was verified or lost |
| --- | --- | --- |
| [014760.docx](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-grpc/src/test/resources/test-files/014760.docx) | Passed checked features | Three tables with 75, 21 and 6 rows, and the VEHICLES label |
| [accessible.epub](https://github.com/IDPF/epub3-samples/releases/download/20230704/accessible_epub_3.epub) | Passed checked features | Spine order and inline bold/code marks |
| [annotation-formatting.docx](https://raw.githubusercontent.com/LibreOffice/core/086550313260d9fa45b91dc705b21bb9b51ce0b8/sw/qa/extras/ooxmlexport/data/annotation-formatting.docx) | Passed checked features | Comment text, authors, IDs, dates and anchored runs |
| [bar-chart.pptx](https://raw.githubusercontent.com/apache/poi/581ef079709644be1419f05a08cb71b06b0dcc32/test-data/slideshow/bar-chart.pptx) | Passed checked features | Chart categories or x-values, series values and slide number against native XML |
| [currencies-current.zip](https://codeload.github.com/datasets/currency-codes/zip/refs/heads/main) | Passed checked features | All 450 CSV rows, their cells and their archive member path |
| [currencies.zip](https://codeload.github.com/datasets/currency-codes/zip/refs/heads/main) | Passed checked features | README heading and CSV table with archive member paths |
| [deep-table-cell.docx](https://raw.githubusercontent.com/apache/poi/581ef079709644be1419f05a08cb71b06b0dcc32/test-data/document/deep-table-cell.docx) | Passed checked features | All 5,000 text elements against native XML in order |
| [feyn.bmp (parent source)](https://raw.githubusercontent.com/DanBloomberg/leptonica/1.84.1/prog/feyn.tif) | Confirmed gap | e8 reads “cbair” for “chair” and “United K. ingdom” for “United Kingdom”. OCR review flags “cbair”. |
| [feyn.gif (parent source)](https://raw.githubusercontent.com/DanBloomberg/leptonica/1.84.1/prog/feyn.tif) | Confirmed gap | e8 reads “cbair” for “chair” and “United K. ingdom” for “United Kingdom”. OCR review flags “cbair”. |
| [feyn.heic (parent source)](https://raw.githubusercontent.com/DanBloomberg/leptonica/1.84.1/prog/feyn.tif) | Confirmed gap | e8 reads “abair” for “chair” and “United K. ingdom” for “United Kingdom”. OCR review flags “abair”. |
| [feyn.jpeg (parent source)](https://raw.githubusercontent.com/DanBloomberg/leptonica/1.84.1/prog/feyn.tif) | Confirmed gap | e8 reads “abair” for “chair” and “United K. ingdom” for “United Kingdom”. OCR review flags “abair”. |
| [feyn.png (parent source)](https://raw.githubusercontent.com/DanBloomberg/leptonica/1.84.1/prog/feyn.tif) | Confirmed gap | e8 reads “cbair” for “chair” and “United K. ingdom” for “United Kingdom”. OCR review flags “cbair”. |
| [feyn.tiff](https://raw.githubusercontent.com/DanBloomberg/leptonica/1.84.1/prog/feyn.tif) | Confirmed gap | e8 reads “cbair” for “chair” and “United K. ingdom” for “United Kingdom”. OCR review flags “cbair”. |
| [feyn.webp (parent source)](https://raw.githubusercontent.com/DanBloomberg/leptonica/1.84.1/prog/feyn.tif) | Confirmed gap | e8 reads “abair” for “chair” and “United K. ingdom” for “United Kingdom”. OCR review flags “abair”. |
| [floatingpoint.rst](https://raw.githubusercontent.com/python/cpython/v3.13.0/Doc/tutorial/floatingpoint.rst) | Confirmed gap | Element e20 joins the two source lines into the paragraph “>>> 1 / 10 0.1”. The prompt and result lose their boundary. An ordinary literal block at e18 retains it. |
| [formatting.rtf](https://raw.githubusercontent.com/jgm/pandoc/359c3c12be84496c948c564ab3947af45f09ae02/test/rtf/formatting.rtf) | Passed checked features | Formatted text, hidden runs, strikeout and superscript/subscript |
| [fosdem.odp](https://archive.fosdem.org/2024/events/attachments/fosdem-2024-2127-crash-consistent-group-snapshots-in-cephfs-for-k8s-csi-and-you-/slides/22182/FOSDEM_CephFS_Snapshot_Consistency_sv6bmfe.odp) | Passed checked features | Every slide number in source order and presence of speaker notes |
| [fw9.pdf](https://www.irs.gov/pub/irs-pdf/fw9.pdf) | Confirmed gap | Page 1 contains 15 text fields and 8 unchecked checkboxes. The output has no control names or states. The printed heading “Part II Certification” is split. Element e23 puts the first instruction before “Certification” in e24. |
| [gov-000001.doc](https://digitalcorpora.s3.amazonaws.com/corpora/files/govdocs1/zipfiles/000.zip) | Passed checked features | Spot check for paragraph containing “DA 05-2340” |
| [gov-000035.xls](https://digitalcorpora.s3.amazonaws.com/corpora/files/govdocs1/zipfiles/000.zip) | Passed checked features | All 567 populated sheet/cell addresses and values, trimming outer text whitespace |
| [gov-000117.rtf](https://digitalcorpora.s3.amazonaws.com/corpora/files/govdocs1/zipfiles/000.zip) | Passed checked features | Italics, underlining and footer ownership |
| [gov-000290.ppt](https://digitalcorpora.s3.amazonaws.com/corpora/files/govdocs1/zipfiles/000.zip) | Passed checked features | Spot check for paragraph containing “Eastern Region Laboratory” |
| [iris.csv](https://raw.githubusercontent.com/mwaskom/seaborn-data/master/iris.csv) | Passed checked features | Every source row and cell |
| [LibreOfficeImpress_odp_1.3.odp](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-miscoffice-module/src/test/resources/test-documents/versions/LibreOfficeImpress_odp_1.3.odp) | Passed checked features | Spot check for paragraph containing “An example Impress file” |
| [odf-spec.odt](https://raw.githubusercontent.com/oasis-tcs/odf-tc/master/docs/odf1.3/os/part1-introduction/OpenDocument-v1.3-os-part1-introduction.odt) | Passed checked features | Selected bold runs and footer ownership |
| [org-readme.org](https://raw.githubusercontent.com/bzg/org-mode/main/README.org) | Passed checked features | All three headings in order, both named links and the inline command |
| [package.json](https://raw.githubusercontent.com/vega/vega-lite/v5.20.1/package.json) | Passed checked features | All top-level records, their order and a JSON pointer |
| [pandas.md](https://raw.githubusercontent.com/pandas-dev/pandas/v2.2.3/README.md) | Passed checked features | Main heading, sponsor table and list structure |
| [people.jsonl](https://raw.githubusercontent.com/apache/spark/d2f4f30b12f99358953e2781957468e2cfe3c916/examples/src/main/resources/people.json) | Passed checked features | Every record and source line number |
| [population.xlsb (parent source)](https://www2.census.gov/programs-surveys/popest/tables/2020-2023/state/totals/NST-EST2023-POP.xlsx) | Passed checked features | All populated row values and order against its Census XLSX parent |
| [population.xlsx](https://www2.census.gov/programs-surveys/popest/tables/2020-2023/state/totals/NST-EST2023-POP.xlsx) | Passed checked features | All populated row values and order, plus F7 raw value and number format |
| [release.eml](https://github.com/python/cpython/commit/0fb18b02c8ad56299d6a2910be0bab8ad601ef24.patch) | Passed checked features | Message header, patch line breaks and full body word sequence |
| [rfc4180.txt](https://www.rfc-editor.org/rfc/rfc4180.txt) | Passed checked features | All text in order, ignoring whitespace differences |
| [rfc8259.html](https://www.rfc-editor.org/rfc/rfc8259.html) | Passed checked features | RFC title in preformatted text and a reference link in JSON and HTML |
| [rfc9457.pdf](https://www.rfc-editor.org/rfc/rfc9457.pdf) | Passed checked features | All 16 pages, a multiline bounding box and the HTML5 reference on page 12 |
| [rfc9651.xml](https://www.rfc-editor.org/rfc/rfc9651.xml) | Passed checked features | Every nonblank mixed-content text/tail in order and RFC paths |
| [scatter-chart.pptx](https://raw.githubusercontent.com/apache/poi/581ef079709644be1419f05a08cb71b06b0dcc32/test-data/slideshow/scatter-chart.pptx) | Passed checked features | Chart categories or x-values, series values and slide number against native XML |
| [SimpleWithComments.xlsx](https://raw.githubusercontent.com/apache/poi/581ef079709644be1419f05a08cb71b06b0dcc32/test-data/spreadsheet/SimpleWithComments.xlsx) | Passed checked features | All comment texts and cell addresses against native XML |
| [stock.ods](https://raw.githubusercontent.com/apache/openoffice/trunk/main/odk/examples/basic/stock_quotes_updater/stock.ods) | Passed checked features | Form label and Input!C11 value in JSON and HTML |
| [test-columnar.ods](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-package/src/test/resources/test-documents/test-columnar.ods) | Passed checked features | Spot check for table containing “Square of the Record Number” |
| [test-columnar.xlsb](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/test-columnar.xlsb) | Passed checked features | Spot check for table containing “Square of the Record Number” |
| [test-outlook.msg](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/test-outlook.msg) | Passed checked features | Spot check for field containing “Nouvel utilisateur” |
| [testAltChunkHTML.docx](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/testAltChunkHTML.docx) | Passed checked features | Embedded HTML part ownership and table headers |
| [testEXCEL.xls](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/testEXCEL.xls) | Passed checked features | All 34 populated sheet/cell addresses and values, trimming outer text whitespace |
| [testMSChart-govdocs-428996.ppt](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/testMSChart-govdocs-428996.ppt) | Passed checked features | Every value in the four-row legacy chart and its slide number |
| [testMSChart-govdocs-428996.pptx](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/testMSChart-govdocs-428996.pptx) | Passed checked features | Every value in the four-row legacy chart and its slide number |
| [testRFC822_multipart_attachments.eml](https://raw.githubusercontent.com/apache/tika/c5468fd72eb634eed85357fc0337f4d631741288/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-mail-module/src/test/resources/test-documents/testRFC822_multipart_attachments.eml) | Passed checked features | Every attachment filename/body and a single copy of the main body |
| [testRTFTableCellSeparation.rtf](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/testRTFTableCellSeparation.rtf) | Passed checked features | All four two-cell rows including accented characters |
| [testThunderbirdEml.eml](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-package/src/test/resources/test-documents/testThunderbirdEml.eml) | Passed checked features | Spot check for paragraph containing “Dear Vladimir” |
| [testWORD.doc](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents/testWORD.doc) | Passed checked features | Title, bold, italics and header/footer placement |
| [unemployment.tsv](https://raw.githubusercontent.com/vega/vega-datasets/main/data/unemployment.tsv) | Passed checked features | Every source row and cell |
| [unicode.msg](https://raw.githubusercontent.com/TeamMsgExtractor/msg-extractor/master/example-msg-files/unicode.msg) | Passed checked features | Heading and ownership of both attached TIFFs |
| [upstream.ipynb](https://raw.githubusercontent.com/jupyter/nbformat/2b47b4bd5ed70799a2ea8fcf390fa680ee120910/tests/test4.ipynb) | Passed checked features | Cell order, exact code sources, selected saved outputs and image OCR |
| [wordperfect.wpd](https://raw.githubusercontent.com/apache/tika/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-miscoffice-module/src/test/resources/test-documents/testWordPerfect.wpd) | Passed checked features | Spot check for paragraph containing “APPENDIX” |
