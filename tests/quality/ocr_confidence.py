"""Compare raw English Tesseract scores with exact matches on synthetic labels.

Run python tests/quality/ocr_confidence.py with the OCR dependencies installed.
This is a local diagnostic, not independent qualification. One printed label
is expected per crop. Missing or split readings have no comparable single-word
score. Report those separately and include them in the overall denominator.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, __version__ as pillow_version

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aidocprep.parsers.ocr_language import REVIEW_THRESHOLD, words
from aidocprep.parsers.visual import image_reviews, ocr


LABELS = ("Invoice", "Account", "QUANTITY", "12.00", "(19.95)", "5%", "1,280", "O0I1", "REF-274", "XZ-51")


def samples():
    font = ImageFont.load_default(size=32)
    for label in LABELS:
        clean = Image.new("L", (round(font.getlength(label)) + 32, 64), 255)
        ImageDraw.Draw(clean).text((16, 12), label, font=font, fill=0)
        yield label, clean
        yield label, clean.filter(ImageFilter.GaussianBlur(1.6))
        small = clean.resize((round(clean.width / 3), 21), Image.Resampling.BOX)
        yield label, small.resize(clean.size, Image.Resampling.BILINEAR)


def ratio(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def evaluate(readings):
    """Aggregate measured single words without interpreting scores as probabilities."""
    bins = [{"range": name, "count": 0, "correct": 0, "sum": 0.0}
            for name in (f"[0,{REVIEW_THRESHOLD})", f"[{REVIEW_THRESHOLD},80)", "[80,100]")]
    total = missing = split = correct = flagged = flagged_errors = 0
    for expected, tokens in readings:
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
        if image_reviews(tokens, (), ()):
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


if __name__ == "__main__":
    executable = shutil.which("tesseract")
    if not executable:
        sys.exit("Install Tesseract with English data on PATH to run the diagnostic.")
    report = evaluate((label, list(words(image, ocr, 7))) for label, image in samples())
    report.update(
        dataset="synthetic English single labels, clean, blurred and downsampled",
        tesseract=subprocess.check_output([executable, "--version"], text=True).splitlines()[0],
        pillow=pillow_version,
    )
    print(json.dumps(report, indent=2, allow_nan=False))
