# IPYNB cases 205–404

[Benchmark setup and execution](../README.md) · [Previous cases 001–200](../checklists/ipynb.md)

IDs 205–396 are development cases. IDs 397–404 are reserved holdouts. Each row adds its own required observation to the group’s source assertion. Freeze the exact expected values and a result that would fail before running each case. The source assertion always applies to the complete result when a preview intentionally omits the target.

Choose only legal native representations for completeness cases. For a recovery case, use an ordinary local failure and label the supported status, diagnostics and surviving content. Verify native properties with an independent reader, renderer or record inspection before judging AIDocPrep. See the benchmark guide for fixture qualification and reference eligibility.

## 205–212 · Native source

**Source feature** — Saved output uses a display ID referenced from another cell's metadata.

**Required source result** — declared projection keeps correct saved output owners.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-205 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-206 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-207 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-208 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-209 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-210 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-211 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-212 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 213–220 · Native source

**Source feature** — Two cells reference same attachment filename with different embedded records.

**Required source result** — exported anchors remain cell-local under declared policy.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-213 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-214 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-215 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-216 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-217 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-218 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-219 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-220 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 221–228 · Native source

**Source feature** — Empty code cell has execution count while filled code cell has output without count.

**Required source result** — authored ordinal controls ownership.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-221 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-222 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-223 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-224 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-225 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-226 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-227 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-228 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 229–236 · Native source

**Source feature** — Duplicate cell IDs from older exporter.

**Required source result** — preserve separate cells and physical order.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-229 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-230 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-231 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-232 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-233 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-234 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-235 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-236 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 237–244 · Native source

**Source feature** — A raw cell of advertised LaTeX MIME type includes escaped braces.

**Required source result** — literal source and neighbouring cells remain distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-237 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-238 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-239 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-240 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-241 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-242 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-243 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-244 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 245–252 · Native source

**Source feature** — An error output with limited diagnostic text precedes a valid rich display.

**Required source result** — keep error and following output independently.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-245 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-246 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-247 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-248 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-249 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-250 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-251 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-252 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 253–260 · Native source

**Source feature** — A saved result has Markdown and HTML representations with different text.

**Required source result** — one agreed representation and its owner are recorded.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-253 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-254 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-255 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-256 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-257 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-258 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-259 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-260 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 261–268 · Native source

**Source feature** — Two v3 worksheets with matching headings contain distinct outputs.

**Required source result** — keep worksheets' source order and associations.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-261 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-262 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-263 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-264 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-265 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-266 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-267 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-268 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 269–276 · Native source

**Source feature** — Nonvisible cell tags resemble commands and cell body is meaningful inert text.

**Required source result** — read source content under established tag policy.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-269 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-270 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-271 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-272 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-273 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-274 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-275 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-276 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 277–284 · Native source

**Source feature** — An output splits one emoji across saved text components.

**Required source result** — retain supported exact logical output and cell identity.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-277 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-278 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-279 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-280 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-281 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-282 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-283 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-284 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 285–292 · Native source

**Source feature** — A saved dataframe HTML table contains an inner nested table with conflicting total.

**Required source result** — source-labelled surviving matrix and owner remain exact.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-285 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-286 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-287 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-288 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-289 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-290 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-291 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-292 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 293–300 · Native source

**Source feature** — New kernel starts and reuses execution counts across cells.

**Required source result** — order by cell position with no result reuse.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-293 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| IPYNB-294 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| IPYNB-295 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| IPYNB-296 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| IPYNB-297 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| IPYNB-298 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| IPYNB-299 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| IPYNB-300 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 301–308 · Upload and export

**Source feature** — Saved output uses a display ID referenced from another cell's metadata.

**Required source result** — declared projection keeps correct saved output owners.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-301 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-302 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-303 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-304 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-305 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-306 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-307 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-308 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 309–316 · Upload and export

**Source feature** — Two cells reference same attachment filename with different embedded records.

**Required source result** — exported anchors remain cell-local under declared policy.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-309 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-310 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-311 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-312 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-313 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-314 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-315 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-316 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 317–324 · Upload and export

**Source feature** — Empty code cell has execution count while filled code cell has output without count.

**Required source result** — authored ordinal controls ownership.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-317 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-318 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-319 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-320 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-321 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-322 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-323 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-324 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 325–332 · Upload and export

**Source feature** — Duplicate cell IDs from older exporter.

**Required source result** — preserve separate cells and physical order.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-325 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-326 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-327 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-328 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-329 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-330 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-331 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-332 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 333–340 · Upload and export

**Source feature** — A raw cell of advertised LaTeX MIME type includes escaped braces.

