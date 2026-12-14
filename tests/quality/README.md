# Extraction quality

## Automated checks

Windows full CI runs `python -I tests/quality/monitor.py` after preparing both offline tokenizers and English Tesseract. The JSON report covers five hash-checked development files (HTML, CSV, DOCX, XLSX and native PDF), all three retrieval strategies with both tokenizers, the English OCR diagnostic and progressive workspace CSV exports. It reads only synthetic examples.

All five files and every labelled top-three query must pass. The 30 OCR crops must produce at least 27 exact readings, no missing or split words, and no missed errors or false review flags. These limits apply to this small diagnostic on the pinned Windows build. Keep the full development and independent evaluations separate.

The performance check compares 10,000 regular rows with 100,001 regular and 300,001 uneven rows. Run `python tests/quality/large.py --progressive --case ragged` to isolate the uneven case. It warms each case once and takes the median of three fresh workspace processes. It fails if peak working memory grows by more than 12 MiB or either larger case takes over eight seconds. Review the timings and memory figures in the CI log before changing these limits.

## Retrieval

Run `python tests/quality/retrieval.py --k 3` with the chunks extra and a prepared local `o200k_base` vocabulary. The offline BM25 benchmark compares balanced, paragraph and sentence packing on 11 synthetic queries. It requires the expected answer at the labelled source span. Hit rate counts queries with a correct citation in the first k results. Mean reciprocal rank gives each query the reciprocal of the first correct rank, or zero for a miss. Compare token and chunk counts alongside both measures. Repeat with your own separately labelled questions and documents before choosing a deployment strategy.

## OCR confidence

Add `--stress` to the OCR diagnostic to compare threshold-only review and rechecks on the same readings of 105 deliberately ambiguous identifier crops and 105 ordinary-word crops. The Windows CI monitor checks for additional detected ID errors when the threshold misses any, with no increase in false alarms in either group. Each policy must see all 105 labels per group and the same readings. The Windows baseline requires at least 58 exact identifiers with no missing words and 99 exact ordinary words with at most two missing. Split words fail either group. Rechecks must flag at least 19 of every 47 identifier errors. The limits for missed errors are 28 and four respectively, with at most two identifier false alarms and zero ordinary-word false alarms. These are regression checks on deliberately difficult examples. Inspect the remaining misses. Identical readings can still be wrong, particularly for O, 0, I, l and 1.

Run `python tests/quality/ocr_confidence.py` with the full dependencies and English Tesseract data. The diagnostic renders 30 synthetic label crops at three quality levels. It reports exact readings, missing and split labels, and review precision and recall for single words. Inspect `unflagged_errors` even when precision is high. A score is an engine estimate. Keep independent real-world checks for amounts, identifiers, languages and scanned tables.

Run `python -I tests/quality/field_review.py` to compare unconfigured and field-aware review. The Windows check renders 16 identifiers per mask at two image quality levels in the default Pillow font, plus Arial and Consolas when installed. For the full set of 96 letter-prefixed labels, allow at most 37 recognition errors, one unflagged error and four false alerts. For 96 numeric labels, allow one recognition error, no misses and no false alerts. The report lists per-font counts so a smaller font set is visible. Missing or split readings fail the check.

The same command times PNG and scanned PDF conversion on a page of 12 labeled references in both orders. A local set of permitted values makes invalid readings reviewable even beyond the crop budget. Inspect exact matches separately from review coverage. Another valid identifier could still be the wrong one.

Run `python -I tests/quality/recognition.py` with the full local OCR models installed. Add `--wheel PATH` to import the SDK from a built wheel. The script checks 24 additional codes in four fonts on eight PNG pages and the same eight pages in scanned PDFs. It measures conversion including the first call, median, nearest-rank 95th percentile, throughput and the Python process peak working set (excluding subprocesses). Page timings exclude fixture creation. The reader starts before either model is warmed up by the isolated-crop tests.

The full Windows set requires 96 located per format and at least 92 exact per format after counting unconfirmed proposals. For isolated recognition it requires 95/96 and 190/192 letter-prefixed codes, 96/96 and 192/192 numeric codes and 120/128 additional lookalikes. The crop check gives the reader the complete isolated image, even when the primary engine returns an empty string. Real pages require a reliable bounding box. Check `missing_fonts` before comparing totals. Partial font sets run coverage and regression checks without claiming the full-set thresholds. A correctly specified mask cannot demonstrate safety under a wrong mask. Suggestions never change source text. These generated cases are repeatable diagnostics and do not replace the private holdout.

## Development scorecard

From the checkout root, with the test requirements installed, run these PowerShell commands.

```powershell
$env:PYTHONPATH = "tests"
python -m unittest test_quality_scoring test_holdout
python tests/quality/score.py --set development
```

