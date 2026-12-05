# XML cases 205–404

[Benchmark setup and execution](../README.md) · [Previous cases 001–200](../checklists/xml.md)

IDs 205–396 are development cases. IDs 397–404 are reserved holdouts. Each row adds its own required observation to the group’s source assertion. Freeze the exact expected values and a result that would fail before running each case. The source assertion always applies to the complete result when a preview intentionally omits the target.

Choose only legal native representations for completeness cases. For a recovery case, use an ordinary local failure and label the supported status, diagnostics and surviving content. Verify native properties with an independent reader, renderer or record inspection before judging AIDocPrep. See the benchmark guide for fixture qualification and reference eligibility.

## 205–212 · Native source

**Source feature** — Attribute prefix rebinds while same local attr name persists.

**Required source result** — distinct expanded attribute identities retain correct ownership.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-205 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-206 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-207 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-208 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-209 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-210 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-211 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-212 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 213–220 · Native source

**Source feature** — Declared local namespace URI contains slash and attr looks like pointer syntax.

**Required source result** — path encoding differentiates exact names.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-213 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-214 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-215 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-216 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-217 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-218 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-219 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-220 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 221–228 · Native source

**Source feature** — xml:space inheritance is reset within a child.

**Required source result** — significant text and general collapse stay scoped.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-221 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-222 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-223 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-224 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-225 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-226 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-227 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-228 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 229–236 · Native source

**Source feature** — Adjacent CDATA and ordinary XML data meet on a mixed content boundary.

**Required source result** — ordering and approved coalescing preserve literal text.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-229 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-230 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-231 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-232 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-233 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-234 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-235 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-236 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 237–244 · Native source

**Source feature** — Near-identical namespace URI values occur for two sibling branches.

**Required source result** — exact paths and owner data stay separate.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-237 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-238 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-239 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-240 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-241 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-242 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-243 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-244 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 245–252 · Native source

**Source feature** — Character references insert tabs inside attribute while an adjacent literal newline is normalized.

**Required source result** — expected XML whitespace and roles remain.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-245 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-246 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-247 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-248 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-249 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-250 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-251 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-252 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 253–260 · Native source

**Source feature** — ISO-8859-1 input contains non-ASCII tag and value.

**Required source result** — exact declared decoding and path ownership.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-253 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-254 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-255 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-256 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-257 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-258 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-259 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-260 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 261–268 · Native source

**Source feature** — Default namespace root has same local-name unprefixed and prefixed attributes.

**Required source result** — no-namespace attribute remains distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-261 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-262 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-263 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-264 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-265 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-266 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-267 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-268 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 269–276 · Native source

**Source feature** — Multiple empty children surround two identical populated repeating children.

**Required source result** — final child ordinals remain tied to their real source slots.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-269 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-270 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-271 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-272 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-273 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-274 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-275 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-276 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 277–284 · Native source

**Source feature** — An attribute and a child share same spelling but different typed-looking tokens.

**Required source result** — distinctly labelled projection preserves both.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-277 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-278 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-279 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-280 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-281 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-282 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-283 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-284 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 285–292 · Native source

**Source feature** — A valid in-root processing instruction occurs between ordinary raw and escaped text.

**Required source result** — ignores declared nontext data and maintains order.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-285 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-286 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-287 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-288 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-289 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-290 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-291 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-292 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 293–300 · Native source

**Source feature** — Damaged small export lacks the final matching tag.

**Required source result** — existing controlled failure verdict keeps it out of complete-source passes.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-293 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| XML-294 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| XML-295 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| XML-296 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| XML-297 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| XML-298 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| XML-299 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| XML-300 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 301–308 · Upload and export

**Source feature** — Attribute prefix rebinds while same local attr name persists.

**Required source result** — distinct expanded attribute identities retain correct ownership.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-301 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-302 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-303 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-304 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-305 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-306 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-307 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-308 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 309–316 · Upload and export

**Source feature** — Declared local namespace URI contains slash and attr looks like pointer syntax.

**Required source result** — path encoding differentiates exact names.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-309 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-310 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-311 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-312 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-313 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-314 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-315 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-316 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 317–324 · Upload and export

**Source feature** — xml:space inheritance is reset within a child.

**Required source result** — significant text and general collapse stay scoped.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-317 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-318 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-319 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-320 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-321 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-322 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-323 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-324 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 325–332 · Upload and export

**Source feature** — Adjacent CDATA and ordinary XML data meet on a mixed content boundary.

**Required source result** — ordering and approved coalescing preserve literal text.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-325 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-326 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-327 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-328 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-329 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-330 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-331 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-332 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 333–340 · Upload and export

**Source feature** — Near-identical namespace URI values occur for two sibling branches.

**Required source result** — exact paths and owner data stay separate.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-333 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-334 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-335 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-336 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-337 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-338 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-339 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-340 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 341–348 · Upload and export

**Source feature** — Character references insert tabs inside attribute while an adjacent literal newline is normalized.

**Required source result** — expected XML whitespace and roles remain.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-341 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-342 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-343 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-344 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-345 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-346 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-347 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-348 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 349–356 · Upload and export

**Source feature** — ISO-8859-1 input contains non-ASCII tag and value.

**Required source result** — exact declared decoding and path ownership.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-349 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-350 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-351 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-352 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-353 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-354 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-355 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-356 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 357–364 · Upload and export

