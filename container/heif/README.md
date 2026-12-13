# HEIC reader in the full Linux image

The application reads HEIC through pillow-heif 1.9.0 (BSD-3-Clause). The
builder compiles the extension from the unmodified PyPI source distribution.
Upstream wheel notices about bundled encoders describe the upstream binary
distribution. Our wheel links to separate shared libraries and includes no
private codec libraries.

The image uses libheif 1.23.7 and libde265 1.1.3 under GNU LGPL version 3.
Their upstream COPYING files, attribution, the LGPL and the incorporated GPL
text accompany this file. The pillow-heif license is in its Python distribution
metadata. The HEVC decoder is enabled. There is no x265, other HEVC encoder or
dynamic plugin loading in this build of libheif. The built-in mask handler
does not encode HEVC. The project makes no warranty or grant of codec patent
rights. Review patent requirements for the intended distribution separately.

## Build and source delivery

Run `docker build --target heif -t aidocprep:heif .` from a reviewed checkout.
The build uses the Python base and compiler packages in the Dockerfile,
fetches the SHA-256 pinned inputs in `inputs.json` and compiles without network
access. The full target copies only `/out` and checks the resulting extension
and libraries. Tests that generate HEIC inputs need an independent encoder
outside the distributed image.

Keep the original archives in the builder's `/sources` private. The
pillow-heif source includes test photos with a Nokia copyright statement in
`tests/images/heif_other/nokia/COPYRIGHT.txt` and no redistribution grant
in that file. The libheif archive also carries example, test and fuzzing
media. These inputs do not enter the reader or its installed libraries.

To prepare a review copy run
`python container/heif/repack.py PRIVATE_DIRECTORY NEW_DIRECTORY`.
The input may be the source collection from `container/sources.py` or a
flat directory of the three verified upstream archives. The command omits
image files, the libde265 logo and the libheif fuzzing corpus. It keeps
source files, build scripts and notices. The media-dependent upstream
tests need the original archives. The output contains these records.

* `CHANGES.json` identifies original inputs, omissions and repacked hashes.
* `upstream-recipe/` preserves the original recipe and repack script.
* `build/` contains the same recipe with offline archive pins.
* `sources/` holds the three repacked archives for review.

To verify the review copy, start from the Dockerfile's heif stage after
installing its build dependencies. Place the generated `build/` and
`sources/` directories at `/build` and `/sources`, and the three pinned build
tool wheels from `inputs.json` at `/tools`. Run `python build.py compile` from
`/build` without network access in this fresh builder. Compare the resulting
`/sources/SHA256SUMS` with the exact image's
`/usr/share/doc/aidocprep-heif/SHA256SUMS` to verify all three binaries.
Include the matching Dockerfile, toolchain inventory and artifact hashes in
the reviewed source collection. Check the contents and availability of that
collection before distribution.

## Replacing the libraries

Users may modify and replace these libraries and reverse engineer the combined
work to debug those modifications. Build interface-compatible shared objects
with the same SONAMEs, `libheif.so.1` and `libde265.so.0`. Place the replacement
files in a local directory and mount it read-only in the full container, e.g.
`-v "$PWD/replacement:/replacement:ro" -e LD_LIBRARY_PATH=/replacement`.
No rebuild of the application or wheel is necessary. The build check loads
alternate copies from a temporary path in a fresh process and verifies the
mapped paths. This check is not run on application startup.