The manifest contains manual source labels, independent of the generator and readers. It pins the source bytes by SHA-256. Each filename stem identifies one example. Choose one encoding per stem. Keep the separate, unseen release holdout outside this tree. This score measures synthetic development cases only.

`baseline.json` records the readers at `1fe881136422fd096951b53f85a7d88fb9da4eaf`. The manifest digest uses UTF-8 and LF. The runner checks generated bytes before converting anything from that example. Match the baseline package versions, local Tesseract and models for comparisons. The PNG script examples require Pillow with RAQM and the named system fonts. The credit note requires Consolas. Missing fonts or Tesseract produce explicit skips. A different rendering or encoding produces an unrun case and a nonzero exit. The tool performs no downloads.

Each matched pair gives correct and labelled counts for scored examples. Text compares exact blocks and cells with multiplicity. Order compares the relative order of shared words. Amounts and IDs compare complete whitespace-delimited tokens, retaining signs, punctuation and repetitions. Dropped words count unmatched deletions after aligning tokens and excluding moved words. A replacement can fail exact text without a deletion. In particular, the baseline Tamil result has additional zero-width characters.

Exact blocks skip sequence alignment. For documents with both missing and new words, the scorer first removes identical prefixes and suffixes. If the remaining token counts multiply to more than one million, the case receives an `unresolved_deletions` mismatch. Inspect that case manually. Its deletion count is excluded from the total. Exact text, counts and order checks still run. A case labelled only with selected facts has no full-text deletion measurement.

Cell indices in errors are zero-based element, row and column. Spreadsheet addresses also check sparse cells. Owners compare labelled page, part, sheet, row, method and bounding box where present. Boxes allow five units per edge for rasterization, in PDF points or image pixels from top left. Credit note review marks must match the recognized word at each labelled index and its page and ink box, including after correction.

A pass meets every label and has complete status. Partial means the reader returned a document with discrepancies. Conversion failures and unrun cases exit nonzero. Always inspect the summary, including skips and each partial case, before comparing versions.

## Replay the same sources across environments

Fonts and encoders can produce different bytes on different systems, even with the same Python package versions. On a machine that reproduces the manifest hashes, save the 15 generated inputs to a new directory outside the checkout.

```sh
python tests/quality/score.py --set development --save-sources ../development-sources
```

The runner refuses an existing directory. It saves each input after checking its hash and before conversion. A missing generation font, hash mismatch or write error makes that case unrun and the command exits nonzero. The directory may then be incomplete. Check the report before copying it.

Make the directory available locally on the other system, preserving filenames and bytes. Keep these files out of Git and CI artifacts. With the same manifest and test requirements installed, run the following from the checkout root.

```sh
python tests/quality/score.py --set development --sources ../development-sources
```

Replay reads only the names in the manifest and never regenerates an input. A missing, unreadable or changed file is unrun and causes a nonzero exit. Use only one of the two options per run. Replay avoids rendering the fixtures, but OCR results can still vary with Tesseract and its models. Matching optional fonts also help the reader verify printed glyphs against the source image.

## Large-document benchmark

From the candidate checkout, run the following on an otherwise idle machine. Supply a second local checkout of the beta to compare both versions in the same Python environment. Use `--runs 5` alone for a single checkout. Add `--progressive` to request early previews on a candidate that supports them. The baseline always uses the default route.

```powershell
python tests/quality/large.py --runs 5 --baseline-root ../beta
```

Use `--case wide` for eight quoted CSV fields of more than 400,000 characters each, with embedded line breaks, commas and escaped quotes. The final record checks recovery of ordinary fields. Repeat `--case` with `csv`, `pdf` or `xlsx` to include the other workloads. The default runs all four. The original memory saving check applies to `data.csv` when included. Inspect the other medians and the spread of individual runs separately.

The benchmark and `test_large_documents.py` share fixture generators with fixed timestamps and PDF identifiers. The PDF has 103 pages and 21 MiB of padding. The workbook spans two sheets and 50,002 rows. The CSV has 100,001 rows in one table. Each checkout gets one discarded warm-up per case. The runner alternates checkout order, starts a fresh loopback server for each request and writes JSON to standard output.

* `peak_bytes` measures the server process high-water mark including imports and upload buffers. It uses peak working set on Windows and peak resident memory on Unix. Fixture generation, client memory and child processes are excluded.
* `temporary_bytes` sums the logical sizes of the two workspace export spools. It excludes filesystem overhead and reader scratch files. `largest_element_bytes` counts the largest serialized JSON element without its separator. A single CSV table still needs its rows and projected text in memory.
* Timings start immediately before the POST. `preview_part_ms` measures receipt of the first complete part. `preview_ms` measures when the workspace can use it, after the complete transfer by default or after the length-delimited preview in progressive mode. `complete_ms` ends at the last response byte. Browser parsing and painting require separate UI checks.

