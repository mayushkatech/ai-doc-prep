# Container distribution

## Lean target

The v1.1.0 development build has its own local checks. The public download and registry pins below apply to v1.0.1. Keep v1.1.0 full and additional-reader builds, layers and caches private pending legal clearance.

Only the Linux amd64 lean image is approved for public Docker distribution in v1.0.1. The dedicated `ghcr.io/mayushkatech/aidocprep-lean:1.0.1` package preserves the manifest from the [release archive](https://github.com/mayushkatech/ai-doc-prep/releases/tag/docker-v1.0.1). That release includes SHA-256 checksums, license notices, a CycloneDX SBOM and the image identity. The public source tree contains [local build instructions](README.md#additional-readers-without-hevc) for extra readers. Keep both local reader variants private, including the version without HEVC. The original full image and its review records remain on hold.

Build the [default target](README.md#default-lightweight-workspace) from a reviewed checkout. Keep the project MIT notice, the OpenAI tiktoken attribution in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) and all files in `/licenses`. The image embeds the original Word demonstration. The builder has no layer in the final image. Only selected files from its prepared directory enter the scratch stage. Do not publish a build cache, the assembly stage or an unverified image.

| Included component | Evidence in the image |
| --- | --- |
| [CPython 3.14.11](https://docs.python.org/3.14/license.html) | The interpreter and selected unmodified modules use the official Alpine amd64 build. The selection omits pip, development tools and optional readers. `python.txt` covers the Python license history and `python-components.rst` carries the included component notices, including Unicode and decimal arithmetic. Some notices also cover modules absent from this image. |
| [musl](https://musl.libc.org/releases/musl-1.2.6.tar.gz) and [zlib](https://github.com/madler/zlib/tree/v1.4) | `musl.txt` and `zlib.txt` match the license files in the upstream 1.2.6 and 1.4 source archives. The runtime uses the builder's dynamic loader and compression library. |
| [Expat](https://github.com/python/cpython/tree/v3.14.11/Modules/expat) and [HACL*](https://github.com/python/cpython/tree/v3.14.11/Modules/_hacl) | CPython embeds XML and hashing code. The `expat.txt` and `hacl.txt` notices come from the pinned CPython source revision. |
| [defusedxml 0.7.1](https://pypi.org/project/defusedxml/0.7.1/) | Python sources retain the upstream attribution. The wheel's license appears in `defusedxml.txt`. |

[lean.json](lean.json) records the builder digest, versions, upstream links, license identifiers and notice checksums. The artifact digest identifies the listed binary or input wheel. The runtime digest covers every file and symlink in `usr/` and `lib/`, including Python modules and the installed wheel contents. It hashes the sorted UTF-8 lines `<file SHA-256 or link target>  <relative path>` with LF endings.

Before distributing a lean image run `python container/lean.py verify aidocprep:lean`. Keep the verified image ID and inventory with the review. The check validates the platform, process settings, uncompressed layer hashes, component notices and application bytes. It rejects files hidden by later layers. It also exercises the browser workspace and seven document formats using a loopback server. Treat any change to the builder, packaged files or notices as a new review. Compare the changed inputs with upstream sources and terms before updating the digest pins.

## Full target for v1.0.1

**Private review only.** The MIT grant covers project-owned code. Third-party components retain their own terms. Keep images, layers, caches, original input archives and the source collection private. The v1.0.0 Git tag and earlier history remain unchanged.

Maintainers can replay the [v1.0.1 private release rehearsal](https://github.com/mayushkatech/ai-doc-prep/blob/v1.0.1/tools/FULL_RELEASE.md) from a complete Git checkout of v1.0.1 using the original pinned build and review records. Preserve those inputs when testing newer versions. The rehearsal verifies a separate proposed source archive, native provenance, rebuild evidence, the selected platform digest and signed asset hashes. It exercises local OCI transfers without registry access. The release hold rejects publication before contacting the registry. Checkout-only tools are omitted from Git source downloads.

### What the image includes

| Area | Review evidence |
| --- | --- |
| System | [system.lock](system.lock) lists each Debian binary, version, source package, source version and copyright SHA-256. The 173 packages come from 126 source versions. Keep the OpenJDK legal tree, common licenses, Noto attribution and Tesseract notices. |
| Pandoc | Debian Pandoc 3.1.11.1+ds-2 and pandoc-data 3.1.11.1-3 replace the binary wheel. The [build record](https://buildinfos.debian.net/buildinfo-pool/p/pandoc/pandoc_3.1.11.1+ds-2_amd64.buildinfo) matches the amd64 package digest. We collected GHC and 171 Haskell development-package source versions as a conservative set for static linkage. |
| Python | The base supplies CPython 3.14.11 and pip 26.3. The ensurepip wheel matches the Python source archive. The 58 Python distributions include pip, three local builds and the [hashed wheels](requirements.lock). See [native libraries](NATIVE.md) for bundled components and replacement rights. The installer removes three ONNX Runtime demo models before it commits the layer. |
| Images | The [HEIC decoder](heif/README.md) uses replaceable libheif and libde265. There is no x265 encoder. The [barcode build](zxing/build.py) omits Zint and writing methods. OpenCV excludes FFmpeg, IPP, video I/O, cascade data and optional typing files. The Dockerfile records the packaging change. Keep the upstream licenses and supplemental notices. |
| Java | The [reduced Office application](tika/README.md) contains 60 selected Maven components. It omits Junrar, JHighlight and juniversalchardet. Its JAR retains upstream and supplemental notices, its change log and the original larger application's dependency list. |
| OCR | The [model notices](../licenses/models/NOTICE.md) cover Tesseract data, three RapidOCR weights, the official PaddlePaddle English model and its derived alphabet. |
| Inventory | The [full SBOM](../sbom/full.cdx.json) records build inputs, components and model hashes. Debian terms are referenced through component-specific copyright files. The private `/licenses/inventory.json` records native object, model, font and notice hashes. |

### Reproduce the review

Use a complete Git checkout and follow the [build instructions](README.md). The collector downloads several gigabytes into a dedicated directory. Run from the repository root with the full image available locally.

~~~sh
python tools/license_check.py
python container/review.py
python container/review.py aidocprep:check --output output/review
python container/sources.py output/review/sources --download
python container/sources.py output/review/sources
python container/tika/build.py sources --cache output/review/java
python container/tika/build.py sources --offline --cache output/review/java
python container/heif/repack.py output/review/sources output/review/heif-filtered
python tests/full_offline.py aidocprep:check
~~~

The last test requires all 49 [corpus documents](../tests/corpus_sources.json) staged locally. It mounts them read-only and checks named and extensionless uploads with external networking disabled. Repeat the [GEOS replacement test](NATIVE.md#check-replacement-of-the-geos-c-library). The HEIF replacement check uses an executable temporary mount only in its isolated verification process.

The verifier resolves the image ID, checks process settings and streams each layer against its uncompressed digest. It matches application and runtime bytes and flags excluded paths even if removed later. It writes a private layer report, file inventory and SBOM. Review changed artifacts and terms before using `python container/review.py aidocprep:check --write` to update the tracked SBOM. Review the resulting diff. CI has no registry credentials or image upload step.

### Source collection

[sources.lock](sources.lock) lists SHA-256, destination group and upstream URL for each archive or build input. Debian rows come from signed trixie, updates and security source indexes. Haskell versions were matched using the [15 October 2024 snapshot](https://snapshot.debian.org/archive/debian/20241015T120000Z/) and exact matches in trixie. Use source versions including epochs when updating the lock. Filenames omit epochs. Each .dsc must accompany all original and patch files in its SHA-256 section. Use `dpkg-source -x` on a verified descriptor, install declared build dependencies in an isolated matching environment and follow debian/rules with `dpkg-buildpackage -b -uc -us`. Preserve [Debian copyright notices](https://www.debian.org/doc/debian-policy/ch-docs.html#copyright-information).

Keep the Dockerfile, toolchain versions, input locks, upstream scripts and local changes. Pass `--build-context cvsource=output/review/sources/python/opencv-python-headless` to use the verified OpenCV archive. The Dockerfile still checks its hash. Follow the [HEIF recipe](heif/README.md) for rebuilding from filtered sources.

The raw HEIF archives contain test media, including Nokia copyright statements. The proposed selection substitutes three filtered archives and excludes the original ONNX Runtime tree with 887 model fixtures. It retains 296 complete Debian and Pandoc source sets. The private collector also covers the two omitted font and language data source sets. Review the [selection and exclusions](https://github.com/mayushkatech/ai-doc-prep/blob/main/tools/SOURCE_POLICY.md) before any distribution. The Java collector obtains 59 available sources. Adobe XMPCore 6.1.11 has no Maven source classifier and retains its BSD notice.

### Decisions before distribution

1. Have a qualified reviewer confirm applicable GPL and LGPL versions, exceptions, static and dynamic linkage, corresponding source coverage and build scripts for the exact image. Review HEVC patent exposure separately for intended territories and uses, including decoding.
2. Agree on the public source subset. Confirm the filtered HEIF build, embedded native code and [Apache-2.0 section 4](https://www.apache.org/licenses/LICENSE-2.0) notices and change records. Check all component notices and record any required permissions.
3. Preserve replacement and debugging rights. Review [LGPL 2.1 section 6](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html) and [LGPLv3 section 4](https://www.gnu.org/licenses/lgpl-3.0.html). Keep replacement instructions with the image.
4. After approval, arrange equivalent access to applicable sources alongside the binaries under [GPLv2 section 3](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html) and [GPLv3 section 6](https://www.gnu.org/licenses/gpl-3.0.html). Test access from a clean client and verify checksums. Private copies and upstream links leave this step open.
