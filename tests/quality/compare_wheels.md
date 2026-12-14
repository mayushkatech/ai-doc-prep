# Compare release builds locally

Have an independent reviewer [prepare and seal the documents](README.md#release-holdout) before either run. Keep originals, labels, reports and logs outside the checkout and off hosted jobs. Confirm the release checksums against a trusted record. Use each reviewed wheel beside its own `SHA256SUMS`. A checksum kept next to the file alone cannot establish who supplied it.

Use a single Python environment with pip, test dependencies, reader tools, fonts and verified models ready. Run from the candidate checkout in PowerShell. Adjust the paths. Use the digest handed over by the reviewer.

```powershell
$env:AIDOCPREP_HOLDOUT = "C:\private\qualification"
$env:AIDOCPREP_HOLDOUT_SHA256 = "<independently recorded manifest digest>"
$env:AIDOCPREP_RUNTIME = (Resolve-Path .runtime).Path
python -I tests/quality/preflight.py
if ($LASTEXITCODE -ne 0) { throw "Check the sealed inputs before comparing wheels." }
$before = "C:\review\baseline\aidocprep-1.0.1-py3-none-any.whl"
$after = "C:\review\candidate\aidocprep-1.3.0-py3-none-any.whl"
python -I tests/quality/compare_wheels.py --baseline $before --candidate $after
$LASTEXITCODE
```

The runner checks each checksum and version, installs the two SDKs offline in separate temporary directories and verifies the loaded module locations. Both child processes use the same interpreter, dependencies, test code and runtime. The report records hashes of both wheels, the scoring scripts and the manifest. The default versions are 1.0.1 and the checkout version from `pyproject.toml`. Set `--baseline-version` and `--candidate-version` for another pair.

A mismatch in the runtime, manifest or case identities stops the comparison. Exit 1 flags missed critical expectations, any unrun or skipped case, unexpected candidate failures, regressions or discrepancies needing review. Regressions include losing a pass, a new mismatch category, more dropped words or fewer matched values on a partial case. Check both sets of scores for changes within a category. Even if exit is zero, inspect expected partial extractions and failed conversions against the originals. A matched expectation for a planned recovery still has conversion status `partial`.

## Compare the lightweight image

Use the reviewed local image in a local Docker engine. Supply the `image.json` from its verified archive bundle. The SDK environment needs defusedxml. Start with synthetic examples only.

```powershell
$image = "C:\review\lean\image.json"
python -I tests/quality/lean_parity.py --wheel $after --image $image
```

With permission for local Docker processing, append `--holdout` to include the shared formats from the same sealed set. Keep Docker local. The container runs by digest with networking disabled, receives inputs over a pipe and compares loopback HTTP responses against the SDK. It tests document conversion, previews, full JSON, HTML, Markdown, warnings and errors. Check the count of omitted inputs. Only TXT, CSV, TSV, JSON, JSONL, XML and basic DOCX without OCR belong to the lightweight profile. Agreement between builds cannot establish extraction accuracy on its own.

## Human accessibility check

In a separate session, choose a new practice folder outside the checkout. This command creates invented examples and a copy of the [screen-reader worksheet](screen_reader.md). It leaves the sealed documents untouched.

```powershell
python -I tests/quality/preflight.py --make-practice "C:\QA\practice-kit"
python app.py --port 8787
```

Open [the local workspace](http://127.0.0.1:8787/) and use the worksheet in the new folder. Test the invalid JSON, partial JSON Lines and complete CSV in order, then the two keyboard navigation examples. A human listener verifies the announcements. Stop the server with Ctrl+C.
