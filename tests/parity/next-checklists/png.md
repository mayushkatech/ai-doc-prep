# PNG cases 205–404

[Benchmark setup and execution](../README.md) · [Previous cases 001–200](../checklists/png.md)

IDs 205–396 are development cases. IDs 397–404 are reserved holdouts. Each row adds its own required observation to the group’s source assertion. Freeze the exact expected values and a result that would fail before running each case. The source assertion always applies to the complete result when a preview intentionally omits the target.

Choose only legal native representations for completeness cases. For a recovery case, use an ordinary local failure and label the supported status, diagnostics and surviving content. Verify native properties with an independent reader, renderer or record inspection before judging AIDocPrep. See the benchmark guide for fixture qualification and reference eligibility.

## 205–212 · Native source

**Source feature** — Grayscale tRNS value affecting one tone only.

**Required source result** — transparent shade and neighbouring grayscale ink remain distinct.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-205 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-206 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-207 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-208 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-209 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-210 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-211 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-212 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 213–220 · Native source

**Source feature** — RGBA with significant bits declared below full sample precision.

**Required source result** — small typeset labels agree with independently decoded pixels.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-213 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-214 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-215 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-216 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-217 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-218 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-219 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-220 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 221–228 · Native source

**Source feature** — Nonlinear gAMA plus cHRM on a low-saturation notice.

**Required source result** — label remains attached to intended tone band.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-221 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-222 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-223 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-224 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-225 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-226 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-227 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-228 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 229–236 · Native source

**Source feature** — APNG with an independent default cover outside the frame sequence.

**Required source result** — animation evidence uses actual frame ordinals and does not treat the cover as frame one.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-229 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-230 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-231 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-232 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-233 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-234 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-235 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-236 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 237–244 · Native source

**Source feature** — APNG with source blend over a formerly opaque rectangle.

**Required source result** — cleared pixels exclude old characters while new field remains legible.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-237 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-238 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-239 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-240 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-241 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-242 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-243 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-244 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 245–252 · Native source

**Source feature** — APNG with over blend and partial alpha at a row edge.

**Required source result** — fully visible characters stay joined at the updated boundary.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-245 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-246 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-247 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-248 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-249 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-250 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-251 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-252 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 253–260 · Native source

**Source feature** — APNG frame control using previous disposal between two labelled panels.

**Required source result** — the restored panel value stays with its original region.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-253 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-254 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-255 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-256 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-257 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-258 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-259 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-260 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 261–268 · Native source

**Source feature** — Truecolour image with a tRNS key equal to the page surround.

**Required source result** — text is drawn from visible displayed ink.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-261 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-262 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-263 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-264 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-265 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-266 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-267 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-268 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 269–276 · Native source

**Source feature** — Compressed international text chunk with a different ticket number.

**Required source result** — ignored metadata cannot supply the transcript.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-269 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-270 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-271 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-272 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-273 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-274 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-275 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-276 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 277–284 · Native source

**Source feature** — One-bit PNG with boxed black surround and white foreground text.

**Required source result** — source polarity preserves the exact visible heading.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-277 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-278 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-279 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-280 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-281 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-282 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-283 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-284 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 285–292 · Native source

**Source feature** — RGBA image with complementary alpha mask across two overlapping row IDs.

**Required source result** — only independently rendered character segments support the exact approved ID.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-285 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-286 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-287 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-288 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-289 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-290 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-291 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-292 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 293–300 · Native source

**Source feature** — Odd-width packed grayscale with unfilled low bits.

**Required source result** — last-column anchor and beginning of next row are stable.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-293 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-294 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-295 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-296 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-297 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-298 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-299 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-300 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 301–308 · Native source

**Source feature** — Sparse monochrome shipping label with a dashed separator between fields.

**Required source result** — footer remains a field without creating false table columns.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-301 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-302 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-303 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-304 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-305 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-306 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-307 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-308 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 309–316 · Native source

**Source feature** — Screenshot of dark-mode ticket with a translucent dialog over old status.

**Required source result** — readable foreground status owns its panel.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-309 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-310 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-311 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-312 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-313 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-314 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-315 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-316 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 317–324 · Native source

**Source feature** — Handwritten line on transparent scan over a composite background.

**Required source result** — outcome follows the selected frozen background and visible label.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-317 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-318 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-319 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-320 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-321 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-322 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-323 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-324 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 325–332 · Native source

**Source feature** — Screenshot of two visually adjacent tabs where only active tab has matching body.

**Required source result** — body stays with its own active-pane heading.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-325 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-326 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-327 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-328 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-329 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-330 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-331 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-332 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 333–340 · Native source

**Source feature** — Proof with rotated watermark beside a rectangular shipping code.

**Required source result** — watermark and code stay in their annotated regions.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-333 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-334 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-335 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-336 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-337 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-338 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-339 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-340 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 341–348 · Native source

**Source feature** — Colour-coded ledger with visible red and green flags separated by a long gap.

**Required source result** — typed rows retain flag-to-total ownership.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-341 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-342 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-343 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-344 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-345 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-346 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-347 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-348 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 349–356 · Native source

**Source feature** — Odometer screenshot with digits across a clipped seam.

**Required source result** — exact intact label stays in its original cropped area.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-349 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-350 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-351 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-352 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-353 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-354 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-355 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-356 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 357–364 · Native source

