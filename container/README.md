# Local Linux containers

Use Docker with BuildKit and Linux x86-64 containers. Run these commands at the root of a current checkout or its source archive. The historical v1.0.0 tag predates the lean target.

## Default lightweight workspace

The default build supports text, CSV, TSV, JSON, JSONL, XML and basic DOCX documents including the demonstration. It supports workspace preview and export. Readers requiring optional packages, native helpers or OCR need the full build below. Both builds use the same interface, which also lists formats requiring extra dependencies.

```sh
docker build --network=none -t aidocprep:lean .
python container/lean.py verify aidocprep:lean
docker run --rm --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 aidocprep:lean
```

Open [the workspace](http://127.0.0.1:8766). Both targets run as UID and GID 10001 and use temporary space in `/tmp`. Bind the host port to loopback only. The workspace has no authentication.

BuildKit needs network access to fetch the pinned builder, notices and XML wheel during the first build. The network flag disables networking for build commands. The final image starts from scratch. It contains the application, browser files, a subset of CPython, selected shared libraries, defusedxml and their notices. Its [component inventory](lean.json) records the SHA-256 pins. Run verification from the same checkout used for the build, including its line endings. The verifier inspects all saved layers in memory and tests HTTP conversions inside a read-only container with external networking disabled.

## Full workspace for local use

This optional target adds the full set of readers. Run the setup commands with `AIDOCPREP_RUNTIME` unset so that they populate `.runtime` in this checkout. They download model weights, language files and the Tika JAR to your computer. The full target also installs system packages and Python wheels during the build.

```sh
python -m pip install PyYAML==6.0.4
python setup_ocr.py
python setup_tika.py
docker build --target full -t aidocprep:check .
docker run --rm --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 aidocprep:check
```

Allow enough memory for the source, OCR and spooled exports. This target includes Tesseract for English, Tamil, Hindi, Arabic and Indonesian, the English photographic OCR model, Apache Tika 3.4.0, OpenJDK 21 and libwpd tools. Both targets omit tiktoken and its vocabularies.

Verify a local text conversion without networking.

```sh
docker run --rm --read-only --tmpfs /tmp --network none aidocprep:check python -c "from aidocprep import convert; print(convert('note.txt', b'Hello')['elements'][0]['text'])"
```

### Full build inputs

The Dockerfile pins the Python base by digest and names exact versions for the system tools. The Debian repositories can replace packages and resolve different transitive system libraries over time. Recheck the package inventory for each build. If a version has retired, review its replacement and renew the pins. The Linux Python lock lists the SHA-256 of every downloaded runtime wheel, including transitive dependencies. OpenCV, pillow-heif and zxing-cpp are source builds. A plain pypandoc wrapper uses Debian Pandoc. Budget several minutes for native compilation. Regenerate it for the pinned base from the project requirements when changing a reader.

```sh
python -c "from pathlib import Path; Path('linux.txt').write_text(Path('requirements.txt').read_text().replace('pypandoc-binary==', 'pypandoc=='))"
docker run --rm -v "$PWD/linux.txt:/requirements.txt:ro" python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e python -m pip install --only-binary=:all: --ignore-installed --dry-run -r /requirements.txt --report - -q > report.json
python container/lock.py report.json > container/requirements.lock
```

In a full Git checkout, run `python container/review.py aidocprep:check` to verify the SBOM and layers. With the 49 corpus files staged, `python tests/full_offline.py aidocprep:check` runs both naming modes in a separate read-only container without external networking.

## Distribution

See [the distribution checklist](DISTRIBUTION.md) for the lean image verification rules and the restrictions on the full target.

[Third-party notices](../THIRD_PARTY_NOTICES.md) identify the upstream works. Keep the full image, its cache and saved layers local. Both targets exclude development environments, tests, user documents, output and cached benchmark inputs. Both include the original Word demonstration used by the sample button.
