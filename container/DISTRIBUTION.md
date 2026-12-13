# Container distribution

## Lean target

Build the [default target](README.md#default-lightweight-workspace) from a reviewed checkout. Keep the project MIT notice, the OpenAI tiktoken attribution in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) and all files in `/licenses`. The image embeds the original Word demonstration. The builder has no layer in the final image. Only selected files from its prepared directory enter the scratch stage. Do not publish a build cache, the assembly stage or an unverified image.

| Included component | Evidence in the image |
| --- | --- |
| [CPython 3.14.11](https://docs.python.org/3.14/license.html) | The interpreter and selected unmodified modules use the official Alpine amd64 build. The selection omits pip, development tools and optional readers. `python.txt` covers the Python license history and `python-components.rst` carries the included component notices, including Unicode and decimal arithmetic. Some notices also cover modules absent from this image. |
| [musl](https://musl.libc.org/releases/musl-1.2.6.tar.gz) and [zlib](https://github.com/madler/zlib/tree/v1.4) | `musl.txt` and `zlib.txt` match the license files in the upstream 1.2.6 and 1.4 source archives. The runtime uses the builder's dynamic loader and compression library. |
| [Expat](https://github.com/python/cpython/tree/v3.14.11/Modules/expat) and [HACL*](https://github.com/python/cpython/tree/v3.14.11/Modules/_hacl) | CPython embeds XML and hashing code. The `expat.txt` and `hacl.txt` notices come from the pinned CPython source revision. |
| [defusedxml 0.7.1](https://pypi.org/project/defusedxml/0.7.1/) | Python sources retain the upstream attribution. The wheel's license appears in `defusedxml.txt`. |

[lean.json](lean.json) records the builder digest, versions, upstream links, license identifiers and notice checksums. The artifact digest identifies the listed binary or input wheel. The runtime digest covers every file and symlink in `usr/` and `lib/`, including Python modules and the installed wheel contents. It hashes the sorted UTF-8 lines `<file SHA-256 or link target>  <relative path>` with LF endings.

Before distributing a lean image run `python container/lean.py verify aidocprep:lean`. Keep the verified image ID and inventory with the review. The check validates the platform, process settings, uncompressed layer hashes, component notices and application bytes. It rejects files hidden by later layers. It also exercises the browser workspace and seven document formats using a loopback server. Treat any change to the builder, packaged files or notices as a new review. Compare the changed inputs with upstream sources and terms before updating the digest pins.

## Full target and historical v1.0.0 image

**Local builds only.** Keep the full image, saved layers, wheel cache, JAR and model files out of uploads. The lean image omits the packages and weights below. The published v1.0.0 release included instructions for building the full target locally.

### Evidence from the earlier candidate

The local Linux amd64 image had Docker image ID `sha256:665673cdc4f5152551a7a12c7a780e2d706eda8da33ab1b6a5dc947777502d2a`. This inventory predates the replacement Word demonstration. Recheck each rebuilt image by ID, even when a tag is reused.

- All 15 filesystem layers matched the ordered uncompressed digests from Docker. They contained 15,660 archive entries, including directories and links. The final application directory held 75 files, including seven separately staged runtime assets.
- The image contained 197 installed Debian packages from 134 source package and version pairs. Each had a readable copyright file. The inventory also covered 271 font files and the OpenJDK legal tree.
- The installed Python distributions matched 57 pinned versions in the [Linux lock](requirements.lock), plus pip from the base. The wheel payloads included 89 shared objects and the Pandoc executable. Review bundled code as well as each wrapper.

### Items to resolve before offering a full image

| Payload | Evidence and remaining work |
| --- | --- |
| Python 3.14.11 and Debian trixie | Retain the pinned [base image](../Dockerfile), Python build inputs, `/usr/local/lib/python3.14/LICENSE.txt`, [Debian copyright files](https://www.debian.org/doc/debian-policy/ch-docs.html#copyright-information) and referenced texts in `/usr/share/common-licenses`. Match source versions, including Debian patches and build scripts, using the [Debian snapshot archive](https://snapshot.debian.org/). |
| System readers and fonts | Preserve OpenJDK 21 legal files, Tesseract and language data notices, libwpd and its component notices, and Noto font attribution. Record the applicable license choices, exceptions and matching sources. Binary rebuild suffixes can differ from source versions. For example, `libwpd-tools 0.10.3-2+b2` used source `libwpd 0.10.3-2`. |
| Pandoc and HEIF | The pypandoc-binary wheel includes [Pandoc 3.9](https://raw.githubusercontent.com/jgm/pandoc/3.9/COPYRIGHT). The pillow-heif wheel's [bundled license notice](https://raw.githubusercontent.com/bigcat88/pillow_heif/master/LICENSES_bundled.txt) identifies libheif 1.23.7, libde265 1.1.3 and x265 4.3. All three libraries were present. Verify license compatibility, source, build options and library replacement rights for these exact binaries. |
| Other native wheels | Retain the complete PDFium `BUILD_LICENSES` tree, OpenCV third-party text including FFmpeg, ONNX Runtime notices and example model terms, GEOS license and the composite licenses in Pillow and NumPy. Trace the bundled libraries to their builds. |
| OCR weights | Keep Tesseract data notices and the RapidOCR wheel's `MODEL_LICENSES.md` and attribution for its three included weights. The separate English photo model has SHA-256 `c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8`. The [upstream model card](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx) does not establish the terms of the exact RapidAI conversion. Obtain its provenance, terms and attribution or omit it from any distributed build. |
| Tika app 3.4.0 | Preserve the two license files, NOTICE, jsoup license and DEPENDENCIES in the JAR. Its dependency list contains 109 entries. Resolve the Junrar restrictions, the applicable JHighlight and juniversalchardet license options and corresponding sources before bundling. |

### Recheck a full build

Run these commands with the image already present locally. Keep the resulting inventory and the saved image in private build storage.

```sh
image=$(docker image inspect --format '{{.Id}}' aidocprep:check)
docker image inspect "$image" > image.json
docker image history --no-trunc "$image" > history.txt
docker image save "$image" -o layers.tar
docker run --rm --read-only --network none "$image" dpkg-query -W \
    -f='${Package}\t${Version}\t${source:Package}\t${source:Version}\n' > packages.tsv
docker run --rm --read-only --network none "$image" python -m pip --no-cache-dir inspect > python.json
```

Check every layer, including files deleted in later layers. Compare payload hashes and retained notices against the exact downloaded packages and model sources. For [Apache-2.0 section 4](https://www.apache.org/licenses/LICENSE-2.0), preserve required attribution, notices and change records.

No corresponding-source collection accompanies this image. Before online distribution, prepare matching complete source and build instructions for covered binaries. One route is equivalent source access alongside the binaries under [GPLv2 section 3](https://opensource.org/license/gpl-2.0) and [GPLv3 section 6](https://opensource.org/license/gpl-3.0). Check [LGPLv3 section 4](https://opensource.org/license/lgpl-3-0) for library replacement or relinking. Verify access to the actual source collection and document the chosen compliance route. Upstream project links alone leave this work open.
