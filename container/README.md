# Linux containers

Use Docker with Linux x86-64 containers. The published lightweight image is v1.0.1 and runs offline. The local build examples below target the v1.3.0 development checkout on `main`. If you use the [v1.0.1 source ZIP](https://github.com/mayushkatech/ai-doc-prep/archive/refs/tags/docker-v1.0.1.zip), follow the [matching v1.0.1 build and launch commands](https://github.com/mayushkatech/ai-doc-prep/blob/docker-v1.0.1/container/README.md). The historical v1.0.0 tag predates the lean target.

| Edition | How to get it | HEIC decoding |
| --- | --- | --- |
| Lightweight workspace | Pull from GHCR, download the archive or build the default target | Absent |
| Additional readers with PDF, OCR and Office | Build locally with Docker Bake | Absent |
| Additional readers with HEIC | Explicit local build only | Enabled |

## Download the v1.0.1 lightweight image

Pull the Linux amd64 image from GitHub Container Registry and start it locally.

~~~sh
docker pull ghcr.io/mayushkatech/aidocprep-lean:1.0.1
docker run --rm --pull=never --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 ghcr.io/mayushkatech/aidocprep-lean:1.0.1
~~~

Open [the local workspace](http://127.0.0.1:8766). Keep the port on loopback because the workspace has no authentication. For a digest-pinned deployment, use `ghcr.io/mayushkatech/aidocprep-lean@sha256:cb7b176f9b636572837a8612e50d204ff6400b452da4f7d40c16e529e51a04ab` in both commands. Compare the pull digest with the `manifest` field in [image.json](https://github.com/mayushkatech/ai-doc-prep/releases/download/docker-v1.0.1/image.json). The compressed archive has its own checksum.

### Load the same image from a file

Download [the Linux amd64 Docker archive](https://github.com/mayushkatech/ai-doc-prep/releases/download/docker-v1.0.1/aidocprep-1.0.1-lean-linux-amd64.tar.gz) and [SHA256SUMS](https://github.com/mayushkatech/ai-doc-prep/releases/download/docker-v1.0.1/SHA256SUMS). Compare the archive's hash with the matching row before loading. Use `Get-FileHash .\aidocprep-1.0.1-lean-linux-amd64.tar.gz` in PowerShell or `sha256sum aidocprep-1.0.1-lean-linux-amd64.tar.gz` on Linux.

~~~sh
docker load -i aidocprep-1.0.1-lean-linux-amd64.tar.gz
docker run --rm --pull=never --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 aidocprep:1.0.1-lean
~~~

Open [the local workspace](http://127.0.0.1:8766). Bind the port only to loopback. The workspace has no authentication. All editions run as UID and GID 10001 and need temporary space in `/tmp`. Do not expose the port to a network.

## Default lightweight workspace

The default build supports TXT, CSV, TSV, JSON, JSONL, XML and basic DOCX including the demonstration. To try the v1.3.0 workspace, use Docker Buildx with BuildKit from the root of the [extracted main ZIP](https://github.com/mayushkatech/ai-doc-prep/archive/refs/heads/main.zip) or your current checkout. Stop any previous workspace before reusing port 8766.

```sh
docker build --network=none -t aidocprep:lean .
python container/lean.py verify aidocprep:lean
docker run --rm --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 aidocprep:lean
```

Open [the local workspace](http://127.0.0.1:8766) to see the edition, version and reader list. From v1.3.0, [GET /api/capabilities](http://127.0.0.1:8766/api/capabilities) returns the same information as JSON. The published 1.0.1 workspace has a generic upload hint, so check the seven supported formats above before choosing a file.

BuildKit needs network access to fetch the pinned builder, notices and XML wheel during the first build. The network flag disables networking for build commands. The final image starts from scratch. It contains the application, browser files, a subset of CPython, selected shared libraries, defusedxml and their notices. Its [component inventory](lean.json) records the SHA-256 pins. Run verification from the same checkout used for the build, including its line endings. The verifier inspects all saved layers in memory and tests HTTP conversions inside a read-only container with external networking disabled.

## Additional readers without HEVC

Use the **matching source ZIP** in the lightweight workspace's reader instructions. Starting with 1.3.0, release builds include the exact source commit in the `revision` field of `/api/capabilities`. If you already have that checkout, use it directly. Run this command in the project root on the host. It installs the pinned tools and fetches the checked OCR models and Office parser during the build. No host Python, Java or pre-existing `.runtime` directory is needed.

~~~sh
docker buildx bake -f container/readers.json
~~~

The first build needs internet access, several gigabytes of free disk space and time to compile the native readers. Once it completes, stop any previous workspace on port 8766 and start the local image.

~~~sh
docker run --rm --pull=never --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 aidocprep:readers-1.3.0
~~~

This adds PDF, Office, image and OCR readers including five OCR languages. HEIC input returns a dependency error. Convert the photo to PNG or JPEG first, or use the explicit local option below. Keep these additional-reader builds, their layers and their caches local while third-party redistribution is under review.

## Optional HEIC decoding for private local use

If you have the rights to use the decoder, select the separate target. It builds the pinned decoder libraries and Python binding into another local image. The lightweight and default readers images stay unchanged.

~~~sh
docker buildx bake -f container/readers.json readers-heic
docker run --rm --pull=never --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 aidocprep:readers-heic-1.3.0-private
~~~

## Original full workspace for local review

This optional target adds the full set of readers including HEIC. Keep it private pending legal clearance. Run the setup commands with `AIDOCPREP_RUNTIME` unset so that they populate `.runtime` in this checkout. They download model weights, language files and the Tika JAR to your computer. The full target also installs system packages and Python wheels during the build.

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

In a full Git checkout, run `python container/review.py aidocprep:check --output output/v102-private-check` to verify the SBOM and layers. Keep this directory separate from the v1.0.1 review package. With the 49 corpus files staged, `python tests/full_offline.py aidocprep:check` runs both naming modes in a separate read-only container without external networking.

## Distribution

See [the distribution checklist](DISTRIBUTION.md) for the lean image verification rules and the restrictions on the full target.

[Third-party notices](../THIRD_PARTY_NOTICES.md) identify the upstream works. Keep the full image, its cache and saved layers local. Both targets exclude development environments, tests, user documents, output and cached benchmark inputs. Both include the original Word demonstration used by the sample button.
