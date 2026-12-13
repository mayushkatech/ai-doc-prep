# Running the AIDocPrep parser benchmark

Run commands from the project root on Windows. The benchmark starts its own loopback HTTP server on an available port. It submits the original fixture bytes to AIDocPrep and runs Unstructured in a separate Python process. The first 200 IDs per format are listed in the [format checklists](checklists). IDs 201–204 use the source-labelled recipes under `fieldwork_track.py` and its per-format modules.

## Environment

Install the project test dependencies into the AIDocPrep environment. For comparable Windows PDF results, use Python 3.12 for the isolated reference. The recorded reference environment uses Python 3.12.13, Unstructured 0.27.39 and unstructured-inference 1.6.19. The reference lock includes the Windows libmagic binaries. PDF inference also requires Poppler and Tesseract on PATH. AIDocPrep's OCR setup supplies the local language data.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
uv venv --python 3.12 .runtime/parity/ref312
uv pip sync --python .runtime/parity/ref312/Scripts/python.exe tests/parity/reference.lock
~~~

On a fresh machine, populate the model cache with the recorded model revisions before using offline mode. The reference PDF strategy uses the YOLOX layout model and table recognition for the two table cases. The English pilot uses the English Tesseract data in the project runtime. Every run's environment.json records installed Python packages, tool versions, source hashes, language pack hashes and available model hashes. The recorded model revisions can be downloaded with the reference environment's huggingface_hub client.

~~~powershell
.\.runtime\parity\ref312\Scripts\python.exe -c "from huggingface_hub import snapshot_download as get; get('unstructuredio/yolo_x_layout', revision='7680d6f857780bcf8d49916aa2e8881bd49dee3e', allow_patterns=['yolox_l0.05.onnx']); get('microsoft/table-transformer-structure-recognition',revision='f4d4bdc85c3fe4b1fa49658882a5d38bbdd0f343',allow_patterns=['config.json','preprocessor_config.json','model.safetensors'])"
~~~

The default HF loader resolves the cached main revision when offline. If using a different cache, confirm the hashes in the new environment.json against the recorded run before comparing snapshots. Run the existing project setup for additional required language models and the legacy Java dependencies when qualifying the full public corpus.

## Set up external benchmark inputs

The numbered benchmark reads its fixtures locally. Listing cases and running the offline controls do not require downloads. Check each source's terms before fetching it. The [third-party notices](../../THIRD_PARTY_NOTICES.md) cover applicable credits and distribution limits. Leave downloaded inputs, parser output, reference data and generated binaries under the ignored runtime directory.

Use the following commands for the 168 independently annotated Office, structured and text inputs, 48 markup inputs, and the Apache POI 5.4.1 blank Word document. Add `--case MD-193` or `--case word-seed` to select just one. The fetch step downloads missing inputs over HTTPS. Both commands check SHA-256 and refuse a changed copy.

~~~powershell
.\.venv\Scripts\python.exe tests/parity/fetch_holdouts.py --fetch
.\.venv\Scripts\python.exe tests/parity/fetch_holdouts.py --verify
~~~

For visual holdouts, install PyArrow in the benchmark environment and fetch the separate CORD v2 test archive (about 234 MB). The setup verifies the archive and extracts the 64 selected images by their individual fingerprints. The [manifest](visual_holdout_manifest.json) credits NAVER CLOVA and the CORD authors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and records adaptations and label corrections. Verification of previously prepared images requires no network access.

~~~powershell
.\.venv\Scripts\python.exe -m pip install pyarrow==26.0.1
.\.venv\Scripts\python.exe tests/parity/fetch_holdouts.py --fetch --receipts
.\.venv\Scripts\python.exe tests/parity/fetch_holdouts.py --verify --receipts
~~~

The manifests store text length and SHA-256 for expected passages, cell values and message subjects. The scorer compares candidates in the recorded position, order and owner. Fingerprints support exact comparisons and do not guarantee anonymity. Use freshly generated labels for new runs. An old local replay can still contain the original text. The password-boundary cases ODT-177, ODP-177 and RTF-177 use [original samples](encrypted_samples.py) with different bytes from earlier runs.

### Independent WordPerfect exports

The 20 secondary WordPerfect specimens are generated locally. The [recipe](wp6_sources.json) contains the project's 12 flat ODF inputs, the pinned producer revisions and all expected input and output hashes. The [TypeScript writer](wp_codecs_cases.mts) supplies the remaining eight case descriptions.

