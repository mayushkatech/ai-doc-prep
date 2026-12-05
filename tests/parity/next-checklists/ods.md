# ODS cases 205–404

[Benchmark setup and execution](../README.md) · [Previous cases 001–200](../checklists/ods.md)

IDs 205–396 are development cases. IDs 397–404 are reserved holdouts. Each row adds its own required observation to the group’s source assertion. Freeze the exact expected values and a result that would fail before running each case. The source assertion always applies to the complete result when a preview intentionally omits the target.

Choose only legal native representations for completeness cases. For a recovery case, use an ordinary local failure and label the supported status, diagnostics and surviving content. Verify native properties with an independent reader, renderer or record inspection before judging AIDocPrep. See the benchmark guide for fixture qualification and reference eligibility.

## 205–212 · Native source

**Source feature** — Percentage cell and adjacent text replica use explicit office:value-type.

**Required source result** — source typed fields and displayed wording stay distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-205 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-206 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-207 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-208 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-209 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-210 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-211 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-212 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 213–220 · Native source

**Source feature** — Repeated row contains a covered merge cell near a real late cell.

**Required source result** — exact visible coordinates and ranges remain coherent.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-213 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-214 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-215 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-216 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-217 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-218 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-219 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-220 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 221–228 · Native source

**Source feature** — Empty-string formula result beside genuinely absent cell.

**Required source result** — approved result type and coordinate distinguish both.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-221 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-222 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-223 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-224 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-225 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-226 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-227 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-228 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 229–236 · Native source

**Source feature** — Formula errors use identical visible spelling to a text cell.

**Required source result** — native error and text keep their own contractual representations.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-229 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-230 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-231 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-232 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-233 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-234 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-235 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-236 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 237–244 · Native source

**Source feature** — Hidden and filtered rows both contain meaningful labels in a visible sheet.

**Required source result** — explicit projection and positions survive.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-237 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-238 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-239 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-240 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-241 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-242 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-243 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-244 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 245–252 · Native source

**Source feature** — A defined print range excludes later populated address while metadata remains inconsistent.

**Required source result** — data projection follows established worksheet scope.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-245 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-246 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-247 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-248 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-249 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-250 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-251 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-252 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 253–260 · Native source

**Source feature** — Currency cell sets office:currency and formatted label different from value.

**Required source result** — accurate intrinsic value and selected display policy stay bound.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-253 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-254 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-255 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-256 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-257 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-258 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-259 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-260 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 261–268 · Native source

**Source feature** — A repeated row of cells includes a multi-paragraph note text with its own authorship.

**Required source result** — grid values and note ownership remain scoped.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-261 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-262 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-263 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-264 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-265 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-266 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-267 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-268 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 269–276 · Native source

**Source feature** — Merged group extends across more than one repeated row.

**Required source result** — actual covered cells and later values do not shift.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-269 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-270 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-271 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-272 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-273 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-274 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-275 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-276 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 277–284 · Native source

**Source feature** — Sheet XML reorders text style definition after sheet data.

**Required source result** — cell display and independently reopened projection stay exact.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-277 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-278 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-279 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-280 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-281 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-282 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-283 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-284 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 285–292 · Native source

**Source feature** — A date type at end of a sparse row has an explicit time-zone suffix.

**Required source result** — literal or canonical value follows established policy at original coordinate.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-285 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-286 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-287 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-288 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-289 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-290 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-291 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-292 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 293–300 · Native source

**Source feature** — Two table header bands contain identical section label but cover different widths.

**Required source result** — source merge ranges and heading owner remain distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-293 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| ODS-294 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| ODS-295 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| ODS-296 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| ODS-297 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| ODS-298 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| ODS-299 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| ODS-300 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 301–308 · Upload and export

**Source feature** — Percentage cell and adjacent text replica use explicit office:value-type.

**Required source result** — source typed fields and displayed wording stay distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-301 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-302 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-303 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-304 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-305 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-306 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-307 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-308 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 309–316 · Upload and export

**Source feature** — Repeated row contains a covered merge cell near a real late cell.

**Required source result** — exact visible coordinates and ranges remain coherent.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-309 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-310 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-311 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-312 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-313 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-314 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-315 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-316 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 317–324 · Upload and export

**Source feature** — Empty-string formula result beside genuinely absent cell.

**Required source result** — approved result type and coordinate distinguish both.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-317 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-318 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-319 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-320 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-321 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-322 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-323 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-324 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 325–332 · Upload and export

**Source feature** — Formula errors use identical visible spelling to a text cell.

**Required source result** — native error and text keep their own contractual representations.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-325 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-326 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-327 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-328 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-329 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-330 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-331 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-332 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 333–340 · Upload and export

