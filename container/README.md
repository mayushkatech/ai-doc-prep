# Local Linux container

This image runs the full browser workspace on Linux x86-64. Install Docker with Linux containers and use a checkout of the release. The JAR, trained data and photographic model are downloaded only by the setup commands. Run them from the repository root with AIDOCPREP_RUNTIME unset so that they populate .runtime in that checkout.

```sh
python setup_ocr.py
python setup_tika.py
docker build -t aidocprep:check .
docker run --rm --read-only --tmpfs /tmp -p 127.0.0.1:8766:8765 aidocprep:check
```

Open [the workspace](http://127.0.0.1:8766). The server binds to container interfaces only when invoked with `--container`. Publish on host loopback as shown. The native launcher still listens on 127.0.0.1. The workspace has no authentication. Avoid publishing it on a shared network.

The process runs as UID and GID 10001. Conversion uses temporary space in /tmp. Allow enough memory for the source, OCR and spooled exports. The image includes Tesseract for English, Tamil, Hindi, Arabic and Indonesian, the English photographic OCR model, Apache Tika 3.4.0, OpenJDK 21 and libwpd tools. Chunk export is an optional SDK and command-line feature. The workspace image omits tiktoken and its vocabularies.

Verify a local text conversion without networking.

```sh
docker run --rm --read-only --tmpfs /tmp --network none aidocprep:check python -c "from aidocprep import convert; print(convert('note.txt', b'Hello')['elements'][0]['text'])"
```

## Build inputs

The Dockerfile pins the Python base by digest and names exact versions for the system tools. The Debian repositories can replace packages and resolve different transitive system libraries over time. Recheck the package inventory for each build. If a version has retired, review its replacement and renew the pins. The Linux Python lock lists the SHA-256 of every selected wheel, including transitive dependencies. Regenerate it for the pinned base from the project requirements when changing a reader.

```sh
docker run --rm -v "$PWD/requirements.txt:/requirements.txt:ro" python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e python -m pip install --only-binary=:all: --ignore-installed --dry-run -r /requirements.txt --report - -q > report.json
python container/lock.py report.json > container/requirements.lock
```

Run `python tests/verify_corpus.py --port 8766` against the running image with the public corpus staged. Repeat with `--anonymous`. Capture the base digest, `docker image inspect aidocprep:check`, `docker run --rm aidocprep:check dpkg-query -W` and `docker run --rm aidocprep:check python -m pip list` with your release evidence.

## Local use and distribution

The [1.0.0 image review](DISTRIBUTION.md) records the inspected build, remaining source and licensing gaps, and checks for a new image. Build locally from a checkout. The release does not include a prebuilt image.

[Third-party notices](../THIRD_PARTY_NOTICES.md) identify dependencies and assets under review. The build allowlist excludes developer environments, tests, user documents, generated output and cached corpus files. It includes the bundled Word demonstration used by the sample button. The runtime checks the exact JAR and model digests during the offline build step. Keep the image local. Before distributing an image, review the actual layers, notices, embedded tools, models, demonstration and source-access arrangements. Debian package names and versions can be matched to [Debian Sources](https://sources.debian.org/) and the [Snapshot archive](https://snapshot.debian.org/). Retain matching source, build instructions and licenses for any distribution requiring them. A package list alone is insufficient.
