"""Correct labels for frozen PDFs where rendering mode 3 persisted after an OCR overlay."""

from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from fixtures import PairedCase


# Independent PDFium renders at 144 dpi have no ink in the omitted bounds.
# The same source commands paint the preceding line in mode 0 and put the
# raster-backed OCR text and the trailing unpainted line in mode 3.
REVIEWS = json.loads(Path(__file__).with_suffix(".json").read_bytes())
REVIEWED_CASES = {case for review in REVIEWS.values() for case in review["cases"]}


def revise_expected(case_id, input_digest, kind, expected):
    review = REVIEWS.get(input_digest)
    if not review or case_id not in review["cases"]:
        return expected
    wrapped = kind == "wrapped"
    if (expected["kind"] if wrapped else kind) != "vision-lines":
        raise ValueError(f"Unexpected label shape for reviewed fixture {case_id}")
    vision = expected["expected"] if wrapped else expected
    omitted = review["omit"]
    if vision.get("unpainted_omissions") == omitted and not any(line in vision["lines"] for line in omitted):
        return expected
    if not all(line in vision["lines"] for line in omitted):
        raise ValueError(f"Frozen labels have changed for reviewed fixture {case_id}")
    revised = {**vision, "unpainted_omissions": omitted,
               "lines": [line for line in vision["lines"] if line not in omitted]}
    return {**expected, "expected": revised} if wrapped else revised


def apply(case):
    if case.id not in REVIEWED_CASES:
        return case
    if isinstance(case, PairedCase):
        return replace(case, specimens={key: apply(part) for key, part in case.specimens.items()})
    gold = revise_expected(case.id, sha256(case.data).hexdigest(), case.kind, case.gold)
    return replace(case, gold=gold)
