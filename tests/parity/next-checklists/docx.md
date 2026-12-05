# DOCX cases 205–404

[Benchmark setup and execution](../README.md) · [Previous cases 001–200](../checklists/docx.md)

IDs 205–396 are development cases. IDs 397–404 are reserved holdouts. Each row adds its own required observation to the group’s source assertion. Freeze the exact expected values and a result that would fail before running each case. The source assertion always applies to the complete result when a preview intentionally omits the target.

Choose only legal native representations for completeness cases. For a recovery case, use an ordinary local failure and label the supported status, diagnostics and surviving content. Verify native properties with an independent reader, renderer or record inspection before judging AIDocPrep. See the benchmark guide for fixture qualification and reference eligibility.

## 205–212 · Native source

**Source feature** — Move-from and move-to revision markup surround retained running text.

**Required source result** — accepted projection keeps one moved occurrence at target position.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-205 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-206 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-207 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-208 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-209 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-210 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-211 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-212 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 213–220 · Native source

**Source feature** — A block content control shows a real value while fallback placeholder text differs.

**Required source result** — selected visible value owns the appropriate region.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-213 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-214 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-215 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-216 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-217 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-218 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-219 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-220 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 221–228 · Native source

**Source feature** — Nested fields use complex field characters with split instruction runs and documented cached output.

**Required source result** — select cached results with neighbouring text intact.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-221 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-222 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-223 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-224 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-225 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-226 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-227 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-228 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 229–236 · Native source

**Source feature** — Comment reply chain duplicates body marker with separate note IDs.

**Required source result** — body and represented notes stay distinctly owned.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-229 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-230 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-231 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-232 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-233 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-234 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-235 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-236 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 237–244 · Native source

**Source feature** — First-page section uses header reference inheritance through next section.

**Required source result** — labelled stories follow resolved source declarations.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-237 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-238 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-239 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-240 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-241 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-242 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-243 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-244 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 245–252 · Native source

**Source feature** — Two footnotes use repeated custom symbols but different note IDs.

**Required source result** — notes remain attached to their authored references.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-245 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-246 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-247 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-248 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-249 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-250 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-251 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-252 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 253–260 · Native source

**Source feature** — Table uses gridBefore in first row and gridAfter in final row.

**Required source result** — exact physical columns remain stable without shifting merged neighbours.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-253 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-254 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-255 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-256 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-257 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-258 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-259 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-260 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 261–268 · Native source

**Source feature** — Insertion splits across bookmark and list paragraph.

**Required source result** — accepted text retains its intended list and bookmark-local projection.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-261 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-262 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-263 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-264 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-265 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-266 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-267 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-268 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 269–276 · Native source

**Source feature** — Localized linked paragraph style provides heading semantics while actual style name differs.

**Required source result** — heading and body text preserve agreed semantic roles.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-269 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-270 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-271 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-272 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-273 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-274 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-275 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-276 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 277–284 · Native source

**Source feature** — A relationship-backed hyperlink wraps a nested formatted run and superscript digit.

**Required source result** — link text and formatting stay aligned.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-277 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-278 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-279 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-280 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-281 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-282 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-283 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-284 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 285–292 · Native source

**Source feature** — Literal tab and line-break elements appear in different nested runs within same table cell.

**Required source result** — exact source value stays in its cell.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-285 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-286 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-287 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-288 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-289 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-290 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-291 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-292 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 293–300 · Native source

**Source feature** — An alternate-content choice has a supported text shape and a fallback picture with different visible words.

**Required source result** — selected projection keeps expected shape text once.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-293 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| DOCX-294 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| DOCX-295 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| DOCX-296 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| DOCX-297 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| DOCX-298 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| DOCX-299 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| DOCX-300 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 301–308 · Upload and export

**Source feature** — Move-from and move-to revision markup surround retained running text.

**Required source result** — accepted projection keeps one moved occurrence at target position.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-301 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-302 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-303 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-304 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-305 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-306 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-307 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-308 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 309–316 · Upload and export

**Source feature** — A block content control shows a real value while fallback placeholder text differs.

**Required source result** — selected visible value owns the appropriate region.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-309 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-310 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-311 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-312 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-313 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-314 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-315 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-316 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 317–324 · Upload and export

**Source feature** — Nested fields use complex field characters with split instruction runs and documented cached output.

**Required source result** — select cached results with neighbouring text intact.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-317 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-318 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-319 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-320 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-321 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-322 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-323 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-324 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 325–332 · Upload and export

**Source feature** — Comment reply chain duplicates body marker with separate note IDs.

**Required source result** — body and represented notes stay distinctly owned.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-325 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-326 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-327 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-328 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-329 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-330 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-331 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-332 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 333–340 · Upload and export

**Source feature** — First-page section uses header reference inheritance through next section.

