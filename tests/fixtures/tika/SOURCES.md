These binary regression inputs come from Apache Tika release 3.2.3. Original license and notice files accompany them.

- testWORD.doc, testPPT.ppt, testEXCEL.xls, testEXCEL.xlsb, testMSG.msg and testEXCEL_protected_passtika.xlsx (stored here as encrypted.xlsx) are from the [Microsoft parser test documents](https://github.com/apache/tika/tree/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-microsoft-module/src/test/resources/test-documents).
- wordperfect.wpd is [testWordPerfect.wpd](https://github.com/apache/tika/blob/3.2.3/tika-parsers/tika-parsers-standard/tika-parsers-standard-modules/tika-parser-miscoffice-module/src/test/resources/test-documents/testWordPerfect.wpd).

The HTML import and RTF table fixtures also come from the Microsoft parser test documents. The [corpus manifest](../../corpus_sources.json) identifies them by URL and SHA-256.

The two GovDocs budget chart files are external test inputs. The project keeps their upstream URLs, digests and validation fingerprints. To reproduce the embedded-chart checks, review the upstream terms and run the following from the repository root.

```sh
python tests/fetch_corpus.py testMSChart-govdocs-428996.ppt testMSChart-govdocs-428996.pptx
```

The local cache lives under `.runtime/corpus/files/`. The chart tests verify each file before reading it. Keep cached files and derivatives out of source releases.
