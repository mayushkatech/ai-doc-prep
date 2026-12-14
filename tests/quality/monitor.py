"""Offline synthetic checks on the full Windows CI runner. No holdout inputs."""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent)]

from quality import large, retrieval, score

DOCUMENTS = ("offer.html", "orders.csv", "dispatch.docx", "sales.xlsx", "native.pdf")
TOKENIZERS = ("o200k_base", "cl100k_base")
STRATEGIES = ("balanced", "paragraph", "sentence")
MIB = 1024 ** 2
# Measured on the pinned Windows OCR stack. Ground truth and the source
# readings must be identical for the two policies in each group.
STRESS_LIMITS = {
    "identifiers": dict(exact=58, missing=0, missed_errors=32, false_alarms=2),
    "ordinary_words": dict(exact=99, missing=2, missed_errors=4, false_alarms=0),
}


def measure():
    labels = json.loads(score.MANIFEST.read_bytes())
    extraction = {name: score.evaluate(name, labels[name]) for name in DOCUMENTS}
    results = {name: retrieval.benchmark(tokenizer=name)["strategies"] for name in TOKENIZERS}
    ocr = json.loads(subprocess.check_output([sys.executable, "-I", HERE / "ocr_confidence.py", "--stress"]))
    csv = large.large_csv()
    performance = {}
    for rows, data in (("10000", csv[:100_000]), ("100001", csv), ("ragged", large.ragged_csv())):
        result = large.benchmark("data.csv", data, {"candidate": (large.ROOT, True)}, runs=3)
        performance[rows] = result["candidate"]["medians"]
    return {"extraction": extraction, "retrieval": results, "ocr": ocr, "csv": performance}


def _valid_readings(result, limits):
    review = result["single_word_review"]
    return (result["labels"] == 105 and 0 <= result["missing"] <= limits["missing"]
            and result["split"] == 0 and result["single_words"] == 105 - result["missing"]
            and limits["exact"] <= result["exact"] <= result["single_words"]
            and review["errors"] == result["single_words"] - result["exact"]
            and 0 <= review["flagged_errors"] <= review["errors"]
            and review["unflagged_errors"] == review["errors"] - review["flagged_errors"]
            and 0 <= review["flagged"] - review["flagged_errors"] <= result["exact"])


def regressions(report):
    for name in DOCUMENTS:
        result = report["extraction"][name]
        if result["outcome"] != "pass":
            yield f"{name} extraction {result['outcome']}"
    for tokenizer in TOKENIZERS:
        for strategy in STRATEGIES:
            result = report["retrieval"][tokenizer][strategy]
            if result["hits"] != result["queries"] or result["queries"] < 11:
                yield f"{tokenizer} {strategy} missed retrieval evidence"
    ocr = report["ocr"]
    review = ocr["single_word_review"]
    if ocr["labels"] != 30 or ocr["exact"] < 27 or ocr["missing"] or ocr["split"]:
        yield "OCR label coverage or accuracy fell"
    if review["unflagged_errors"] or review["flagged"] > review["flagged_errors"]:
        yield "OCR review missed an error or flagged a correct label"
    for group, limits in STRESS_LIMITS.items():
        comparison = ocr["stress"][group]
        baseline, current = comparison["threshold_only"], comparison["with_recheck"]
        if (not all(_valid_readings(result, limits) for result in (baseline, current))
                or baseline["exact"] != current["exact"] or baseline["missing"] != current["missing"]):
            yield f"OCR stress coverage, accuracy or counts failed for {group}"
            continue
        old, new = baseline["single_word_review"], current["single_word_review"]
        previous_false_alarms = old["flagged"] - old["flagged_errors"]
        if new["flagged"] - new["flagged_errors"] > min(limits["false_alarms"], previous_false_alarms):
            yield f"Extra false alarms in {group}"
        # The pinned identifier baseline flags 15 of 47 errors. Require
        # both that recall and an improvement over threshold-only review.
        lost_recall = group == "identifiers" and (
            new["flagged_errors"] * 47 < new["errors"] * 15
            or (old["unflagged_errors"] and new["unflagged_errors"] == old["unflagged_errors"])
        )
        if (new["unflagged_errors"] > limits["missed_errors"]
                or new["unflagged_errors"] > old["unflagged_errors"] or lost_recall):
            yield f"OCR review coverage fell for {group}"
    small = report["csv"]["10000"]
    for case in ("100001", "ragged"):
        large_run = report["csv"][case]
        if large_run["peak_bytes"] - small["peak_bytes"] > 12 * MIB:
            yield f"{case} CSV peak memory grew by over 12 MiB"
        if large_run["complete_ms"] > 8000:
            yield f"{case} CSV median completion time exceeded eight seconds"


def main():
    report = measure()
    failures = list(regressions(report))
    print(json.dumps({**report, "regressions": failures}, indent=2, allow_nan=False))
    for message in failures:
        print(message, file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
