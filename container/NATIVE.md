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
| NumPy 2.5.5 | Keep the entire licenses directory. Its OpenBLAS 64-bit integer build identifies [scipy-openblas64 0.3.34.237.2](https://pypi.org/project/scipy-openblas64/0.3.34.237.2/). The upstream library hash starts with `4b78795a`, matching the installed filename. The [recipe](https://github.com/MacPython/openblas-libs/tree/596ed7c42625e6a85b03cd1112b019d2e4c4b350) pins [OpenBLAS](https://github.com/OpenMathLib/OpenBLAS/tree/1ad90fb122f1e5d06646c40d807c7d48f38f7d9b). Three static libgfortran routines match the [runtime selection script](https://github.com/MacPython/openblas-libs/blob/596ed7c42625e6a85b03cd1112b019d2e4c4b350/tools/gfortran_compat.sh). No libquadmath symbols or dependency were found. Retain the GPLv3 and [GCC runtime exception](https://www.gnu.org/licenses/gcc-exception-3.1.html) texts. Verify eligibility of the upstream compilation process before relying on the exception. |
| pypdfium2 5.15.2 | The wheel records PDFium 159.0.8149.0, `sourcebuild-toolchained`. Keep both `LICENSES` and `BUILD_LICENSES` in full. The [builder pin](https://github.com/pypdfium2-team/pypdfium2/blob/a618c900bc03ab071e5ee8aea3c196a935cfa8a7/setupsrc/base.py) matches [branch 8149](https://pdfium.googlesource.com/pdfium/+/refs/heads/chromium/8149). All 5,251 regular files in the locked mirror snapshot matched [Google's source tree](https://pdfium.googlesource.com/pdfium/+/6688c576fd851f4159c6fae39396da50939de110/) by SHA-256. The wheel supplies no commit hash. Treat this as a matching branch snapshot pending confirmation of its precise build revision and external DEPS inputs. |
| ONNX Runtime 1.32.0 | The runtime reports `fab30a4`, matching [the release commit](https://github.com/microsoft/onnxruntime/tree/fab30a46491a40f5e4c968b80e8a59acbbb91b53). Keep `LICENSE` and `ThirdPartyNotices.txt`. The package stage removes the three unused demo models in the install layer. The upstream source tarball includes 887 ONNX files including those demos. Keep that archive private pending separate review. |
| Pillow 13.0.0 | Keep its entire composite LICENSE, including the codec, font, compression and X11 notices. Compare [wheel versions](https://github.com/python-pillow/Pillow/blob/293218ad059d994baf1777d882911bed6a49704a/.github/dependencies.json) with `PIL.features` and `pillow.libs`. On Linux the font extension loads Debian's FriBidi at runtime. The locked build scripts do not archive every optional library. |
| CFFI, PyYAML and lxml | The [CFFI Linux recipe](https://github.com/python-cffi/cffi/blob/fd33e7700f0ebafe6f30bd5053f13327221b77a2/.github/workflows/ci.yaml) builds static libffi 3.4.6 with the observed `cffistatic_ffi_call` symbol. PyYAML reports [LibYAML 0.2.6](https://github.com/yaml/libyaml/tree/fc96aa689026e314f2177e69a2903ef045aec571). lxml reports libxml2 2.14.6 and libxslt 1.1.43. Preserve both lxml license files. |
| cryptography and rpds-py | The backend reports [OpenSSL 4.1.1](https://github.com/openssl/openssl/releases/tag/openssl-4.1.1). The source inventory includes the 50 distinct registry packages from both source distributions' Cargo locks, checked against Cargo checksums. This includes build-only crates. The supplementary notices record the license options used. |
| Other extensions | Retain the package notices for charset-normalizer, protobuf and pyclipper. The pyclipper source includes Angus Johnson's Clipper 6.4.2 under [Boost 1.0](https://www.boost.org/LICENSE_1_0.txt). |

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
