# ZIP cases 205–404

[Benchmark setup and execution](../README.md) · [Previous cases 001–200](../checklists/zip.md)

IDs 205–396 are development cases. IDs 397–404 are reserved holdouts. Each row adds its own required observation to the group’s source assertion. Freeze the exact expected values and a result that would fail before running each case. The source assertion always applies to the complete result when a preview intentionally omits the target.

Choose only legal native representations for completeness cases. For a recovery case, use an ordinary local failure and label the supported status, diagnostics and surviving content. Verify native properties with an independent reader, renderer or record inspection before judging AIDocPrep. See the benchmark guide for fixture qualification and reference eligibility.

## 205–212 · Native source

**Source feature** — ZIP64 archive stores small actual payloads but uses extended size records.

**Required source result** — contents and owners decode under the real directory.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-205 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-206 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-207 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-208 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-209 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-210 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-211 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-212 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 213–220 · Native source

**Source feature** — Unicode path extra field overrides a matching legacy filename where the current library supports it.

**Required source result** — effective path choice and payload remain traceable.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-213 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-214 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-215 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-216 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-217 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-218 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-219 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-220 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 221–228 · Native source

**Source feature** — CP437 path is visually confusable with a separate UTF-8 path.

**Required source result** — names and payload ownership remain distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-221 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-222 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-223 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-224 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-225 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-226 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-227 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-228 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 229–236 · Native source

**Source feature** — Physical local header order differs from central directory order.

**Required source result** — documented ordering and byte association stay stable.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-229 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-230 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-231 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-232 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-233 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-234 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-235 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-236 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 237–244 · Native source

**Source feature** — Valid BZIP2 member precedes DEFLATE file.

**Required source result** — readable sibling and actual per-method supported outcome stay clear.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-237 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-238 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-239 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-240 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-241 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-242 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-243 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-244 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 245–252 · Native source

**Source feature** — Valid ZIP LZMA member next to a stored billing note.

**Required source result** — real decoder capability and both dispositions are recorded.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-245 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-246 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-247 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-248 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-249 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-250 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-251 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-252 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 253–260 · Native source

**Source feature** — Detectable structured data uses a generic extension with neighbouring similarly named text.

**Required source result** — extraction type stays within each source member.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-253 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-254 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-255 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-256 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-257 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-258 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-259 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-260 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 261–268 · Native source

**Source feature** — A nested archive contains a child with valid empty result and another with content.

**Required source result** — known empty policy and full chain stay visible.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-261 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-262 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-263 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-264 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-265 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-266 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-267 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-268 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 269–276 · Native source

**Source feature** — Archive has normal directory entry and ordinary file sharing stem.

**Required source result** — data owner is correct with no fake directory text.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-269 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-270 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-271 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-272 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-273 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-274 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-275 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-276 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 277–284 · Native source

**Source feature** — Malformed optional member precedes valid native Office file.

**Required source result** — recovery retains expected Office anchor and warning source.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-277 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-278 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-279 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-280 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-281 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-282 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-283 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-284 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 285–292 · Native source

**Source feature** — Independent names use Unicode combining sequences and precomposed equivalents.

**Required source result** — cross-member name distinction and count stay precise.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-285 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-286 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-287 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-288 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-289 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-290 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-291 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-292 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 293–300 · Native source

**Source feature** — Final ZIP directory record follows a readable late file.

**Required source result** — content is complete without phantom final member text.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-293 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ZIP-294 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ZIP-295 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ZIP-296 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ZIP-297 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ZIP-298 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ZIP-299 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ZIP-300 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 301–308 · Upload and export

**Source feature** — ZIP64 archive stores small actual payloads but uses extended size records.

**Required source result** — contents and owners decode under the real directory.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-301 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-302 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-303 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-304 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-305 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-306 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-307 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-308 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 309–316 · Upload and export

**Source feature** — Unicode path extra field overrides a matching legacy filename where the current library supports it.

**Required source result** — effective path choice and payload remain traceable.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-309 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-310 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-311 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-312 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-313 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-314 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-315 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-316 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 317–324 · Upload and export

**Source feature** — CP437 path is visually confusable with a separate UTF-8 path.

**Required source result** — names and payload ownership remain distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-317 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-318 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-319 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-320 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-321 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-322 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-323 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-324 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 325–332 · Upload and export

**Source feature** — Physical local header order differs from central directory order.

**Required source result** — documented ordering and byte association stay stable.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-325 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-326 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-327 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-328 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-329 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-330 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-331 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-332 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 333–340 · Upload and export

**Source feature** — Valid BZIP2 member precedes DEFLATE file.

