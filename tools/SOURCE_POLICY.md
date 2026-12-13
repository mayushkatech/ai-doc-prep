# AIDocPrep 1.0.1 full image source candidate

**Private review only.** Keep the tar files, working trees, private manifest,
image and build caches internal until the exact proposed distribution receives
clearance. This selection records engineering decisions. Counsel still needs to
assess coverage, notices, replacement rights and HEVC permissions.

## Reproduce the selection

Run these commands with Python 3.14 from a complete checkout and the original
private review directory. Use a fresh output directory for staging.

```sh
python tools/source_bundle.py stage --review output/review-v1.0.1 --output output/v101-engineering/sources
python tools/source_bundle.py verify --review output/review-v1.0.1 --output output/v101-engineering/sources
```

Both commands work offline. They check the image report, inventory, SBOM,
application source ZIP, base build record, notices, source lock, Debian
descriptors and Maven source JARs. They repeat the HEIF filter and match the
previously tested tree, including its toolchain and binary checksums. Use the
original checkout line endings for the HEIF recipe. A different image, lock,
recipe, compressed output or evidence set needs a new review.

The private `source-manifest.json` records the image ID, build commit, input
decisions, omissions, file hashes and numbered tar parts. Each part has a
basename, byte length and SHA-256. Verification regenerates the expected
manifest and tar bytes independently of the staged files. Each tar is at most
1 GiB. Unpack all parts together after verification. Retain the manifest
separately as an internal audit record.

## Contents and changes

* `aidocprep-build-inputs.zip` contains the project code, original Dockerfile,
  setup scripts, container recipes, checksums and notices from the build
  commit. Unpack it separately. See its `container/README.md`,
  `container/DISTRIBUTION.md` and `container/NATIVE.md` for build and
  replacement details. `base-build.txt` records the base image build history.
  The base image, compiler packages, binary tools, wheels and OCR models are
  separate inputs. Building the whole image requires those inputs.
* `licenses/` carries the extracted notices and inventory. `full.cdx.json`
  identifies the software and build pins. Preserve notices for all installed
  components, including those whose upstream archives are omitted here.
* `sources/debian/` retains 124 complete source versions, including OpenJDK,
  libwpd and Pandoc. `sources/pandoc/` adds GHC and all 171 Haskell source
  versions in the static dependency review. `sources/build/pandoc/` records
  the amd64 build. Keep every descriptor with all its declared original files
  and Debian patches. Use `dpkg-source -x` on the verified descriptor and
  follow `debian/rules` with the declared build dependencies. Check the
  intact archives for embedded fixtures and file-specific terms before any
  distribution. The full Noto font and Tesseract language data collections
  stay private. Review their installed notices and the Noto Debian packaging
  separately.
* `heif-filtered/` holds the replacement recipe, the original recipe, three
  filtered source archives, the Dockerfile, toolchain inventory and expected
  binary hashes. `CHANGES.json` lists 328 omitted media and fuzzing files.
  Follow `build/README.md` with the pinned tool wheels to compare the offline
  rebuild. Some upstream media tests need the private originals.
* `sources/native/geos/`, `sources/native/shapely-build/` and
  `sources/python/shapely/` belong together. Keep the CMake source, release
  workflow, Dockerfile, install script and Python interface. The Python
  directory also retains the complete certifi and tqdm source distributions.
* `sources/native/openblas/` and `sources/native/blas-build/` cover the
  OpenBLAS revision and build recipe. Review the upstream compiler, static
  runtime objects and GCC exception separately. The Debian GCC source covers
  the system package. The NumPy wheel uses a separate toolchain and requires
  its own provenance check.
* The build ZIP preserves the OpenCV packaging edits, ZXing reader-only
  modifications and Tika service and class filtering. See
  `licenses/java/tika/AIDocPrep/CHANGES.txt`. The installer removes ONNX
  Runtime demo datasets before committing the layer. The upstream archive
  with 887 model fixtures stays private. Additional Python, native and Maven
  archives stay in the private collection. The audit records the missing
  XMPCore source classifier separately.

## Review boundary

Check every inclusion and exclusion against the exact image, including bundled
native code, PDFium revision and dependencies, third-party assets and static
linkage. Recheck the source selection after any change. An approved collection
would also need recipient access and a separate download and checksum test.
These commands perform no upload or publication.
