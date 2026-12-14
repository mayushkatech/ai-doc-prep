# Office reader for the full image

The `tika` stage builds a reduced Apache Tika 3.4.0 JAR. Only the result enters the
full image. The SDK's `python setup_tika.py` still installs the original Apache
application for local use. Keep that application and the build cache private.

We retain the CLI modes used by AIDocPrep, Apache POI, Office and WordPerfect
readers and support for embedded text, HTML, mail, PDF and images. This JAR is
intended for AIDocPrep's document conversions. Some other Tika functions, such
as batch processing, are unavailable.

| Excluded component | Change to the full image |
| --- | --- |
| [Junrar](https://github.com/junrar/junrar/blob/master/LICENSE) | Omit the package parser module and RAR extraction. |
| [JHighlight](https://github.com/codelibs/jhighlight) | Omit the source code parser module, including both JHighlight namespaces. |
| [juniversalchardet](https://github.com/albfernandez/juniversalchardet) | Omit the universal encoding detector, its listener and Mozilla classes. Tika can use the ICU detector. Encoding guesses may change for embedded text without an explicit charset. |

## Evidence and notices

[components.json](components.json) pins the upstream application, 59 selected
Maven dependencies and the output SHA-256. The component license identifiers
describe primary terms. Individual bundled files can have additional terms.
The input JARs identify the entries to retain. The builder takes their actual
bytes from the pinned Apache application and filters Java service lists,
marking those changes under [Apache-2.0 section 4](https://www.apache.org/licenses/LICENSE-2.0).
The output uses uncompressed ZIP entries with a fixed timestamp and platform
to reproduce the same digest on Windows and Linux.

Keep these paths inside the JAR.

- `LICENSE`, `META-INF/LICENSE`, `META-INF/NOTICE`, `META-INF/jsoup/LICENSE` and
  `META-INF/DEPENDENCIES` retain the original upstream disclosures. The last
  file lists all 109 dependencies of the original application, including
  removed libraries.
- `AIDocPrep/CHANGES.txt` explains the selected build. `AIDocPrep/components.json`
  lists the inputs for this build.
- `AIDocPrep/licenses/` includes supplementary dependency notices, the BSD
  header from the Curves API 1.08 source and the pinned [Unicode and ICU
  notices](https://github.com/unicode-org/icu/blob/049e0d6a420629ac7db77256987d083a563287b5/LICENSE)
  for the encoding detector.

## Rebuild and verify

The downloader uses up to three concurrent transfers. If Maven Central returns HTTP 429, the build switches Maven requests to Google's Maven Central mirror for the remainder of the process. Every archive must match its original SHA-256 before it enters the cache. Offline builds use only verified cache entries.

Run from the repository root with Python 3.11 or later and the default local
runtime. Use a separate directory for the reduced JAR to preserve the original.

```sh
python setup_tika.py
python container/tika/build.py build .runtime/tika-app-3.4.0.jar .scratch/office/tika-app-3.4.0.jar --cache .scratch/maven
python container/tika/build.py verify .scratch/office/tika-app-3.4.0.jar
python container/tika/build.py sources --cache .scratch/office-sources
python -m unittest tests.test_tika_build
AIDOCPREP_RUNTIME="$PWD/.scratch/office" python -m unittest tests.test_formats.CompatibilityFormats
```

The first build downloads the selected Maven JARs, Curves API source and ICU
license. Add `--offline` to repeat `build` or `sources` with its populated cache.
The source command retrieves the 59 available source archives for review.
[Adobe XMPCore 6.1.11](https://repo.maven.apache.org/maven2/com/adobe/xmp/xmpcore/6.1.11/)
has no Maven sources classifier. Its BSD-3-Clause copyright, conditions and
disclaimer are in the retained `META-INF/LICENSE`.

For a version update, review every selected artifact and its source and notice
hashes, inspect the class and service changes, and run the full offline format
tests before accepting a new output digest. A matching JAR alone does not
establish that the complete image is ready for distribution.
