# Private v1.0.1 source checks

Keep the full image, build tools, source archives and logs private. The
checks below provide evidence for review. They do not authorize publication.

## Prepare the local tools

Use a Linux/amd64 Docker engine, Python 3.14 on the host, the local image ID
recorded in `output/review-v1.0.1/image.json` and the original review tree.
Use the same checkout line endings as the archived HEIF build scripts.
The build tools are separate from the [proposed sources](SOURCE_POLICY.md).

Reuse the original compiler image if available. Its installed package list
must match `heif-filtered/toolchain.tsv` byte for byte. The following
PowerShell commands show the provisioning steps for a fresh machine. They
require network access. If Debian packages have changed, recover the archived
builder or use a matching package snapshot. Do not replace the reference
inventory to bypass a mismatch.

```powershell
@'
FROM python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e
RUN apt-get update && apt-get install -y --no-install-recommends cmake g++ make pkg-config && rm -rf /var/lib/apt/lists/*
WORKDIR /build
'@ | docker build -t aidocprep:heif-dev101 -

@'
FROM aidocprep:heif-dev101
RUN apt-get update && apt-get install -y --no-install-recommends dpkg-dev xz-utils bzip2 zstd patch && rm -rf /var/lib/apt/lists/*
'@ | docker build -t aidocprep:dpkg-source-101 -

python -m pip download --only-binary=:all: --no-deps --dest .scratch/heif101/cache packaging==26.4 setuptools==82.0.1 wheel==0.46.3
```

## Verify offline

From the checkout root, verify the staged archive against the review tree
and run the rebuild checks against the same inputs. The second command
compiles native code and extracts packages in parallel. Run it separately
from timing-sensitive OCR tests.

```powershell
python tools/source_bundle.py verify --review output/review-v1.0.1 --output output/v101-engineering/sources
python tools/rebuild_sources.py --review output/review-v1.0.1 --output output/v101-engineering/rebuild --wheels .scratch/heif101/cache --builder aidocprep:heif-dev101 --extractor aidocprep:dpkg-source-101
```

The rebuild command uses local image IDs, disables pulls and runs each
container with networking disabled. Inspect `rebuild.json`, `heif.log`,
`geos.log` and `dpkg-source.log` under the specified output directory.
The report records the candidate and both tool images. Require a successful
exit and `passed` set to `true`.

* **HEIF.** Regenerate the filtered source archives, compare their hashes
  and recipes to the review tree and check the three build wheels against
  `container/heif/inputs.json`. Compile in a clean builder. Compare the
  resulting pillow-heif wheel, libheif and libde265 SHA-256 values to
  `/usr/share/doc/aidocprep-heif/SHA256SUMS` from the candidate.
* **GEOS.** Build the shared libraries from the locked GEOS 3.14.1 archive.
  Copy the candidate's Shapely package into temporary storage and point its
  loader at both rebuilt libraries. Check the process memory map and the
  area of a rectangle. This demonstrates replacement with compatible
  binaries. It does not reproduce the upstream manylinux wheel.
* **Debian and Pandoc.** Verify the locked descriptors, originals, patches
  and Pandoc build record. Extract each source package with `dpkg-source -x`
  as an unprivileged user. Check `debian/rules` and the changelog version.
  The review tree has 126 Debian and 172 Pandoc dependency source sets.
  The proposed tar contains 124 and 172 respectively. The Noto fonts and
  Tesseract language sources remain in the private tree. The report counts
  applied quilt patches. The log also records legacy diffs. The extractor
  has no maintainer keyring, so it relies on the locked SHA-256 values.
  This check does not authenticate signatures or build the Debian binaries.

All three checks are narrower than a reproducible build of the full image.
