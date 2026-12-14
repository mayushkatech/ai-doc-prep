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


def measure():
    labels = json.loads(score.MANIFEST.read_bytes())
    extraction = {name: score.evaluate(name, labels[name]) for name in DOCUMENTS}
    results = {name: retrieval.benchmark(tokenizer=name)["strategies"] for name in TOKENIZERS}
    ocr = json.loads(subprocess.check_output([sys.executable, "-I", HERE / "ocr_confidence.py", "--stress"]))
    csv = large.large_csv()
    performance = {}
    for rows, data in ((10_000, csv[:100_000]), (100_001, csv)):
        result = large.benchmark("data.csv", data, {"candidate": (large.ROOT, True)}, runs=3)
        performance[str(rows)] = result["candidate"]["medians"]
    return {"extraction": extraction, "retrieval": results, "ocr": ocr, "csv": performance}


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
    for group in ("identifiers", "ordinary_words"):
        comparison = ocr["stress"][group]
        old = comparison["threshold_only"]["single_word_review"]
        new = comparison["with_recheck"]["single_word_review"]
        if comparison["with_recheck"]["labels"] != 105:
            yield f"Incomplete OCR stress group {group}"
        if new["flagged"] - new["flagged_errors"] > old["flagged"] - old["flagged_errors"]:
            yield f"Extra false alarms in {group}"
        if group == "identifiers" and old["unflagged_errors"] and new["unflagged_errors"] >= old["unflagged_errors"]:
            yield "Identifier review no longer catches additional mistakes"
    small, large_run = (report["csv"][key] for key in ("10000", "100001"))
    if large_run["peak_bytes"] - small["peak_bytes"] > 12 * MIB:
        yield "CSV peak memory grew by over 12 MiB"
    if large_run["complete_ms"] > 8000:
        yield "CSV median completion time exceeded eight seconds"


def main():
    report = measure()
    failures = list(regressions(report))
    print(json.dumps({**report, "regressions": failures}, indent=2, allow_nan=False))
    for message in failures:
        print(message, file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
