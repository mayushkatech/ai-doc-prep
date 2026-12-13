# Native code in the full Linux image

This review covers the x86-64 Python readers and their bundled libraries.
The [distribution guide](DISTRIBUTION.md) covers the base system, Java, OCR
and release checks. [sources.lock](sources.lock) records source hashes. Keep
the original package notices and the [supplementary notices](../licenses/native/NOTICE.txt)
in the image. Recheck the actual libraries and their linkage after any wheel change.

## Reader builds

- **ZXing-C++ 3.2.0.post1.** AIDocPrep calls `read_barcode`. The general-purpose
  wheel includes Zint writers, including routines with additional licensing terms.
  The [builder](zxing/build.py) verifies [its inputs](zxing/inputs.json), removes
  Python writer bindings from the [upstream source](https://pypi.org/project/zxing-cpp/3.2.0.post1/),
  and compiles with `ZXING_WRITERS=OFF` and network access disabled. It rejects
  writer APIs and Zint symbols and decodes a synthetic EAN-13. Preserve the
  Apache-2.0 license, modification notice and the notices for nanobind, robin_map
  and [libzueci](https://sourceforge.net/projects/libzueci/).
- **Shapely 2.2.0.** Keep `LICENSE.txt` and `LICENSE_GEOS`. Its wheel loads
  GEOS 3.14.1 and the C API 1.20.5 from `shapely.libs`. The [upstream build](https://github.com/shapely/shapely/blob/229c71f7128713b37201f3c77336d32b52467454/ci/Dockerfile)
  builds the [GEOS archive](https://libgeos.org/usage/download/) with CMake in
  Release mode. The source SHA-256 also matches [Buildroot's independent record](https://lists.busybox.net/pipermail/buildroot/2026-January/794643.html).
  Keep the `native/geos` and `native/shapely-build` inputs together. The latter
  includes the Linux Dockerfile and workflow absent from the GitHub source tarball.
  Preserve compatible library replacement and debugging rights under
  [LGPL 2.1 section 6](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html).

## Bundled libraries

| Installed component | Evidence and scope |
| --- | --- |
| NumPy 2.5.5 | Keep all licenses, including GPLv3 and the GCC runtime exception. See the OpenBLAS comparison below. |
| pypdfium2 5.15.2 | Preserve both `LICENSES` and `BUILD_LICENSES`. The [branch 8149 source](https://pdfium.googlesource.com/pdfium/+/6688c576fd851f4159c6fae39396da50939de110/) is a candidate snapshot. See the build details below. |
| ONNX Runtime 1.32.0 | The runtime reports `fab30a4`, matching [the release commit](https://github.com/microsoft/onnxruntime/tree/fab30a46491a40f5e4c968b80e8a59acbbb91b53). Keep `LICENSE` and `ThirdPartyNotices.txt`. The package stage removes the three unused demo models in the install layer. The upstream source tarball includes 887 ONNX files including those demos. Keep that archive private pending separate review. |
| Pillow 13.0.0 | Keep the entire composite license, including the codec, font, compression and X11 notices. See the Linux feature check below. |
| CFFI, PyYAML and lxml | The [CFFI Linux recipe](https://github.com/python-cffi/cffi/blob/fd33e7700f0ebafe6f30bd5053f13327221b77a2/.github/workflows/ci.yaml) builds static libffi 3.4.6 with the observed `cffistatic_ffi_call` symbol. PyYAML reports [LibYAML 0.2.6](https://github.com/yaml/libyaml/tree/fc96aa689026e314f2177e69a2903ef045aec571). lxml reports libxml2 2.14.6 and libxslt 1.1.43. Preserve both lxml license files. |
| cryptography and rpds-py | The backend reports [OpenSSL 4.1.1](https://github.com/openssl/openssl/releases/tag/openssl-4.1.1). The source inventory includes the 50 distinct registry packages from both source distributions' Cargo locks, checked against Cargo checksums. This includes build-only crates. The supplementary notices record the license options used. |
| Other extensions | Retain the package notices for charset-normalizer, protobuf and pyclipper. The pyclipper source includes Angus Johnson's Clipper 6.4.2 under [Boost 1.0](https://www.boost.org/LICENSE_1_0.txt). |

## Verify private build evidence

Use an isolated Python 3.11+ environment, Docker and libarchive's `bsdtar`
(Windows includes it as `tar`). Supply the private source cache from
[the distribution guide](DISTRIBUTION.md). The first run downloads pinned
inputs into the output directory. Add `--offline` for subsequent runs.
Keep that directory private. It contains upstream binaries and notices.

```sh
python -m pip install pypi-attestations==0.0.32 sigstore==4.6.0
python tools/native_provenance.py --image "$image" --signatures \
    --sources output/review-v1.0.1/sources --output output/v101-engineering/native
python -m unittest tests.test_native_provenance
```

The [checker](../tools/native_provenance.py) resolves a local image ID, runs
the probe read-only without network access, and compares the installed files
with the [pinned inputs](../tools/native-provenance.json). The reviewed build
matched 47 shared objects, 55 license files and PDFium's version metadata.
Check `report.json` for the candidate's `image_id`, `passed` and all four
`signature_verified` values. Omitting `--signatures` only checks hashes and
publication metadata. The signed check uses the verifier's local trust roots
and validates the publisher, wheel digest, workflow commit and run URI.
[PyPI publication attestations](https://docs.pypi.org/attestations/)
identify the publisher. They do not trace individual compiler invocations.
Passing these comparisons leaves the full image private pending legal review.

### PDFium

The [publishing workflow](https://github.com/pypdfium2-team/pypdfium2/actions/runs/42640517128)
and [5.15.2 release](https://github.com/pypdfium2-team/pypdfium2/tree/a618c900bc03ab071e5ee8aea3c196a935cfa8a7)
have identical `setupsrc/base.py` and `.github/workflows/main.yaml`. The
[toolchained builder](https://github.com/pypdfium2-team/pypdfium2/blob/a618c900bc03ab071e5ee8aea3c196a935cfa8a7/setupsrc/build_toolchained.py)
defaults to pin 8149 and a minimal checkout. The wheel reports
`159.0.8149.0`, `sourcebuild-toolchained`, no feature flags and a null hash.
The [version writer](https://github.com/pypdfium2-team/pypdfium2/blob/a618c900bc03ab071e5ee8aea3c196a935cfa8a7/setupsrc/_build_helpers.py)
deliberately omits the hash for numbered builds.

The [Linux build job](https://github.com/pypdfium2-team/pypdfium2/actions/runs/42640517128/job/129240809046)
used branch 8149 and reported version 159.0.8149.0. The check requires
[that Chromium version's dependency list](https://chromium.googlesource.com/chromium/src/+/159.0.8149.0/DEPS)
and the recorded [branch head](https://pdfium.googlesource.com/pdfium/+/refs/heads/chromium/8149)
to agree on `6688c576fd851f4159c6fae39396da50939de110`. All 5,251 regular files in
the locked mirror matched Google's archive in the initial review. The checker
compares the locked [DEPS](https://pdfium.googlesource.com/pdfium/+/6688c576fd851f4159c6fae39396da50939de110/DEPS)
with Google's copy and records 41 top-level Git pins and their conditions.
These include build tools and optional checkouts such as V8 and Skia, which
the minimal configuration disables. This list excludes recursive manifests
and downloaded tool binaries. To establish the historical checkout exactly,
obtain the builder's resolved revision log or rebuild from pinned sources
and repeat the image review.

### NumPy and the Fortran runtime

The [OpenBLAS Linux build job](https://github.com/MacPython/openblas-libs/actions/runs/39048610721/job/117442315051)
records the OpenBLAS checkout, GCC and GFortran 14.2.1-11 and the static
runtime object selection. Preserve the job log with the wheel provenance
and review the upstream compilation process separately.

The NumPy wheel's OpenBLAS library and the published
[scipy-openblas64 0.3.34.237.2 wheel](https://pypi.org/project/scipy-openblas64/0.3.34.237.2/)
match byte-for-byte in their ELF `.text`, `.rodata` and `.data` sections.
The [build recipe](https://github.com/MacPython/openblas-libs/tree/596ed7c42625e6a85b03cd1112b019d2e4c4b350)
pins [OpenBLAS](https://github.com/OpenMathLib/OpenBLAS/tree/1ad90fb122f1e5d06646c40d807c7d48f38f7d9b).
The [selection script](https://github.com/MacPython/openblas-libs/blob/596ed7c42625e6a85b03cd1112b019d2e4c4b350/tools/gfortran_compat.sh)
uses two objects from the compiler's static archive. For both
`pow_r4_i8.o` and `pow_r8_i8.o`, the checker matches the installed code
against [AlmaLinux 8 GCC Toolset 14](https://repo.almalinux.org/almalinux/8/AppStream/x86_64/os/Packages/)
14.2.1-11, excluding only the three four-byte PC-relative relocations per
object. The [string concatenation routine](https://github.com/MacPython/openblas-libs/blob/596ed7c42625e6a85b03cd1112b019d2e4c4b350/tools/gfortran_compat.c)
is a separate LAPACK-derived implementation. The installed library has no
dynamic libgfortran or libquadmath dependency.

The private inputs include the upstream GCC 14.2.0 power routines as references
for the [runtime exception](https://spdx.org/licenses/GCC-exception-3.1.html).
The compiler markers identify Red Hat 14.2.1-11 and 8.5.0-28. Debian GCC sources
cover the system packages separately. Have the reviewer assess eligible
compilation under the exception. Proving the full upstream compilation
process would require toolchain and plugin records from the builder.

### Pillow and Adobe XMPCore

The [Pillow recipe](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/.github/dependencies.json)
and runtime feature versions are recorded separately. The checker compares
all 18 libraries in `pillow.libs` and eight extension modules against the
wheel. On Linux the font extension loads Debian FriBidi 1.0.16 at runtime.
The recipe lists 1.0.17. Little CMS reports 2.19 for the
2.19.1 recipe. The checker also verifies the composite license. The build
scripts alone do not supply source archives for every optional codec.

All 59 Adobe classes in the reduced Tika JAR match
[XMPCore 6.1.11 on Maven Central](https://repo.maven.apache.org/maven2/com/adobe/xmp/xmpcore/6.1.11/).
The checker verifies the full XMPCore notice inside Tika's `META-INF/LICENSE`.
Keep this [BSD-3-Clause](https://spdx.org/licenses/BSD-3-Clause.html) notice
with the binary. The [POM](https://repo.maven.apache.org/maven2/com/adobe/xmp/xmpcore/6.1.11/xmpcore-6.1.11.pom)
references Adobe's corporate source repository. Maven Central provides no
source classifier for this version. Record this as a binary provenance check.

## Check replacement of the GEOS C library

Run this test against the candidate image ID. It copies Shapely into temporary
storage, changes one version marker in the copied C library, and checks which
library the loader used. The original binary and image stay unchanged.

```sh
docker run --rm -i --network none --read-only --user 10001:10001 \
    --tmpfs /tmp:exec,mode=1777 --entrypoint python "$image" - <<'PY'
import ctypes, os, shutil, sys, sysconfig
from pathlib import Path

site = Path(sysconfig.get_path("platlib"))
test = Path("/tmp/geos-test")
for package in ("shapely", "shapely.libs"):
    shutil.copytree(site / package, test / package)
lib, = (test / "shapely.libs").glob("libgeos_c-*.so.*")
raw = lib.read_bytes()
assert raw.count(b"3.14.1-CAPI-") == 1
lib.write_bytes(raw.replace(b"3.14.1-CAPI-", b"3.14.2-CAPI-"))
sys.path.insert(0, str(test))
import shapely

maps = [s.split()[-1] for s in Path("/proc/self/maps").read_text().splitlines() if "/libgeos" in s]
assert str(lib) in maps and all(s.startswith(str(test)) for s in maps)
c_api = ctypes.CDLL(str(lib), mode=os.RTLD_NOLOAD)
c_api.GEOSversion.restype = ctypes.c_char_p
assert c_api.GEOSversion().startswith(b"3.14.2-")
assert shapely.box(0, 0, 3, 4).area == 12
PY
```

The check passed in the local packages stage. Repeat it on each final build.
This test covers loading a compatible replacement. Source completeness, public
access and the terms of the intended distribution need separate review.
