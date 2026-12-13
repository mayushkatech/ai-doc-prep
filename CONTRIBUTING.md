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

Use a Git checkout for development. A normal clone includes historical audit ledgers. For a smaller working tree, start with this shallow, sparse clone and select the source, browser and regression fixtures. Use a remote containing the revision you want to test.

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/mayushkatech/ai-doc-prep.git
cd ai-doc-prep
git sparse-checkout set aidocprep container parsers web tests/fixtures tests/parity tests/quality tests/compatibility
```

Git includes files in the root and directly under `tests/`. Run `git sparse-checkout disable` to restore the full tree before auditing release contents. A shallow clone still needs `git fetch --unshallow` for earlier history.

Create and activate a [Python 3.14 environment](README.md#quick-start) on Windows or Ubuntu. Run these commands from the checkout root. Test requirements include the workspace dependencies. Use Node.js 24 for the JavaScript check.

```sh
python -m pip install -r requirements-test.txt
python -m aidocprep.tokenizer
python -m pip check
python -m unittest discover -s tests -v
node --check web/workspace.js
```

Read the skip reasons. For live tests, follow [OCR and legacy setup](README.md#ocr-and-legacy-documents) and check `tesseract --list-langs` for `eng`, plus `java -version` and `javac -version`. Multilingual rendering needs Pillow with RAQM and either Nirmala UI or Noto Sans Tamil and Devanagari. If needed, set `AIDOCPREP_TEST_FONTS` to the folder containing `NotoSansTamil-Regular.ttf` and `NotoSansDevanagari-Regular.ttf`. WordPerfect 4.2 tests require `wpd2text`.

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

For the [49-document corpus](README.md#public-document-corpus), start `python app.py --port 8765` with the full runtime. In another activated shell run the following. The first command fetches missing public inputs, checks their hashes and converts them under their original names. The second uses the same extensionless name for every file. This tests detection without filename hints and does not anonymize content.

```sh
python tests/verify_corpus.py --port 8765 --fetch
python tests/verify_corpus.py --port 8765 --anonymous
```

The cache is under `.runtime/corpus/files/` in the checkout. Omit `--fetch` on later runs. Use `--non-pdf` to limit the check to the 48 non-PDF samples. Record the pass count and investigate each difference separately for each naming mode.

## Rehearse an SDK release

Start with a clean, full checkout at the commit under review. Use Python 3.14 and a JDK with `java` and `javac` on `PATH`. The version must match `pyproject.toml`, the newest [changelog entry](CHANGELOG.md) and the [third-party notices](THIRD_PARTY_NOTICES.md).

```sh
git status --short --branch
git rev-parse HEAD
python -m pip install build -r requirements-test.txt
python -m aidocprep.tokenizer
python -m pip check
python setup_tika.py
python release.py 1.0.0
```

The command builds in a fresh directory, checks both archives against the expected sources, metadata and notices, verifies the [eight historical ledgers](tests/audits/README.md) and runs the isolated installation tests. It leaves `dist/` untouched. A successful run creates `output/aidocprep-1.0.0-<full-commit-SHA>/` with the wheel, source distribution, license, notices, `RELEASE_NOTES.md` and `SHA256SUMS`. The notes identify the tested commit and platform. Move the previous candidate to a safe location before repeating a run at the same commit.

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