**Source feature** — Bold item label with fine printer aliasing on thin strokes.

**Required source result** — exact typed item stays distinct from one-letter neighbour.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-357 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-358 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-359 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-360 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-361 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-362 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-363 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-364 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 365–372 · Native source

**Source feature** — Raster invoice with dashed row rules and full-width subtotal.

**Required source result** — subtotal stays out of the preceding cell matrix.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-365 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-366 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-367 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-368 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-369 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-370 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-371 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-372 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 373–380 · Native source

**Source feature** — Printed pin index with thin dots directly above characters.

**Required source result** — identifier punctuation survives with attached letters.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-373 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-374 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-375 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-376 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-377 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-378 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-379 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-380 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 381–388 · Native source

**Source feature** — Two side-by-side browser panels reuse the same field name and different values.

**Required source result** — correct per-panel value pair survives.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-381 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-382 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-383 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-384 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-385 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-386 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-387 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-388 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 389–396 · Native source

**Source feature** — Rotated scan of a ruled form where only a narrow strip is text-bearing.

**Required source result** — all labels keep expected row and visibility.

| Case | Probe | Additional check |
| --- | --- | --- |
| PNG-389 | Feature recognition | Isolate the named source feature next to an ordinary sentinel. Check the source assertion and sentinel. A reader that ignores the feature fails. |
| PNG-390 | Adjacent ownership | Put a confusable value at the bordering source owner. Require both labelled owner/value pairs. Exchanging the two values fails. |
| PNG-391 | Repeated units | Put the same anchor in two legitimately separate occurrences within one owner. Assert the exact source-occurrence count and distinct surrounding labels. Collapsing either fails. |
| PNG-392 | One-property control | Build paired specimens differing in one relevant native property. Compare each to its own frozen expectation and assert equality of the unchanged control. Copying either result across the pair fails. |
| PNG-393 | Scope restoration | After the feature-bearing scope closes, place an ordinary unit whose expected interpretation differs. Check the two assigned values and the transition. A carried-over state fails. |
| PNG-394 | Competing representation | Provide a genuine alternative at a lower-priority source location, with different text in the chosen field. Require the prelabelled disposition of both. Selecting the wrong representation fails. |
| PNG-395 | Source-position boundary | Place the verification unit across a meaningful native boundary such as a record, chunk, run, row, page or item boundary. Assert the complete target and next unit. Splitting, clipping or shifting the target fails. |
| PNG-396 | Parent identity | Give separate higher-level owners the same visible local label and distinct child facts. Assert the full supported owner path and both child facts. The same local label under the wrong parent fails. |

## 397–404 · Held-out qualification

Reserve specimens and producer/source families up front. Keep concrete specimen identities and frozen labels in the holdout manifest. Source a replacement from a new family if this specimen informs tuning.

| Case | Intended unseen source | Source fact to freeze | Additional check |
| --- | --- | --- | --- |
| PNG-397 | Independent minimal specimen · scanned label | Grayscale tRNS value affecting one tone only. Expected result — transparent shade and neighbouring grayscale ink remain distinct. | A separately authored source isolates this feature. Require the exact source assertion with no tuning fixture ancestor. |
| PNG-398 | Unseen adjacent owner · shipment label | RGBA with significant bits declared below full sample precision. Expected result — small typeset labels agree with independently decoded pixels. | A separately authored source contains two nearby owners with similar values. Freeze both exact owner/value pairs and require them in original order. |
| PNG-399 | Unseen repeated labels · catalogue scan | Nonlinear gAMA plus cHRM on a low-saturation notice. Expected result — label remains attached to intended tone band. | An independent source naturally repeats the target with different neighbours. Freeze count, separate provenance and the labelled neighbours. |
| PNG-400 | Unseen fallback decision · alternate camera export | APNG with over blend and partial alpha at a row edge. Expected result — fully visible characters stay joined at the updated boundary. | An independent exporter provides a real alternate version of a source field. Freeze the approved selected content and excluded competing content. |
| PNG-401 | Unseen late target · end-of-page inventory scan | Compressed international text chunk with a different ticket number. Expected result — ignored metadata cannot supply the transcript. | An unseen multi-unit source puts the target near a meaningful end boundary. Freeze its ordinal, characters and neighbour so tail loss is detectable. |
| PNG-402 | Unseen recovery · incomplete discount-slip bundle | One-bit PNG with boxed black surround and white foreground text. Expected result — source polarity preserves the exact visible heading. | Use an independent healthy source in a naturally incomplete but small workflow, such as an ordinary unreadable sibling. Freeze healthy content and the exact scope of partial status or rejection. |
| PNG-403 | Unseen representation · independent scanner or encoder export | RGBA image with complementary alpha mask across two overlapping row IDs. Expected result — only independently rendered character segments support the exact approved ID. | Source a materially different native encoding or producer excluded from tuning. Verify the representation independently and freeze the same source-specific assertion. |
| PNG-404 | Unseen composite document · multi-panel report image | Odd-width packed grayscale with unfilled low bits. Expected result — last-column anchor and beginning of next row are stable. Also include this independent condition in the same source family · aPNG with an independent default cover outside the frame sequence. Additional expected result — animation evidence uses actual frame ordinals and does not treat the cover as frame one. | Combine two independently observable native source facts in a separately authored workflow. Freeze their exact owner assignments, order and output status before first conversion. |