1. Build [odt2wp6 at the recorded revision](https://github.com/emendelson/odt2wp5/tree/e95123bed045986b3e8faf09bc5a524de9ec31fe) following its build instructions. Place the executable on PATH or pass its file path with `--odt2wp6`.
2. Install Node.js 24. Save the pinned [documents.js build-wpd.ts](https://raw.githubusercontent.com/ExaDev/documents.js/719cdda755432c49d5487e27debc1ac4834e9d62/packages/wpd-codec/src/test-support/build-wpd.ts) locally. Use its actual path in the command below. The setup verifies the helper hash before running it with the fixed 14-byte WP6 index record size in a temporary directory.
3. Generate and verify the exports. A different producer output fails the check before any exports enter the cache. The setup does not replace existing files.

~~~powershell
.\.venv\Scripts\python.exe tests/parity/wp_second_producer.py --generate .runtime/parity/build-wpd.ts
.\.venv\Scripts\python.exe tests/parity/wp_second_producer.py --verify
~~~

## Run a batch

~~~powershell
$env:HF_HUB_OFFLINE = '1'
.\.venv\Scripts\python.exe tests/parity/run.py --calibrate
.\.venv\Scripts\python.exe tests/parity/run.py --pilot
.\.venv\Scripts\python.exe tests/parity/run.py --case PDF-009
.\.venv\Scripts\python.exe tests/parity/run.py --format csv --range 161-184
.\.venv\Scripts\python.exe tests/parity/run.py --format csv --range 201-204
.\.venv\Scripts\python.exe tests/parity/run.py --extension
.\.venv\Scripts\python.exe tests/parity/run.py --authored
~~~

Calibration succeeds when the four cases produce evidence and all negative controls behave as expected. Comparison batches return a nonzero exit code for a reference discrepancy, a blocked comparison or an AIDocPrep mismatch. The `--pilot` option selects the original 60 IDs. Format and range selectors execute the authored cases within the interval. `--extension` selects the 140 cases numbered 201–204 across the 35 formats.

## Select cases 205–404

The follow-on campaign allocates 200 cases to each of the same 35 formats. IDs
205–396 are development cases and IDs 397–404 are reserved holdouts. The earlier
`--extension` selector still runs IDs 201–204. The source conditions and expected
results are specified in the [205–404 checklists](next-checklists).

~~~powershell
.\.venv\Scripts\python.exe tests/parity/run.py --next-200 --list-cases
.\.venv\Scripts\python.exe tests/parity/run.py --format csv --range 205-396
.\.venv\Scripts\python.exe tests/parity/run.py --format csv --range 397-404
~~~

`--list-cases` prints the planned selection without preparing documents or starting the
HTTP service. A planned ID without an authored fixture remains unrun. Format range
runs retain the list of unrun IDs alongside their live observations.

Each new observation records the upload filename and endpoint. Workspace observations
retain the multipart response and score both full exports and the bounded preview.
Frozen replay verifies input and source-label digests and uses the recorded request.
A replay can be audited against its accepted source index.
The frozen PDF-060–064 inputs contain a text rendering mode that persists after
an OCR overlay. The reviewed labels retain the raster-backed text and omit the
trailing unpainted line based on independent PDFium renders. The review is scoped
to the recorded input digests. [PDF label review](reviewed_pdf_labels.json)

~~~powershell
.\.venv\Scripts\python.exe tests/parity/audit_campaign.py <replay-campaign.json> <frozen-campaign.json>
~~~

## Evidence and resume

The first printed line gives the evidence directory under .runtime/parity/runs. Each case directory contains the frozen input, gold.json, the AIDocPrep response with HTTP status, timing and assertion results. Comparable cases also have reference.json containing the observed automatic route, direct partition options, raw elements or error, and duration. Source-only cases cover ZIP behavior and the HTTP failure contract. Report.json gives per-case verdicts and comparator fault checks. Environment.json identifies the software and assets used.

Pass --resume and the printed run directory with the original selection to reuse completed observations after interruption. The runner verifies the source, environment, selection, fixture bytes and expected results. Use a fresh run when diagnosing a changed parser, changed label or reference error. The earlier evidence is preserved.

Run cases without `--frozen-from` to use the current source annotations. `--frozen-from` verifies and replays the exact inputs and annotations in the selected index, including superseded publisher readings from historical runs. The top-level coverage index uses the current source-reviewed receipt annotations. An individual integration report reflects the annotations used in that run.

## Select cases 405–604

Each format has 25 labelled native fixture configurations. Each is exercised through eight workflows in numbered order.

1. Canonical upload.
2. Full HTML export with a Unicode filename containing URL-reserved characters.
3. Workspace JSON, HTML, and inline preview.
4. ZIP import between two members with the same basename in different folders.
5. MIME import through an RFC 2231 attachment filename.
6. Partial ZIP recovery after an empty member, with a following member still present.
7. MIME attachment inside ZIP with both owner paths retained.
8. ZIP workspace export with the native document past the 120-element preview cutoff.

The three fixture modules for text and containers, Office formats, and visual formats define the native features, producers, and source assertions. Labelled checks cover native properties such as record spelling, coordinate ownership, slide order, MIME routing, and OCR page content. The canonical direct request can also specify shared reference text where applicable.

To build these fixtures from a fresh Windows checkout, install Microsoft Word for the DOC exports and put a JDK on PATH for the PPT and MSG fixture writers. Run the project OCR and Tika setup before executing those cases. The XLS and XLSB writers also use Node.js with SheetJS 0.20.3 installed under the benchmark runtime.

~~~powershell
New-Item -ItemType Directory -Force .runtime/parity/office-tools | Out-Null
npm.cmd install --prefix .runtime/parity/office-tools https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz
~~~

~~~powershell
.\.venv\Scripts\python.exe tests/parity/run.py --wave-405 --list-cases
.\.venv\Scripts\python.exe tests/parity/run.py --format xlsx --range 405-604
~~~

## Select cases 605–804

Each format uses 50 native fixture configurations with source labels for real document structures and common import failures. The source files model interrupted table exports, repeated HTML definition values, accepted fields in legacy Word, invisible text layers in PDFs, incomplete attachments, and missing scan frames. Each native specimen runs as a standalone upload, a full HTML export, a forwarded mail attachment, and an archived workspace import.

The HTML and workspace cases verify emitted text, table cells, and source paths against the canonical response. Some workspace cases use a large UTF-8 paragraph to reach the byte limit before the element-count limit.

~~~powershell
.\.venv\Scripts\python.exe tests/parity/run.py --wave-605 --list-cases
.\.venv\Scripts\python.exe tests/parity/run.py --format pdf --range 605-804
~~~

## Select cases 805–1004

Each format has 50 source-labelled native fixture configurations. The four requests for each
configuration cover a standalone upload, a renamed upload with full HTML export, an attachment
after the selected MIME related body, and workspace export from a nested archive. Workspace
checks include owner paths and source coordinates in the full HTML and JSON. Large quoted fields
and UTF-8 manifests exercise the byte limit in the inline preview.

Native checks cover signed and repeated values, long delimited notes, tabs in dispatch logs,
XML preambles, nested task states, encoded EPUB spine tables, sparse sheet coordinates,
section-owned office content, searchable scan overlays, and animation restoration frames.

~~~powershell
.\.venv\Scripts\python.exe tests/parity/run.py --wave-805 --list-cases
.\.venv\Scripts\python.exe tests/parity/run.py --format webp --range 985-1004
~~~

## Replay the 35,140-case baseline

~~~powershell
$env:PYTHONUTF8 = '1'
$env:HF_HUB_OFFLINE = '1'
$Baseline = '.runtime/parity/integrations/wave-805-full/qualified/campaign.json'
.\.venv\Scripts\python.exe tests/parity/run.py --all --frozen-from $Baseline --reuse-reference-from $Baseline --report
~~~

To rebuild cases 805–1004 for one format while replaying the previous frozen inputs, use `--format <format> --range 1-1004 --frozen-from <earlier-index> --frozen-through 804`.

Each of the two workers runs one format at a time and submits its fixtures to the public HTTP endpoint. The runner reuses a successful reference extraction only when the case and specimen, original filename, bytes and recorded reference environment agree. It scores both outputs again. Reference errors are retried.

The integration directory under `.runtime/parity/integrations` contains one log per format and a `campaign.md` and `campaign.json` for that replay. Each entry in the JSON index points to its score and the surrounding evidence directory. The top-level campaign index also includes earlier runs. A completed replay can return a nonzero status when it records a mismatch. Check the unrun and blocked columns separately from either parser’s extraction results.

## Select cases 1005–2004

The campaign plans five waves of 200 IDs per format. The last 40 IDs in each wave are reserved for independent holdouts. The first ten IDs per format make up the 350-case pilot. Paired pilot cases submit both requests and require both source checks and agreement between the two full JSON responses.

~~~powershell
.\.venv\Scripts\python.exe tests/parity/run.py --campaign-wave 1005 --list-cases
.\.venv\Scripts\python.exe tests/parity/run.py --format csv --range 1005-1014
~~~

The other wave selectors use `1205`, `1405`, `1605` and `1805`. They cover literal fidelity across encodings, provenance through nested structures, recovery at supported boundaries, and exact export metadata. Paired native and transported specimens must retain the original format and nested paths. The export checks include marked text in table cells and cell metadata across sparse spreadsheet rows.

The intake wave uses the installed public corpus and the earlier qualified index for separately labelled native source material. Keep the index and its referenced evidence directories together. The remaining waves also include separately authored source documents in their holdout bands. Listing IDs requires no cached specimens. A listed ID records planned coverage only. A source-only pass means the labelled assertions passed without a reference comparison.

Use `--all --list-cases` to list the complete new and historical inventory. After collecting the accepted cases in a single frozen index, use `--all --frozen-from $FrozenIndex --reuse-reference-from $FrozenIndex --report` to replay all 70,140 cases against one candidate.
