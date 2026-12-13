# Container distribution decision for 1.0.0

**Local builds only.** Publish the [build instructions](README.md), Dockerfile and dependency lock. Exclude the image, saved layers, wheel cache, JAR and model files from release uploads. The SDK wheel and Python source distribution have a separate [inventory](../THIRD_PARTY_NOTICES.md).

## Evidence from the earlier candidate

The local Linux amd64 image had Docker image ID `sha256:665673cdc4f5152551a7a12c7a780e2d706eda8da33ab1b6a5dc947777502d2a`. This inventory predates the replacement Word demonstration. Recheck each rebuilt image by ID, even when a tag is reused.

- All 15 filesystem layers matched the ordered uncompressed digests from Docker. They contained 15,660 archive entries, including directories and links. The final application directory held 75 files, including seven separately staged runtime assets.
- The image contained 197 installed Debian packages from 134 source package and version pairs. Each had a readable copyright file. The inventory also covered 271 font files and the OpenJDK legal tree.
- The installed Python distributions matched 57 pinned versions in the [Linux lock](requirements.lock), plus pip from the base. The wheel payloads included 89 shared objects and the Pandoc executable. Review bundled code as well as each wrapper.

## Items to resolve before uploading any image

| Payload | Evidence and remaining work |
| --- | --- |
| Python 3.14.11 and Debian trixie | Retain the pinned [base image](../Dockerfile), Python build inputs, `/usr/local/lib/python3.14/LICENSE.txt`, [Debian copyright files](https://www.debian.org/doc/debian-policy/ch-docs.html#copyright-information) and referenced texts in `/usr/share/common-licenses`. Match source versions, including Debian patches and build scripts, using the [Debian snapshot archive](https://snapshot.debian.org/). |
| System readers and fonts | Preserve OpenJDK 21 legal files, Tesseract and language data notices, libwpd and its component notices, and Noto font attribution. Record the applicable license choices, exceptions and matching sources. Binary rebuild suffixes can differ from source versions. For example, `libwpd-tools 0.10.3-2+b2` used source `libwpd 0.10.3-2`. |
| Pandoc and HEIF | The pypandoc-binary wheel includes [Pandoc 3.9](https://raw.githubusercontent.com/jgm/pandoc/3.9/COPYRIGHT). The pillow-heif wheel's [bundled license notice](https://raw.githubusercontent.com/bigcat88/pillow_heif/master/LICENSES_bundled.txt) identifies libheif 1.23.7, libde265 1.1.3 and x265 4.3. All three libraries were present. Verify license compatibility, source, build options and library replacement rights for these exact binaries. |
| Other native wheels | Retain the complete PDFium `BUILD_LICENSES` tree, OpenCV third-party text including FFmpeg, ONNX Runtime notices and example model terms, GEOS license and the composite licenses in Pillow and NumPy. Trace the bundled libraries to their builds. |
| OCR weights | Keep Tesseract data notices and the RapidOCR wheel's `MODEL_LICENSES.md` and attribution for its three included weights. The separate English photo model has SHA-256 `c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8`. The [upstream model card](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx) does not establish the terms of the exact RapidAI conversion. Obtain its provenance, terms and attribution or omit it from any distributed build. |
| Tika app 3.4.0 | Preserve the two license files, NOTICE, jsoup license and DEPENDENCIES in the JAR. Its dependency list contains 109 entries. Resolve the Junrar restrictions, the applicable JHighlight and juniversalchardet license options and corresponding sources before bundling. |

## Recheck a build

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
