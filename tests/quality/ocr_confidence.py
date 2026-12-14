"""Compare raw English Tesseract scores with exact matches on synthetic labels.

Run python tests/quality/ocr_confidence.py with the OCR dependencies installed.
This is a local diagnostic, not independent qualification. One printed label
is expected per crop. Missing or split readings have no comparable single-word
score. Report those separately and include them in the overall denominator.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, __version__ as pillow_version

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aidocprep.parsers.ocr_language import REVIEW_THRESHOLD, identifier_conflicts, words
from aidocprep.parsers.visual import image_reviews, ocr


LABELS = ("Invoice", "Account", "QUANTITY", "12.00", "(19.95)", "5%", "1,280", "O0I1", "REF-274", "XZ-51")

IDENTIFIERS = (
    "A00B", "ABIO", "L0I1", "I0I0", "O0O0", "0101", "11AB", "IO10", "10IQ",
    "OO21", "IO01", "O01O", "R100", "O100", "LOLL", "0000", "ABC123", "O11",
    "B010", "IOO1", "1O1O", "L100", "l00I", "011I", "2021", "2022", "2023",
    "A002", "100", "110", "1000", "0011", "8888", "00", "11",
)
WORDS = (
    "book", "books", "Lily", "Oil", "Ohio", "noon", "loo", "look", "cook",
    "tool", "cool", "room", "door", "Bill", "roof", "ill", "hello", "local",
    "foil", "pool", "wood", "food", "lion", "moon", "will", "wool", "school",
    "roll", "solid", "soil", "Zoom", "shop", "toll", "floor", "zoo",
)


def samples(labels=None):
    font = ImageFont.load_default(size=32)
    for label in LABELS if labels is None else labels:
        clean = Image.new("L", (round(font.getlength(label)) + 32, 64), 255)
        ImageDraw.Draw(clean).text((16, 12), label, font=font, fill=0)
        yield label, clean
        yield label, clean.filter(ImageFilter.GaussianBlur(1.6))
        small = clean.resize((round(clean.width / 3), 21), Image.Resampling.BOX)
        yield label, small.resize(clean.size, Image.Resampling.BILINEAR)


def ratio(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def measured_readings(labels=None):
    for label, image in samples(labels):
        tokens = list(words(image, ocr, 7))
        yield label, tokens, identifier_conflicts(image, ocr, tokens)


def evaluate(readings):
    """Compare labels with raw tokens and optional conflict boxes from the reader."""
    bins = [{"range": name, "count": 0, "correct": 0, "sum": 0.0}
            for name in (f"[0,{REVIEW_THRESHOLD})", f"[{REVIEW_THRESHOLD},80)", "[80,100]")]
    total = missing = split = correct = flagged = flagged_errors = 0
    for example in readings:
        if len(example) == 2:
            expected, tokens = example
            conflicts = ()
        else:
            expected, tokens, conflicts = example
        total += 1
        if not tokens:
            missing += 1
            continue
        if len(tokens) != 1:
            split += 1
            continue
        text, _, score, _ = tokens[0]
        if not 0 <= score <= 100:
            raise ValueError("Invalid OCR score in synthetic diagnostic")
        group = bins[0 if score < REVIEW_THRESHOLD else 1 if score < 80 else 2]
        match = text == expected
        group["count"] += 1
        group["correct"] += match
        group["sum"] += score
        correct += match
        if image_reviews(tokens, conflicts, ()):
            flagged += 1
            flagged_errors += not match
    measured = total - missing - split
    errors = measured - correct
    for group in bins:
        group["mean_score"] = ratio(group.pop("sum"), group["count"])
        group["exact_rate"] = ratio(group["correct"], group["count"])
    return {
        "labels": total, "exact": correct, "exact_rate": ratio(correct, total),
        "missing": missing, "split": split, "single_words": measured, "score_bins": bins,
        "single_word_review": {
            "threshold": REVIEW_THRESHOLD, "flagged": flagged, "errors": errors,
            "flagged_errors": flagged_errors, "unflagged_errors": errors - flagged_errors,
            "precision": ratio(flagged_errors, flagged), "recall": ratio(flagged_errors, errors),
        },
    }


def stress_report(labels):
    """Compare both review policies on exactly the same token readings."""
    records = list(measured_readings(labels))
    return {
        "threshold_only": evaluate(record[:2] for record in records),
        "with_recheck": evaluate(records),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stress", action="store_true", help="include ambiguous IDs and ordinary words")
    args = parser.parse_args()
    executable = shutil.which("tesseract")
    if not executable:
        sys.exit("Install Tesseract with English data on PATH to run the diagnostic.")
    report = evaluate(measured_readings())
    report.update(
        dataset="synthetic English single labels, clean, blurred and downsampled",
        tesseract=subprocess.check_output([executable, "--version"], text=True).splitlines()[0],
        pillow=pillow_version,
    )
    if args.stress:
        report["stress"] = {"identifiers": stress_report(IDENTIFIERS), "ordinary_words": stress_report(WORDS)}
    print(json.dumps(report, indent=2, allow_nan=False))