**Required source result** — literal source and neighbouring cells remain distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-333 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-334 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-335 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-336 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-337 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-338 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-339 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-340 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 341–348 · Upload and export

**Source feature** — An error output with limited diagnostic text precedes a valid rich display.

**Required source result** — keep error and following output independently.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-341 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-342 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-343 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-344 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-345 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-346 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-347 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-348 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 349–356 · Upload and export

**Source feature** — A saved result has Markdown and HTML representations with different text.

**Required source result** — one agreed representation and its owner are recorded.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-349 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-350 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-351 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-352 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-353 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-354 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-355 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-356 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 357–364 · Upload and export

**Source feature** — Two v3 worksheets with matching headings contain distinct outputs.

**Required source result** — keep worksheets' source order and associations.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-357 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-358 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-359 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-360 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-361 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-362 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-363 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-364 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 365–372 · Upload and export

**Source feature** — Nonvisible cell tags resemble commands and cell body is meaningful inert text.

**Required source result** — read source content under established tag policy.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-365 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-366 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-367 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-368 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-369 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-370 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-371 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-372 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 373–380 · Upload and export

**Source feature** — An output splits one emoji across saved text components.

**Required source result** — retain supported exact logical output and cell identity.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-373 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-374 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-375 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-376 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-377 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-378 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-379 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-380 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 381–388 · Upload and export

**Source feature** — A saved dataframe HTML table contains an inner nested table with conflicting total.

**Required source result** — source-labelled surviving matrix and owner remain exact.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-381 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-382 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-383 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-384 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-385 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-386 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-387 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-388 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 389–396 · Upload and export

**Source feature** — New kernel starts and reuses execution counts across cells.

**Required source result** — order by cell position with no result reuse.

| Case | Probe | Additional check |
| --- | --- | --- |
| IPYNB-389 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| IPYNB-390 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| IPYNB-391 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| IPYNB-392 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| IPYNB-393 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| IPYNB-394 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| IPYNB-395 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| IPYNB-396 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 397–404 · Held-out qualification

Reserve specimens and producer/source families up front. Keep concrete specimen identities and frozen labels in the holdout manifest. Source a replacement from a new family if this specimen informs tuning.

| Case | Intended unseen source | Source fact to freeze | Additional check |
| --- | --- | --- | --- |
| IPYNB-397 | Independent minimal specimen · saved teaching notebook | Saved output uses a display ID referenced from another cell's metadata. Expected result — declared projection keeps correct saved output owners. | A separately authored source isolates this feature. Require the exact source assertion with no tuning fixture ancestor. |
| IPYNB-398 | Unseen adjacent owner · adjacent lab results | Two cells reference same attachment filename with different embedded records. Expected result — exported anchors remain cell-local under declared policy. | A separately authored source contains two nearby owners with similar values. Freeze both exact owner/value pairs and require them in original order. |
| IPYNB-399 | Unseen repeated labels · recurring research outputs | Empty code cell has execution count while filled code cell has output without count. Expected result — authored ordinal controls ownership. | An independent source naturally repeats the target with different neighbours. Freeze count, separate provenance and the labelled neighbours. |
| IPYNB-400 | Unseen fallback decision · alternate saved display | An error output with limited diagnostic text precedes a valid rich display. Expected result — keep error and following output independently. | An independent exporter provides a real alternate version of a source field. Freeze the approved selected content and excluded competing content. |
| IPYNB-401 | Unseen late target · closing analysis cell | Nonvisible cell tags resemble commands and cell body is meaningful inert text. Expected result — read source content under established tag policy. | An unseen multi-unit source puts the target near a meaningful end boundary. Freeze its ordinal, characters and neighbour so tail loss is detectable. |
| IPYNB-402 | Unseen recovery · incomplete lab export bundle | An output splits one emoji across saved text components. Expected result — retain supported exact logical output and cell identity. | Use an independent healthy source in a naturally incomplete but small workflow, such as an ordinary unreadable sibling. Freeze healthy content and the exact scope of partial status or rejection. |
| IPYNB-403 | Unseen representation · notebook saved by a different frontend | A saved dataframe HTML table contains an inner nested table with conflicting total. Expected result — source-labelled surviving matrix and owner remain exact. | Source a materially different native encoding or producer excluded from tuning. Verify the representation independently and freeze the same source-specific assertion. |
| IPYNB-404 | Unseen composite document · analysis notebook with prose and output | New kernel starts and reuses execution counts across cells. Expected result — order by cell position with no result reuse. Also include this independent condition in the same source family · duplicate cell IDs from older exporter. Additional expected result — preserve separate cells and physical order. | Combine two independently observable native source facts in a separately authored workflow. Freeze their exact owner assignments, order and output status before first conversion. |