**Required source result** — readable sibling and actual per-method supported outcome stay clear.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-333 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-334 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-335 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-336 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-337 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-338 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-339 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-340 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 341–348 · Upload and export

**Source feature** — Valid ZIP LZMA member next to a stored billing note.

**Required source result** — real decoder capability and both dispositions are recorded.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-341 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-342 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-343 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-344 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-345 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-346 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-347 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-348 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 349–356 · Upload and export

**Source feature** — Detectable structured data uses a generic extension with neighbouring similarly named text.

**Required source result** — extraction type stays within each source member.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-349 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-350 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-351 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-352 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-353 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-354 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-355 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-356 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 357–364 · Upload and export

**Source feature** — A nested archive contains a child with valid empty result and another with content.

**Required source result** — known empty policy and full chain stay visible.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-357 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-358 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-359 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-360 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-361 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-362 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-363 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-364 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 365–372 · Upload and export

**Source feature** — Archive has normal directory entry and ordinary file sharing stem.

**Required source result** — data owner is correct with no fake directory text.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-365 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-366 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-367 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-368 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-369 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-370 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-371 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-372 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 373–380 · Upload and export

**Source feature** — Malformed optional member precedes valid native Office file.

**Required source result** — recovery retains expected Office anchor and warning source.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-373 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-374 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-375 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-376 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-377 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-378 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-379 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-380 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 381–388 · Upload and export

**Source feature** — Independent names use Unicode combining sequences and precomposed equivalents.

**Required source result** — cross-member name distinction and count stay precise.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-381 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-382 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-383 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-384 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-385 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-386 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-387 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-388 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 389–396 · Upload and export

**Source feature** — Final ZIP directory record follows a readable late file.

**Required source result** — content is complete without phantom final member text.

| Case | Probe | Additional check |
| --- | --- | --- |
| ZIP-389 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ZIP-390 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ZIP-391 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ZIP-392 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ZIP-393 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ZIP-394 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ZIP-395 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ZIP-396 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 397–404 · Held-out qualification

Reserve specimens and producer/source families up front. Keep concrete specimen identities and frozen labels in the holdout manifest. Source a replacement from a new family if this specimen informs tuning.

| Case | Intended unseen source | Source fact to freeze | Additional check |
| --- | --- | --- | --- |
| ZIP-397 | Independent minimal specimen · two-file bundle | ZIP64 archive stores small actual payloads but uses extended size records. Expected result — contents and owners decode under the real directory. | A separately authored source isolates this feature. Require the exact source assertion with no tuning fixture ancestor. |
| ZIP-398 | Unseen adjacent owner · adjacent member entries | Unicode path extra field overrides a matching legacy filename where the current library supports it. Expected result — effective path choice and payload remain traceable. | A separately authored source contains two nearby owners with similar values. Freeze both exact owner/value pairs and require them in original order. |
| ZIP-399 | Unseen repeated labels · repeated member labels | CP437 path is visually confusable with a separate UTF-8 path. Expected result — names and payload ownership remain distinct. | An independent source naturally repeats the target with different neighbours. Freeze count, separate provenance and the labelled neighbours. |
| ZIP-400 | Unseen fallback decision · different producer archive flags | Valid ZIP LZMA member next to a stored billing note. Expected result — real decoder capability and both dispositions are recorded. | An independent exporter provides a real alternate version of a source field. Freeze the approved selected content and excluded competing content. |
| ZIP-401 | Unseen late target · release bundle tail | Archive has normal directory entry and ordinary file sharing stem. Expected result — data owner is correct with no fake directory text. | An unseen multi-unit source puts the target near a meaningful end boundary. Freeze its ordinal, characters and neighbour so tail loss is detectable. |
| ZIP-402 | Unseen recovery · partially readable archive delivery | Malformed optional member precedes valid native Office file. Expected result — recovery retains expected Office anchor and warning source. | Use an independent healthy source in a naturally incomplete but small workflow, such as an ordinary unreadable sibling. Freeze healthy content and the exact scope of partial status or rejection. |
| ZIP-403 | Unseen representation · archive from independent compressor | Independent names use Unicode combining sequences and precomposed equivalents. Expected result — cross-member name distinction and count stay precise. | Source a materially different native encoding or producer excluded from tuning. Verify the representation independently and freeze the same source-specific assertion. |
| ZIP-404 | Unseen composite document · mixed-format project bundle | Final ZIP directory record follows a readable late file. Expected result — content is complete without phantom final member text. Also include this independent condition in the same source family · physical local header order differs from central directory order. Additional expected result — documented ordering and byte association stay stable. | Combine two independently observable native source facts in a separately authored workflow. Freeze their exact owner assignments, order and output status before first conversion. |