**Required source result** — labelled stories follow resolved source declarations.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-333 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-334 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-335 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-336 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-337 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-338 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-339 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-340 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 341–348 · Upload and export

**Source feature** — Two footnotes use repeated custom symbols but different note IDs.

**Required source result** — notes remain attached to their authored references.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-341 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-342 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-343 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-344 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-345 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-346 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-347 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-348 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 349–356 · Upload and export

**Source feature** — Table uses gridBefore in first row and gridAfter in final row.

**Required source result** — exact physical columns remain stable without shifting merged neighbours.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-349 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-350 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-351 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-352 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-353 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-354 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-355 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-356 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 357–364 · Upload and export

**Source feature** — Insertion splits across bookmark and list paragraph.

**Required source result** — accepted text retains its intended list and bookmark-local projection.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-357 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-358 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-359 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-360 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-361 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-362 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-363 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-364 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 365–372 · Upload and export

**Source feature** — Localized linked paragraph style provides heading semantics while actual style name differs.

**Required source result** — heading and body text preserve agreed semantic roles.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-365 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-366 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-367 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-368 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-369 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-370 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-371 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-372 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 373–380 · Upload and export

**Source feature** — A relationship-backed hyperlink wraps a nested formatted run and superscript digit.

**Required source result** — link text and formatting stay aligned.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-373 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-374 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-375 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-376 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-377 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-378 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-379 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-380 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 381–388 · Upload and export

**Source feature** — Literal tab and line-break elements appear in different nested runs within same table cell.

**Required source result** — exact source value stays in its cell.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-381 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-382 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-383 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-384 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-385 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-386 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-387 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-388 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 389–396 · Upload and export

**Source feature** — An alternate-content choice has a supported text shape and a fallback picture with different visible words.

**Required source result** — selected projection keeps expected shape text once.

| Case | Probe | Additional check |
| --- | --- | --- |
| DOCX-389 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| DOCX-390 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| DOCX-391 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| DOCX-392 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| DOCX-393 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| DOCX-394 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| DOCX-395 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| DOCX-396 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 397–404 · Held-out qualification

Reserve specimens and producer/source families up front. Keep concrete specimen identities and frozen labels in the holdout manifest. Source a replacement from a new family if this specimen informs tuning.

| Case | Intended unseen source | Source fact to freeze | Additional check |
| --- | --- | --- | --- |
| DOCX-397 | Independent minimal specimen · separately authored memo | Move-from and move-to revision markup surround retained running text. Expected result — accepted projection keeps one moved occurrence at target position. | A separately authored source isolates this feature. Require the exact source assertion with no tuning fixture ancestor. |
| DOCX-398 | Unseen adjacent owner · paired form entries | A block content control shows a real value while fallback placeholder text differs. Expected result — selected visible value owns the appropriate region. | A separately authored source contains two nearby owners with similar values. Freeze both exact owner/value pairs and require them in original order. |
| DOCX-399 | Unseen repeated labels · standardised form reused across sections | Nested fields use complex field characters with split instruction runs and documented cached output. Expected result — select cached results with neighbouring text intact. | An independent source naturally repeats the target with different neighbours. Freeze count, separate provenance and the labelled neighbours. |
| DOCX-400 | Unseen fallback decision · reviewed and alternative draft | Two footnotes use repeated custom symbols but different note IDs. Expected result — notes remain attached to their authored references. | An independent exporter provides a real alternate version of a source field. Freeze the approved selected content and excluded competing content. |
| DOCX-401 | Unseen late target · late contract schedule | Localized linked paragraph style provides heading semantics while actual style name differs. Expected result — heading and body text preserve agreed semantic roles. | An unseen multi-unit source puts the target near a meaningful end boundary. Freeze its ordinal, characters and neighbour so tail loss is detectable. |
| DOCX-402 | Unseen recovery · recovered project bundle | A relationship-backed hyperlink wraps a nested formatted run and superscript digit. Expected result — link text and formatting stay aligned. | Use an independent healthy source in a naturally incomplete but small workflow, such as an ordinary unreadable sibling. Freeze healthy content and the exact scope of partial status or rejection. |
| DOCX-403 | Unseen representation · different word processor export | Literal tab and line-break elements appear in different nested runs within same table cell. Expected result — exact source value stays in its cell. | Source a materially different native encoding or producer excluded from tuning. Verify the representation independently and freeze the same source-specific assertion. |
| DOCX-404 | Unseen composite document · manual with forms and notes | An alternate-content choice has a supported text shape and a fallback picture with different visible words. Expected result — selected projection keeps expected shape text once. Also include this independent condition in the same source family · comment reply chain duplicates body marker with separate note IDs. Additional expected result — body and represented notes stay distinctly owned. | Combine two independently observable native source facts in a separately authored workflow. Freeze their exact owner assignments, order and output status before first conversion. |
