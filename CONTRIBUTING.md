# Contributing to AIDocPrep

Report suspected vulnerabilities [privately](SECURITY.md). For ordinary conversion problems, [open an issue](https://github.com/mayushkatech/ai-doc-prep/issues) with the version or commit, OS, Python version, reader settings, relevant tool versions and the smallest synthetic input you can make. Include expected and actual status, error code or warning and the affected element. Keep original documents, private text, filenames, paths, screenshots and exports local.

## Example bug report

**TXT beginning with BM is mistaken for a bitmap.** Reproduced on Windows with Python 3.14.5 at `9d99dac`, with only TXT enabled and OCR off. The original import works in that checkout and in 1.0.

```python
from converter import ParseError, create_converter

reader = create_converter("txt", ocr="off", preview=False)
try:
    print(reader.convert("notes.txt", b"BMO project notes"))
except ParseError as error:
    print(error.code, error.fmt)
```

Expected a complete TXT document with one paragraph containing `BMO project notes`. The older reader returned `unsupported bmp`. Version 1.0 returns the expected paragraph. Use this fixed case as a model for a new report.

## Set up a checkout

Use a shallow checkout of current main to work with the reviewed fixtures and public audit ledgers. The v1.0.0 tag and earlier commits still contain older test documents and audit examples with unresolved rights or privacy questions. Avoid redistributing a clone with history, a Git bundle or an archive made from an entire working directory.

```sh
git clone --depth 1 --single-branch --no-tags --branch main https://github.com/mayushkatech/ai-doc-prep.git
cd ai-doc-prep
```

Create and activate a [Python 3.14 environment](README.md#quick-start) on Windows or Ubuntu. Run these commands from the checkout root. Test requirements include the workspace dependencies. Use Node.js 24 for the JavaScript check.

```sh
python -m pip install -r requirements-test.txt
python -m aidocprep.tokenizer
python -m pip check
python -m unittest discover -s tests -v
node --check web/workspace.js
```

Read the skip reasons. For live tests, follow [OCR and legacy setup](README.md#ocr-and-legacy-documents) and check `tesseract --list-langs` for `eng`, plus `java -version` and `javac -version`. Multilingual rendering needs Pillow with RAQM and either Nirmala UI or Noto Sans Tamil and Devanagari. If needed, set `AIDOCPREP_TEST_FONTS` to the folder containing `NotoSansTamil-Regular.ttf` and `NotoSansDevanagari-Regular.ttf`. WordPerfect 4.2 tests require `wpd2text`.

CI runs the workspace checks on Ubuntu with Chrome. To run them locally, use an installed copy of Chrome and `python -m pip install playwright==1.66.0`. They start temporary loopback servers and exercise upload selection, keyboard navigation, UTF-8 preview boundaries, reader guidance and OCR review.

```sh
python tests/quality/workspace_upload.py
python tests/quality/workspace_ocr.py
```

## A small first contribution

Add a second case to `TextFormats` in [test_formats.py](tests/test_formats.py) to cover a blank line between paragraphs after a BM prefix. This example checks both text and element order.

```python
def test_bmp_initials_with_windows_line_breaks(self):
    doc = convert("notes.txt", b"BM first\r\n\r\nSecond")
    self.assertEqual(doc["format"], "txt")
    self.assertEqual([(e["id"], e["text"]) for e in doc["elements"]],
                     [("e1", "BM first"), ("e2", "Second")])
```

Run `python -m unittest discover -s tests -p test_formats.py -k bmp_initials -v` to exercise both cases. For a bug fix, reproduce the failure first and keep the fix and its test together. In your pull request, describe the behavior change, checks run and skips. Check `git diff --check` and exclude downloaded assets, caches and conversion output. Review [third-party notices](THIRD_PARTY_NOTICES.md) before proposing a fixture.

For reader changes, follow the [development scorecard and large-document benchmark](tests/quality/README.md). Compare matching input hashes and record the runtime, missing fonts, skips and unrun cases. The scorecard covers synthetic examples only.

## Optional package and corpus checks

The installation tests build on the JDK and Tika setup above. First run `python -m pip install build` and `python -m build` in a full checkout. Then enable the fresh-environment tests in a separate activated shell. They install the local wheel and source distribution and can download dependencies.

**PowerShell**

```powershell
$env:AIDOCPREP_TEST_INSTALL = "1"
python -m unittest discover -s tests -p test_package_install.py -v
```

**Ubuntu**

```bash
AIDOCPREP_TEST_INSTALL=1 python -m unittest discover -s tests -p test_package_install.py -v
```

For the [49-document corpus](README.md#public-document-corpus), start `python app.py --port 8765` with the full runtime. In another activated shell run the following. The setup command fetches missing public inputs after you choose to run it. The verifier checks original names first and then uses the same extensionless name for every file. This tests detection without filename hints and does not anonymize content.

```sh
python tests/fetch_corpus.py
python tests/fetch_corpus.py --check
python tests/verify_corpus.py --port 8765
python tests/verify_corpus.py --port 8765 --anonymous
```

The cache is under `.runtime/corpus/files/` in the checkout. Review the source terms in [the manifest](tests/corpus_sources.json) and [notices](THIRD_PARTY_NOTICES.md) before fetching. To restrict setup to specific samples, pass their names to `tests/fetch_corpus.py`. The verifier also accepts `--fetch` for compatibility. For numbered cases, follow the [benchmark setup](tests/parity/README.md). Use `--non-pdf` to limit the check to the 48 non-PDF samples. Record the pass count and investigate each difference separately for each naming mode.

## Prepare the lightweight Docker release

From a clean checkout on `main`, run `python tools/lean_release.py build output/lean-release-1.0.2` with Docker Buildx and a Linux amd64 engine. The tool uses the committed source archive, exports the lean target and loads the local tag `aidocprep:1.0.2-lean` for offline checks. It rejects other tags, extra blobs and unexpected files. It does not publish. Reserve that local tag for the candidate.

Record the archive SHA-256 independently. Run `python tools/lean_release.py verify output/lean-release-1.0.2 --sha256 ORIGINAL_ARCHIVE_SHA256` at the build commit. In a separate change, update `VERSION`, `MANIFEST` and `ARCHIVE_SHA256` in `.github/workflows/publish-lean.yml` together. Run `python tools/lean_release.py check-pins output/lean-release-1.0.2` to compare the workflow, archive and image report offline. Repeat the build and refresh all three values if the candidate changes.

After release authorization, point the Docker-specific tag at the build commit recorded in `image.json`, keep the SDK's latest release separate and upload only the six files in that output directory. Download them without credentials to a fresh directory, then run `python tools/lean_release.py verify output/lean-download-1.0.2 --sha256 ORIGINAL_ARCHIVE_SHA256` at that same build commit, using the trusted local archive hash. For [additional readers](container/README.md#additional-readers-without-hevc) use `python tools/public_image_check.py aidocprep:readers-1.0.2` and `python tests/test_public_heic.py --readers aidocprep:readers-1.0.2`. Keep those builds local.

To publish the verified lightweight archive to GitHub Container Registry, run [Publish verified lightweight Docker image](https://github.com/mayushkatech/ai-doc-prep/actions/workflows/publish-lean.yml) manually on `main`. It copies the pinned manifest to the dedicated `aidocprep-lean` package and verifies a pull. For a new release, review the version, archive checksum and manifest digest together before updating the workflow. Keep the full image, local readers and build caches out of this package. Visibility applies to the entire package.

On first publication, check the complete version list before making the lightweight package public in GitHub's package settings. The final job verifies a signed-out pull of the versioned tag on a fresh runner. Compare its digest with `image.json` from the Docker release.

## Rehearse the full image privately

For the current build, follow the [local review instructions](container/README.md#original-full-workspace-for-local-review). Keep the image and generated evidence private pending legal clearance. CI checks the hold and tests the transfer with synthetic files.

The [v1.0.1 full image procedure](https://github.com/mayushkatech/ai-doc-prep/blob/v1.0.1/tools/FULL_RELEASE.md) covers source selection, offline replacement checks, native signatures and local OCI rehearsal for the pinned v1.0.1 review. Replay it only with the matching checkout and original inputs. Keep that evidence separate from the new build.

## Rehearse an SDK release

Start with a clean, full checkout at the commit under review. Use Python 3.14 and a JDK with `java` and `javac` on `PATH`. The version must match `pyproject.toml`, the newest [changelog entry](CHANGELOG.md) and the [third-party notices](THIRD_PARTY_NOTICES.md).

```sh
git status --short --branch
git rev-parse HEAD
python -m pip install build -r requirements-test.txt
python -m aidocprep.tokenizer
python -m pip check
python setup_tika.py
python release.py 1.0.2
```

The command builds in a fresh directory, checks both archives against the expected sources, metadata and notices, verifies the [eight public audit ledgers](tests/audits/README.md) and runs the isolated installation tests. It leaves `dist/` untouched. A successful run creates `output/aidocprep-1.0.2-<full-commit-SHA>/` with the wheel, source distribution, license, notices, `RELEASE_NOTES.md` and `SHA256SUMS`. The notes identify the tested commit and platform. Move the previous candidate to a safe location before repeating a run at the same commit.

Run the [upgrade and rollback checks](tests/compatibility/README.md) with the wheel in the candidate directory. Test both published baselines, 1.0.0 and 1.0.1, in separate runs.

From the candidate directory, run `sha256sum -c SHA256SUMS` on Ubuntu. In PowerShell use the following to check every listed file.

```powershell
Get-Content SHA256SUMS | ForEach-Object {
    $expected, $name = $_ -split "  ", 2
    if ((Get-FileHash -LiteralPath $name -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) {
        throw "Checksum mismatch for $name"
    }
}
```

The manual [prerelease workflow](.github/workflows/prerelease.yml) uses the same command. Leave the workflow artifact upload off unless the maintainer authorizes that upload. Even a temporary workflow artifact may be publicly accessible. Neither path creates tags or publishes a release.

Before distribution, attach the tested SHA, checksums, platform results, skips, corpus and browser checks and known limitations to the review. Require successful hosted CI on Windows and Ubuntu at that commit. Reconcile each archive with the notices and resolve any holds affecting it. Git snapshots and runtime bundles need separate review. Obtain maintainer authorization for each tag and each external upload. See the [compatibility policy](README.md#compatibility-and-upgrades) for the two-way upgrade rehearsal. Record [independent qualification](tests/quality/README.md#release-holdout) separately from development results.

### Publish the reviewed files

The release source ZIP and tarball use the exclusions in `.gitattributes`. Compare both hosted downloads with `git archive` at the reviewed commit before tagging, then verify the tagged downloads. Keep test materials, local caches and prebuilt images out of release uploads. Attach the six files produced by `release.py` to the GitHub release and verify their bytes after download.

For PyPI, configure a [trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for project `aidocprep`, repository `mayushkatech/ai-doc-prep`, workflow `publish.yml` and environment `pypi`. After the GitHub release is public, run [Publish verified SDK to PyPI](.github/workflows/publish.yml) from `main`. Enter the version without the leading `v` and the lowercase SHA-256 of the reviewed local `SHA256SUMS` file. The workflow verifies and uploads only the existing wheel and sdist. Confirm that both hashes on PyPI match the release.

## License review and software bills of materials

The [weekly dependency report](https://github.com/mayushkatech/ai-doc-prep/actions/workflows/dependency-report.yml) compares direct SDK and test pins with PyPI metadata. It creates no branches and changes no pins. Check compatibility and review notices before adopting updates. Dependabot alerts track known vulnerabilities separately.

Run `python tools/license_check.py` from a complete checkout after staging newly reviewed assets. The offline check reads the tracked file list, verifies notices and file hashes, compares dependency pins to [external declarations](tools/external-licenses.json) and checks three [CycloneDX 1.6](https://cyclonedx.org/docs/1.6/json/) inventories. The release rehearsal and GitHub Actions use the same check. CI also builds the lightweight image and inspects its contents. A passing check cannot establish authorship or grant permission for a new asset.

1. For new input data, prefer an original, inspectable recipe. Record provenance, license, notice and any modifications. Review metadata and embedded files before committing. Where rights are unclear, keep only a pinned retrieval recipe and fingerprints. Keep original downloads and conversion output out of Git.
2. Add reviewed assets and SHA-256 values to [reviewed-assets.json](tools/reviewed-assets.json). Hash exact bytes for binaries and upstream notices. Entries marked `text` normalize CRLF to LF. A changed checksum needs another review. Run `python -m unittest discover -s tests -p test_license_policy.py` for the privacy and inventory checks.
3. For changed dependencies, inspect the actual version and bundled components, including compiled libraries, notices and model data. Update the versioned license groups, package requirements and applicable notices. The external inventory records declared terms for separate installations. These do not grant permission to ship the full environment.
4. For changes to the lightweight runtime, verify [the image manifest](container/lean.json), notice hashes, component sources and image contents as described in [the distribution guide](container/DISTRIBUTION.md). Run `python tools/license_check.py --write` only after review. Inspect and stage the updated files under `sbom/`, then rerun the check without flags. The generator never approves a new asset hash.