The report includes input and export SHA-256 hashes, sizes, individual runs and medians. Compare only matching input hashes. The command fails if exports differ across runs or checkouts. With a baseline it also fails unless the CSV median peak saving exceeds the baseline peak range (maximum minus minimum). Review PDF and workbook peaks and timings for regressions. A single measured run is useful only for testing the harness.

## Release holdout

Review marks count once at the labelled element, source path, page and cell. For an expected failure, the code and detected format must match. Supply `format` to require an explicit identification. Otherwise the filename suffix applies when the reader identified a format, and a failure before detection can match by code alone.

A quality owner prepares the release set before observing conversion results. Use independently authored or permitted documents, one encoding per source, covering each advertised family. Include native, scanned and mixed PDFs, multilingual amounts and identifiers, sparse cells, review text, nested attachments and known partial and failed outcomes. Keep private input and labels outside the checkout and out of hosted jobs and artifacts.

Keep the exact bytes in a directory named `sources` beside a UTF-8 `manifest.json`. A JSON object maps each filename to a label as in [development.json](development.json). Supply a unique lowercase `sha256` for each source, its `producer`, `language` and a boolean `critical`. Use `format` to override the extension. Predeclare `"ocr": true` for scans. The [validator](holdout.py) rejects duplicate and unknown fields, invalid types and malformed references before any conversion. Identify a rejected case by manifest order. Correct the original label and obtain a new seal before proceeding.

- For full text, use `elements` with paragraphs or table rows. A single paragraph can include several lines. Supply source coordinates, spreadsheet addresses and review marks where relevant. Use `bbox` with four numbers in left, top, right, bottom order. Supply `addresses` for one spreadsheet row at a time with one address per cell. A declared list ordinal or notebook output index binds the text to that position.
- For compound documents, use `facts` with ordered objects such as `{"text": "Paid 56.72", "source_path": ["invoice.txt"]}`. Each fact must match within one element at the declared location. Repeated facts need separate occurrences. EPUB chapter paths use `part`. Notebook cells, pages and slides are one-based.
- Label a whole word or phrase with whitespace or an element boundary on either side. Critical cases and cases with `amounts` or `ids` use literal facts including internal spaces, signs, wrappers and punctuation. For instance, `12.30` cannot match `(12.30)` in an accounting document. For other facts the scorer allows a matching pair of straight or curly quotes, parentheses, square brackets or braces and one trailing mark from `.,;:!?`.
- Use `amounts` and `ids` alongside location-bound facts or full elements to count every occurrence of each labelled token across the document. Use strings and include repeats. If `56.72` occurs twice, declare `"amounts": ["56.72", "56.72"]`. An extra occurrence invalidates every match for that token. A missing occurrence reduces the count. Facts alone establish the presence and order of selected content.
- The default expected status is `complete`. Declare `warnings` to check the entire ordered list of messages, including the affected location. Use an empty list when no warning is expected. Planned recovery **requires** both `"status": "partial"` and nonempty `warnings`, for example `"warnings": ["Skipped invalid JSON on source line 2."]`. For an expected conversion failure, use `"error": "encrypted"` with the source metadata alone. A matching error counts as a passed expectation and retains the failed conversion status in the report.

Record the SHA-256 of the manifest bytes separately before running either reader. Obtain it from the quality owner. In PowerShell, set both variables. The command below scores the current checkout.

```powershell
$env:AIDOCPREP_HOLDOUT = "C:\private\qualification"
$env:AIDOCPREP_HOLDOUT_SHA256 = "<independently recorded manifest digest>"
python -I tests/quality/preflight.py
if ($LASTEXITCODE -ne 0) { throw "Check the sealed inputs before scoring." }
python tests/quality/score.py --set holdout
```

The preflight reads each listed source to verify its digest without running a converter or contacting Docker. It reports case numbers eligible for lightweight comparison, omitted cases and any missing, changed or unreadable files. Exit 0 means the listed files matched the seal. Exit 1 reports source problems and exit 2 indicates an invalid setup or manifest. Review omissions against the plan. A nonempty `practice_cases` list identifies examples shared with the public rehearsal kit. Exclude these from independent evaluation. This check cannot prove that other inputs were previously unseen.

For the release decision, use [paired wheel checks](compare_wheels.md) to compare the baseline and candidate packages against the same sealed inputs. Keep [keyboard and screen-reader practice](compare_wheels.md#human-accessibility-check) separate.

The report identifies cases by manifest order, starting at 1. It omits filenames, extracted text and private labels. Use non-sensitive format and language names. A missing or changed source is unrun. Each critical case must pass. Skips, unrun cases and unexpected failures return a nonzero exit. Review all noncritical partials, compare the two reports for regressions, and record limitations even when the exit code is zero. For disagreements, request independent review against the originals. Preserve superseded seals and transfer any case used to change code or labels into regression testing. Replace it with an unseen example before qualification.