**Source feature** — Hidden and filtered rows both contain meaningful labels in a visible sheet.

**Required source result** — explicit projection and positions survive.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-333 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-334 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-335 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-336 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-337 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-338 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-339 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-340 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 341–348 · Upload and export

**Source feature** — A defined print range excludes later populated address while metadata remains inconsistent.

**Required source result** — data projection follows established worksheet scope.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-341 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-342 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-343 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-344 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-345 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-346 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-347 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-348 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 349–356 · Upload and export

**Source feature** — Currency cell sets office:currency and formatted label different from value.

**Required source result** — accurate intrinsic value and selected display policy stay bound.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-349 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-350 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-351 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-352 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-353 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-354 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-355 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-356 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 357–364 · Upload and export

**Source feature** — A repeated row of cells includes a multi-paragraph note text with its own authorship.

**Required source result** — grid values and note ownership remain scoped.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-357 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-358 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-359 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-360 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-361 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-362 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-363 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-364 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 365–372 · Upload and export

**Source feature** — Merged group extends across more than one repeated row.

**Required source result** — actual covered cells and later values do not shift.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-365 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-366 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-367 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-368 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-369 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-370 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-371 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-372 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 373–380 · Upload and export

**Source feature** — Sheet XML reorders text style definition after sheet data.

**Required source result** — cell display and independently reopened projection stay exact.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-373 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-374 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-375 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-376 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-377 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-378 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-379 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-380 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 381–388 · Upload and export

**Source feature** — A date type at end of a sparse row has an explicit time-zone suffix.

**Required source result** — literal or canonical value follows established policy at original coordinate.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-381 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-382 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-383 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-384 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-385 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-386 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-387 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-388 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 389–396 · Upload and export

**Source feature** — Two table header bands contain identical section label but cover different widths.

**Required source result** — source merge ranges and heading owner remain distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| ODS-389 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| ODS-390 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| ODS-391 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| ODS-392 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| ODS-393 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| ODS-394 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| ODS-395 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| ODS-396 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 397–404 · Held-out qualification

Reserve specimens and producer/source families up front. Keep concrete specimen identities and frozen labels in the holdout manifest. Source a replacement from a new family if this specimen informs tuning.

| Case | Intended unseen source | Source fact to freeze | Additional check |
| --- | --- | --- | --- |
| ODS-397 | Independent minimal specimen · inventory worksheet | Percentage cell and adjacent text replica use explicit office:value-type. Expected result — source typed fields and displayed wording stay distinct. | A separately authored source isolates this feature. Require the exact source assertion with no tuning fixture ancestor. |
| ODS-398 | Unseen adjacent owner · cross-sheet ledger | Repeated row contains a covered merge cell near a real late cell. Expected result — exact visible coordinates and ranges remain coherent. | A separately authored source contains two nearby owners with similar values. Freeze both exact owner/value pairs and require them in original order. |
| ODS-399 | Unseen repeated labels · repeated weekly report section | Empty-string formula result beside genuinely absent cell. Expected result — approved result type and coordinate distinguish both. | An independent source naturally repeats the target with different neighbours. Freeze count, separate provenance and the labelled neighbours. |
| ODS-400 | Unseen fallback decision · alternate worksheet representation | A defined print range excludes later populated address while metadata remains inconsistent. Expected result — data projection follows established worksheet scope. | An independent exporter provides a real alternate version of a source field. Freeze the approved selected content and excluded competing content. |
| ODS-401 | Unseen late target · late closeout totals | Merged group extends across more than one repeated row. Expected result — actual covered cells and later values do not shift. | An unseen multi-unit source puts the target near a meaningful end boundary. Freeze its ordinal, characters and neighbour so tail loss is detectable. |
| ODS-402 | Unseen recovery · incomplete workbook delivery bundle | Sheet XML reorders text style definition after sheet data. Expected result — cell display and independently reopened projection stay exact. | Use an independent healthy source in a naturally incomplete but small workflow, such as an ordinary unreadable sibling. Freeze healthy content and the exact scope of partial status or rejection. |
| ODS-403 | Unseen representation · workbook from a different producer | A date type at end of a sparse row has an explicit time-zone suffix. Expected result — literal or canonical value follows established policy at original coordinate. | Source a materially different native encoding or producer excluded from tuning. Verify the representation independently and freeze the same source-specific assertion. |
| ODS-404 | Unseen composite document · operations workbook with totals | Two table header bands contain identical section label but cover different widths. Expected result — source merge ranges and heading owner remain distinct. Also include this independent condition in the same source family · formula errors use identical visible spelling to a text cell. Additional expected result — native error and text keep their own contractual representations. | Combine two independently observable native source facts in a separately authored workflow. Freeze their exact owner assignments, order and output status before first conversion. |