**Source feature** — Default namespace root has same local-name unprefixed and prefixed attributes.

**Required source result** — no-namespace attribute remains distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-357 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-358 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-359 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-360 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-361 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-362 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-363 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-364 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 365–372 · Upload and export

**Source feature** — Multiple empty children surround two identical populated repeating children.

**Required source result** — final child ordinals remain tied to their real source slots.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-365 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-366 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-367 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-368 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-369 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-370 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-371 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-372 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 373–380 · Upload and export

**Source feature** — An attribute and a child share same spelling but different typed-looking tokens.

**Required source result** — distinctly labelled projection preserves both.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-373 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-374 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-375 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-376 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-377 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-378 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-379 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-380 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 381–388 · Upload and export

**Source feature** — A valid in-root processing instruction occurs between ordinary raw and escaped text.

**Required source result** — ignores declared nontext data and maintains order.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-381 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-382 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-383 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-384 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-385 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-386 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-387 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-388 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 389–396 · Upload and export

**Source feature** — Damaged small export lacks the final matching tag.

**Required source result** — existing controlled failure verdict keeps it out of complete-source passes.

| Case | Probe | Additional check |
| --- | --- | --- |
| XML-389 | Nested ownership | Upload the valid format inside an ordinary ZIP with a healthy namesake elsewhere. Verify both targets under their full member paths and compare direct and nested projections. |
| XML-390 | Nested partial result | Put an ordinary unreadable sibling before the valid format and an end marker after it. Verify the partial result, warning owner and both later results. Early termination or warning drift fails. |
| XML-391 | Canonical and convert export | Use identical bytes on /api/document and /api/convert. Compare the target's canonical facts with the full JSON projection and check the source literal in parsed HTML. |
| XML-392 | Workspace element cutoff | Place the exact target after 120 small projected elements. Assert expected preview omission, exact full JSON and HTML presence, complete count and a valid last included preview element. |
| XML-393 | Workspace byte cutoff | Use fewer than 120 projected elements and cross the existing 256 KiB preview threshold with legitimate source text. Assert byte-driven target omission from preview and intact target in both full exports. |
| XML-394 | Detection and name normalization | Run the same source under its normal name and a separately prelabelled supported alias or anonymous route. Check exact format projection and normalized source name or the published controlled result. |
| XML-395 | Same name, different content | Submit two independently labelled files with the same upload name. Verify new document-local IDs, different target values and warnings owned by each request. Leaked text or stale IDs fail. |
| XML-396 | Recovery on the same service | Submit a controlled, ordinary rejected upload of this format, followed by the valid feature-bearing input. Verify the first status and code, then the exact target and absence of inherited warnings. |

## 397–404 · Held-out qualification

Reserve specimens and producer/source families up front. Keep concrete specimen identities and frozen labels in the holdout manifest. Source a replacement from a new family if this specimen informs tuning.

| Case | Intended unseen source | Source fact to freeze | Additional check |
| --- | --- | --- | --- |
| XML-397 | Independent minimal specimen · small status object | Attribute prefix rebinds while same local attr name persists. Expected result — distinct expanded attribute identities retain correct ownership. | A separately authored source isolates this feature. Require the exact source assertion with no tuning fixture ancestor. |
| XML-398 | Unseen adjacent owner · adjacent event owners | Declared local namespace URI contains slash and attr looks like pointer syntax. Expected result — path encoding differentiates exact names. | A separately authored source contains two nearby owners with similar values. Freeze both exact owner/value pairs and require them in original order. |
| XML-399 | Unseen repeated labels · recurring events in an extract | xml:space inheritance is reset within a child. Expected result — significant text and general collapse stay scoped. | An independent source naturally repeats the target with different neighbours. Freeze count, separate provenance and the labelled neighbours. |
| XML-400 | Unseen fallback decision · alternate export representation | Character references insert tabs inside attribute while an adjacent literal newline is normalized. Expected result — expected XML whitespace and roles remain. | An independent exporter provides a real alternate version of a source field. Freeze the approved selected content and excluded competing content. |
| XML-401 | Unseen late target · late index or event | Multiple empty children surround two identical populated repeating children. Expected result — final child ordinals remain tied to their real source slots. | An unseen multi-unit source puts the target near a meaningful end boundary. Freeze its ordinal, characters and neighbour so tail loss is detectable. |
| XML-402 | Unseen recovery · partially recovered local records | An attribute and a child share same spelling but different typed-looking tokens. Expected result — distinctly labelled projection preserves both. | Use an independent healthy source in a naturally incomplete but small workflow, such as an ordinary unreadable sibling. Freeze healthy content and the exact scope of partial status or rejection. |
| XML-403 | Unseen representation · export from a different data producer | A valid in-root processing instruction occurs between ordinary raw and escaped text. Expected result — ignores declared nontext data and maintains order. | Source a materially different native encoding or producer excluded from tuning. Verify the representation independently and freeze the same source-specific assertion. |
| XML-404 | Unseen composite document · nested service report | Damaged small export lacks the final matching tag. Expected result — existing controlled failure verdict keeps it out of complete-source passes. Also include this independent condition in the same source family · adjacent CDATA and ordinary XML data meet on a mixed content boundary. Additional expected result — ordering and approved coalescing preserve literal text. | Combine two independently observable native source facts in a separately authored workflow. Freeze their exact owner assignments, order and output status before first conversion. |
