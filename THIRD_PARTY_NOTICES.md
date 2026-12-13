# Third-party notices for AIDocPrep 1.0.0

The project [MIT license](https://opensource.org/license/mit) covers AIDocPrep's own code. Keep the full `LICENSE` with copies or substantial portions. It names **MAYUSHKA TECHNOLOGIES (OPC) PRIVATE LIMITED**, copyright 2026. The maintainer confirmed that the company is authorized to release the project-owned code under MIT.

## What may go into each distribution

| Artifact | Contents and disposition |
| --- | --- |
| Python wheel and source distribution (sdist) | Include project Python sources, setup helpers, the four Java sources in `parsers/`, packaging files, metadata, project documentation, `LICENSE` and this notice. The tokenizer includes the tiktoken segmentation patterns credited below. The archives exclude external binaries, fixtures, weights and token vocabularies. Extras request separate installations. Verify both unpacked archives before release. |
| v1.0.0 GitHub source ZIP and tarball | Include the application, SDK, local build instructions, source notices and an original Word demonstration. The root `.gitattributes` excludes the entire `tests/` tree and checkout-only tooling. Verify both hosted archives against the reviewed Git tree before publishing. |
| Full Git checkout, history or unfiltered snapshot | Contains additional samples and test materials described below. Hold redistribution of an unfiltered copy while any included item is unresolved. Cloning the project or making a ZIP of the working folder bypasses the release exclusions. |
| Runtime bundle, wheel mirror, offline installer or container | **Hold.** No binary or model redistribution clearance or corresponding-source offer is provided here. Review each platform's actual files, licenses, embedded dependencies and source access before supplying such a bundle. |

A hold describes AIDocPrep's release decision. Each upstream work retains its own terms. For [Apache-2.0 materials, section 4](https://www.apache.org/licenses/LICENSE-2.0), supply the license, retain applicable notices and attribution, reproduce relevant upstream NOTICE text and mark changes prominently in modified files.

## Repository samples and tests

The inventory uses Git commit `9d99dac29fa5d031cec576d28874ed07fd3d82e9` as the reference for tracked assets. All 49 entries in `tests/corpus_sources.json` matched their SHA-256 values, including the 12 tracked inputs. The other 37 were cached locally. The manifest records URLs, archive members and transformations. A hash identifies a file without establishing rights to it.

### Regression inputs

- **Apache Tika 3.2.3.** In `tests/fixtures/tika/`, all 11 documents and both accompanying legal files matched upstream byte for byte. Keep `SOURCES.md`, [LICENSE.txt](https://raw.githubusercontent.com/apache/tika/3.2.3/LICENSE.txt) and [NOTICE.txt](https://raw.githubusercontent.com/apache/tika/3.2.3/NOTICE.txt) together. The latter credits The Apache Software Foundation, copyright 2021. Apply Apache-2.0 to the ASF material. Preserve the complete upstream notices, including third-party attributions.
  - The [Microsoft module](https://github.com/apache/tika/tree/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents) supplied `testWORD.doc`, `testPPT.ppt`, `testEXCEL.xls`, `testEXCEL.xlsb`, `testMSG.msg`, `testAltChunkHTML.docx`, `testRTFTableCellSeparation.rtf` and `testEXCEL_protected_passtika.xlsx` (renamed `encrypted.xlsx`). The [miscellaneous Office module](https://github.com/apache/tika/blob/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-miscoffice-module/src/test/resources/test-documents/testWordPerfect.wpd) supplied `testWordPerfect.wpd` (renamed `wordperfect.wpd`). Preserve embedded material with the original files and review separately before extracting or reusing it.
  - `testMSChart-govdocs-428996.ppt` and `testMSChart-govdocs-428996.pptx` also came from the Microsoft module. Hold both for underlying GovDocs review, including the embedded chart and preview.
- **Digital Corpora [GovDocs1](https://digitalcorpora.org/corpora/file-corpora/files/).** `tests/fixtures/govdocs/` contains `gov-000001.doc`, `gov-000035.xls`, `gov-000117.rtf` and `gov-000290.ppt`. Members of `000.zip` under `000/` were renamed with a `gov-` prefix. No other modification is recorded. The publisher qualifies its redistribution assessment and its [CC0 terms](https://digitalcorpora.org/about-digitalcorpora/terms-of-use/) have exceptions for third-party content. Hold these four files pending individual rights and privacy review. Retain source attribution and any applicable original notices. The publisher requests credit to Garfinkel, Farrell, Roussev and Dinolt, DFRWS 2009, for research use.
- **U.S. Census Bureau, Population Division.** `tests/fixtures/census/population.xlsb` is a Microsoft Excel Save As conversion (format 50) of [NST-EST2023-POP.xlsx, December 2023](https://www2.census.gov/programs-surveys/popest/tables/2020-2023/state/totals/). Credit the Bureau and identify the conversion. [17 USC §105](https://www.law.cornell.edu/uscode/text/17/105) addresses U.S. copyright in federal works. The transformed workbook includes local editor metadata. Hold this copy until that metadata and any third-party elements are reviewed or replaced with a clean export.
- **Word demonstration.** The v1.0.0 `web/samples/payment-terms.docx` is an original example under the project MIT license. In a full checkout, `python tests/payment_sample.py` generates its three XML parts directly, without a Word template, metadata or external relationships. SHA-256 is `f07ac1205c88b82ae8044bc44a1d3bd47fecc8b7f4c1d21c304e7601b29c6d0b`. The earlier sample from `9d049ad` and the separate `tests/fixtures/formatting/terms.doc` remain on hold for template and ownership review. Neither is in the v1.0.0 downloads.

### Benchmark data and embedded examples

All paths below are under `tests/parity/` unless stated otherwise. These are test inputs or source assertions, excluded from both SDK archives.

| Asset | Origin, modifications and disposition |
| --- | --- |
| `wp6-producer.zip` | Its `manifest.json` identifies [odt2wp6](https://github.com/emendelson/odt2wp5/blob/e95123bed045986b3e8faf09bc5a524de9ec31fe/LICENSE) (MPL-2.0) and [documents.js](https://github.com/ExaDev/documents.js/blob/719cdda755432c49d5487e27debc1ac4834e9d62/LICENSE) (MIT). All 12 FODT inputs and 20 WPD results matched the manifest. The archive contains documents and the manifest only. Retain provenance and the project notice for original test material. Hold until generated output rights are confirmed. |
| `markup-encrypted.zip`, `encrypted-boundary.odt`, `encrypted-boundary.odp` | The RTF-177, ODT-177 and ODP-177 cases use these encrypted samples. The ZIP also has an unencrypted sibling. Origin, changes to the protected payloads and permissions are unverified. Hold all three. |
| `zip_cases.py` constant `LOCKED` | Project test marker in an AES ZIP created with pyzipper and embedded as Base64. Decoded SHA-256 `3724ef122e97aba7def8c70f4db3a58e43fc8b43e38fe06dec9efd9be1b6a1d0`. Retain the project MIT notice for the example. The generator is installed separately. |
| `visual_holdout_manifest.json` | [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2), NAVER CLOVA and the CORD authors, revision `7f0115a4b758a71d6473b8d085751692da2fef98`. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The 64 cases use re-encoded receipts, adapted annotations and recorded label corrections. Retain this credit, license link, source and change record. Exclude raw receipt data. |
| `heldout_*.json`, `markup_holdout_sources.json`, `markup_holdouts.py`, test assertions and `tests/audits/` | Source URLs and SHA-256 values identify 168 holdout records and 48 markup sources. Some files include excerpts, code, table values or message text. Terms vary by source. For example, MSG-194 quotes a [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) reference. Hold redistribution of these materials until each excerpt's rights, notices and privacy are checked. |
| Other generated inputs and reference data | Keep original synthetic recipes and labels under the project notice. Keep cached downloads, runs, model caches and generated outputs local. This includes [Apache POI 5.4.1](https://github.com/apache/poi/tree/REL_5_4_1) `empty.doc` used by `office_track_doc.py` (Apache-2.0 for POI material), re-encoded `feyn.tiff` corpus derivatives and external reference software listed in `reference.lock`. Review templates, fonts and each original work before redistribution. |

For unresolved files, omit them from the release, substitute original synthetic inputs or arrange a permitted local download with hash verification. The current corpus fetcher only downloads entries without a `local` path.

## External runtimes and models

AIDocPrep does not modify these downloads. The five language files, photographic model and JAR matched the SHA-256 pins in `setup_ocr.py` and `setup_tika.py`. Install separately. All remain excluded from SDK redistribution.

- **[Tesseract](https://github.com/tesseract-ocr/tesseract)** 5.5.0.20241111, Apache-2.0, with Leptonica 1.85.0 on the inspected Windows host. Preserve the engine license and review linked libraries and codecs before bundling. The [fast English](https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/LICENSE) and [best Tamil, Hindi and Arabic](https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/LICENSE) repositories supply Apache-2.0 terms at the pinned revisions. Indonesian `ind.traineddata` was pinned at `9ddc24e750eec0994223a9edc3fcb434a2244f3b`, before a license file was present. Its bytes match the [same file at the licensed best revision](https://github.com/tesseract-ocr/tessdata_best/blob/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/ind.traineddata).
- **RapidOCR 3.10.0.** The wheel's `licenses/MODEL_LICENSES.md` covers three converted PaddleOCR weights, `PP-OCRv6_det_small.onnx`, `PP-OCRv6_rec_small.onnx` and `ch_ppocr_mobile_v2.0_cls_mobile.onnx`. All three hashes matched that notice. Credit the RapidOCR Authors for the software and Baidu and/or the applicable PaddleOCR rights holders for the weights. Preserve the model notice, Apache-2.0 and conversion history.
- **Photographic OCR.** The separate [RapidAI ModelScope v3.10.0 file](https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/en_PP-OCRv5_rec_mobile.onnx) matches `rapidocr/default_models.yaml` at SHA-256 `c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8`. The [PaddlePaddle English v5 ONNX model card](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec_onnx) lists Apache-2.0. RapidOCR's three-model notice excludes this separate download. Hold redistribution until the exact conversion's provenance, terms and notices are verified.
- **[Apache Tika app 3.4.0](https://tika.apache.org/download.html)** from [Maven Central](https://repo.maven.apache.org/maven2/org/apache/tika/tika-app/3.4.0/), SHA-256 `c59db2203a85f3019f863ae2ece714d786d35f1c2e5852f9f0f7bf8382345857`. The JAR's Apache-2.0 notice credits The Apache Software Foundation, 2007–2026. Retain `LICENSE`, `META-INF/LICENSE`, `META-INF/NOTICE`, `META-INF/jsoup/LICENSE` and `META-INF/DEPENDENCIES`. Review all 109 dependency entries, including POI 5.5.1, Jackson, juniversalchardet 2.5.2 (MPL/GPL/LGPL options), JHighlight 1.1.1 (CDDL/LGPL options) and Junrar 8.1.2 (UnRAR terms). Resolve the applicable license choices, source availability and restrictions before bundling. The fixture notices above cover a different release.
- **Java and reference tools.** Microsoft OpenJDK 25.0.3+9 was supplied by the host. Preserve its `legal/` tree and check GPLv2, applicable exceptions and corresponding sources before redistribution. Benchmark-only model revisions in `tests/parity/README.md` include [YOLOX layout](https://huggingface.co/unstructuredio/yolo_x_layout/blob/7680d6f857780bcf8d49916aa2e8881bd49dee3e/LICENSE.txt) (Apache-2.0) and [Table Transformer](https://huggingface.co/microsoft/table-transformer-structure-recognition/tree/f4d4bdc85c3fe4b1fa49658882a5d38bbdd0f343) (MIT). Keep these separate and retain upstream notices if distributed.

## Python dependencies

The reference environment used Windows x64, CPython 3.14.5 and pip 26.1.1. `python -m pip inspect` reported 71 distributions and `python -m pip check` passed. The table groups [Python package index](https://pypi.org/) names and versions by declared terms. It describes the observed environment, including transitive dependencies. The full profile resolved to 58 distributions, with ten additional test dependencies and three other installed tools. This inventory is platform-specific. No local patches to dependencies were identified.

| Declared terms | Installed distributions |
| --- | --- |
| MIT | attrs 26.1.0, beautifulsoup4 4.15.0, charset-normalizer 3.5.3, colorlog 6.12.0, et-xmlfile 2.0.0, html5lib 1.1, jsonschema 4.25.1, jsonschema-specifications 2025.9.1, markdown-it-py 4.3.0, mdurl 0.1.2, onnxruntime 1.32.0, openpyxl 3.1.5, pdfminer.six 20260107, pdfplumber 0.11.11, platformdirs 4.14.10, pyclipper 1.4.0, pypandoc-binary 1.17 (wrapper), python-pptx 1.0.2, PyYAML 6.0.4, referencing 0.37.0, rpds-py 2026.9.1, six 1.17.0, soupsieve 4.1.4, urllib3 2.8.0 |
| BSD-3-Clause | fastjsonschema 2.22.3, idna 3.21, jupyter-core 5.9.1, lxml 6.2.1, nbformat 5.10.4, pillow-heif 1.9.0 (source), protobuf 7.36.2, pycparser 3.12, pypdf 7.2.0, shapely 2.2.0, striprtf 0.0.35, tifffile 2026.11.26, traitlets 5.16.1 |
| BSD family | colorama 0.4.6, olefile 0.47, omegaconf 2.4.0, webencodings 0.6.1, xlrd 2.0.2, XlsxWriter 3.3.5 (BSD-2-Clause) |
| Apache-2.0 | flatbuffers 25.12.19, opencv-python-headless 5.1.0.95, rapidocr 3.10.0, requests 2.34.2, zxing-cpp 3.2.0.post1 |
| Other and multiple terms | certifi 2026.11.20 (MPL-2.0), cffi 2.1.1 (MIT-0), cryptography 50.0.2 (Apache-2.0 or BSD-3-Clause), defusedxml 0.7.1 (PSFL), numpy 2.5.5 (BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0), packaging 26.4 (Apache-2.0 or BSD-2-Clause), Pillow 13.0.0 (MIT-CMU), pypdfium2 5.15.2 (BSD-3-Clause, Apache-2.0 and dependency terms), tqdm 4.70.1 (MPL-2.0 and MIT), typing-extensions 4.16.0 (PSF-2.0) |
| Additional test dependencies | compressed-rtf 1.0.7, piexif 1.1.3, pypng 0.20220715.0, python-docx 1.2.0 and pyzipper 0.4.0 (MIT), odfpy 1.4.1 (Apache, GPL and LGPL classifiers, check individual files), pycryptodomex 3.24.2 (BSD and public domain), pywin32 312 (PSF), reportlab 5.1.3 and xlwt 1.3.0 (BSD family) |
| Other installed tools | pip 26.1.1 (MIT), pyarrow 26.0.1 (Apache-2.0), pyxlsb 1.0.10 (LGPL-3.0-or-later) |

### Binary notices and corresponding source

The installed payloads of these three wheels matched the PyPI archives after accounting for installer paths and generated records.

| Wheel | SHA-256 |
| --- | --- |
| [pillow_heif-1.9.0-cp314-cp314-win_amd64.whl](https://pypi.org/project/pillow-heif/1.9.0/#files) | `d662256ccc7648909d6240b7b399c9f3e64cb44bc717045cbd39114577299e36` |
| [pypandoc_binary-1.17-py3-none-win_amd64.whl](https://pypi.org/project/pypandoc-binary/1.17/#files) | `76fae066cd2d7e78fb97f0ec8e9e36f437b07187b689b0b415ca18216f8f898a` |
| [rapidocr-3.10.0-py3-none-any.whl](https://pypi.org/project/rapidocr/3.10.0/#files) | `2fc34e26cd0f48514804a94f8832283039c7334076bff60768b1fed9ad068050` |

- **pillow-heif.** Preserve the wheel's `LICENSE.txt` and [LICENSES_bundled.txt](https://github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt). The latter describes the wheel as GPLv2 and identifies [libheif 1.23.7](https://github.com/strukturag/libheif/tree/v1.23.7) and [libde265 1.1.3](https://github.com/strukturag/libde265/tree/v1.1.3) (LGPLv3), [x265 4.3](https://github.com/Multicorewareinc/x265/tree/4.3) (GPLv2), MinGW libgcc and libstdc++ (GPLv3 with GCC exception) and libwinpthread (MIT/BSD). All six DLLs were present. Review license compatibility and source and relinking arrangements before redistribution.
- **[pypandoc](https://github.com/JessicaTegner/pypandoc).** The installed `pypandoc/files/pandoc.exe` reports Pandoc 3.9, SHA-256 `ddf6bd05c7f7f48f69e1d711f732dbbe4c53dea7a0603b9d8408fb83d6c394e0`. Preserve the wrapper's MIT notice and [Pandoc's copyright and component exceptions](https://github.com/jgm/pandoc/blob/3.9/COPYRIGHT) from `pypandoc/files/COPYRIGHT.txt`. The executable is GPLv2 or later, subject to those exceptions. [Source for 3.9](https://github.com/jgm/pandoc/tree/3.9) is a starting point for verification.
- **Other binaries.** Preserve the licenses, copyright notices, conditions and disclaimers of each installed package and its components. Examples include PDFium's `BUILD_LICENSES`, ONNX Runtime's `ThirdPartyNotices.txt`, OpenCV's `LICENSE-3RD-PARTY.txt` including FFmpeg, Shapely's `LICENSE_GEOS`, Pillow's composite `LICENSE` and NumPy's bundled notices. Reconcile native libraries, fonts, runtimes and versions separately for each target.
- **Source arrangements.** Before distributing GPL binaries, provide matching complete corresponding source including required build and installation scripts, or document a compliant alternative under the applicable license. For online GPLv2 distribution, one route is equivalent source access from the same place as the binary. Include the license and relevant notices. Check applicable LGPL source, replacement and relinking requirements. See [GPLv2 §3](https://opensource.org/license/gpl-2.0), [GPLv3 §6](https://opensource.org/license/gpl-3.0) and [LGPLv3 §4](https://opensource.org/license/lgpl-3-0). Upstream links in this inventory do not establish those arrangements.

## Local container inventory

The local Docker build targets Linux x86-64. It uses the digest in the Dockerfile for Python 3.14 on Debian trixie, the pinned OpenJDK 21, libwpd tools, Tesseract and English data, Noto fonts, system graphics libraries, and the Python wheels in `container/requirements.lock`. Each wheel is checked against its SHA-256. The image also includes the Word sample, Tika JAR, five traineddata files, photographic OCR model, browser files, SDK code and both project notices. The tokenizer package and vocabularies are separate optional installs. The image does not include the public regression corpus.

Keep this image local. Record all resolved Debian packages, Python wheels, the base and the files in each image layer. Review embedded native tools, bundled fonts and dependencies as well as the sample and models. The Dockerfile and lock identify the build inputs. The container guide in the checkout covers inventory commands and matching source archives. Retain the applicable notices and source materials before considering redistribution.

## Optional offline retrieval tokenizer

The Python SDK includes the segmentation patterns for o200k_base and cl100k_base from [tiktoken 0.14.0](https://github.com/openai/tiktoken/tree/0.14.0/tiktoken_ext). The optional chunks extra installs tiktoken separately. The explicit setup step retrieves the selected vocabulary from OpenAI and verifies its SHA-256 digest. Token vocabularies are excluded from the SDK archives. Hold redistribution of prepopulated caches pending review.

MIT License

Copyright (c) 2022 OpenAI, Shantanu Jain

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
