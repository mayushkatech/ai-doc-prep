"""Fixed generated recognition cases. Optional --wheel verifies the packaged reader."""
import argparse
import io
import json
import math
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", type=Path)
    args = parser.parse_args()
    sys.path[:0] = [str(args.wheel.resolve() if args.wheel else Path(__file__).resolve().parents[2]),
                    str(Path(__file__).resolve().parents[1])]

import aidocprep
from aidocprep.parsers.field_recognition import suggest
from quality import field_review
from quality.large import peak_bytes

FRESH = {
    "AA99": "OX11 OO40 OI09 BI08 LO01 TO81 QO17 SI70 IA85 IL74 OG60 AF47 PM55 TZ18 CL00 OP81 KE57 UG33 XX33 AB14 BX67 TI25 NN90 DG19".split(),
    "9999": "1030 7118 0990 1918 3056 0112 8010 6408 2100 5771 8220 9060 0019 8021 7426 6011 5181 1700 9818 6111 4713 8337 1193 0014".split(),
}
CHALLENGE = "LL11 II19 OQ07 DI90 OL10 IS56 IL50 LI11 OU91 QB48 BO90 GO06 ZS25 RJ74 WX13 ON98".split()
FONTS = ("segoeui", "times", "calibri", "cour")
EXTRA = ("georgia", "verdana", "tahoma", "arialn")


def font_path(name):
    return Path(os.environ.get("WINDIR", "/nonexistent")) / "Fonts" / (name + ".ttf")


def crops():
    for mask, _, label, image in field_review.samples():
        yield "original_" + mask, mask, label, image
    for name in FONTS:
        if not font_path(name).is_file():
            continue
        font = ImageFont.truetype(str(font_path(name)), 29)
        for mask, labels in FRESH.items():
            for label in labels:
                image = Image.new("L", (round(font.getlength(label))+30, 58), 255)
                ImageDraw.Draw(image).text((15, 10), label, font=font, fill=0)
                yield "additional_" + mask, mask, label, image
                yield "additional_" + mask, mask, label, image.resize((image.width//2, 29), Image.Resampling.BOX)
    for name in EXTRA:
        if not font_path(name).is_file():
            continue
        for px in (14, 26):
            font = ImageFont.truetype(str(font_path(name)), px)
            for label in CHALLENGE:
                image = Image.new("L", (round(font.getlength(label))+22, px+18), 255)
                ImageDraw.Draw(image).text((11, 6), label, font=font, fill=0)
                yield "lookalikes", "AA99", label, image


def measure(sample):
    group, mask, label, image = sample
    field = aidocprep.OCRField(pattern=mask, suggest=True)
    words = field_review.words(image, field_review.ocr, 7)
    mark = {"text": " ".join(w[0] for w in words)}
    if issue := field.issue(mark["text"]):
        mark["field_issue"] = issue
        suggest(field, mark, image)
    return group, score(label, mark)


def score(label, mark):
    raw = mark["text"]
    selected = mark.get("suggestion", raw)
    status = mark.get("suggestion_status")
    return Counter(total=1, raw=int(raw == label), proposed=int(selected == label),
                   damaged=int(raw == label and selected != label),
                   incorrect_suggestions=int(selected != label and "suggestion" in mark),
                   valid_looking_errors=int(raw != label and not mark.get("field_issue")),
                   invalid=int(bool(mark.get("field_issue"))), suggested=int("suggestion" in mark),
                   abstained=int(status == "no_agreement"),
                   skipped=int(status in ("limit", "no_crop", "unavailable", "custom_provider")))


def images(font, labels):
    image = Image.new("RGB", (640, 800), "white")
    draw = ImageDraw.Draw(image)
    for row, label in enumerate(labels):
        draw.text((38, 30+60*row), "Reference code " + label, font=font, fill="black")
    png, pdf = io.BytesIO(), io.BytesIO()
    image.save(png, "PNG")
    canvas = Canvas(pdf, pagesize=(320, 400), invariant=True)
    canvas.drawImage(ImageReader(image), 0, 0, width=320, height=400)
    canvas.showPage()
    canvas.save()
    yield "png", png.getvalue()
    yield "pdf", pdf.getvalue()


def pages(report):
    field = aidocprep.OCRField(label="Reference code", pattern="AA99", min_occurrences=12, suggest=True)
    converter = aidocprep.create_converter(ocr_fields=[field], preview=False)
    present = [name for name in FONTS if font_path(name).is_file()]
    timings = []
    for name in present or ["default"]:
        font = (ImageFont.truetype(str(font_path(name)), 32) if present else ImageFont.load_default(size=32))
        for start in (0, 12):
            labels = FRESH["AA99"][start:start+12]
            for ext, data in images(font, labels):
                started = perf_counter()
                doc = converter.convert("references." + ext, data)
                elapsed = perf_counter() - started
                timings.append(elapsed)
                checks = [c for el in doc["elements"] for c in el.get("ocr_field_checks", ())]
                check, = checks
                counts = report["pages"].setdefault(ext, Counter())
                counts.update(initial=check["initial"], located=check["located"], missing=check["missing"],
                              retries=int(check["layout"] == "alternate"))
                if check["located"] != 12 or doc["status"] != "complete" or len(check["readings"]) != 12:
                    report["regressions"].append(f"Unaligned fields on {name} {ext} {start}")
                    continue
                for label, mark in zip(labels, check["readings"], strict=True):
                    counts.update(score(label, mark))
                    if mark.get("suggestion", mark["text"]) != label:
                        report["misses"].append([name, ext, label, mark["text"], mark.get("suggestion")])
    report["page_seconds"] = dict(first=round(timings[0], 3), median=round(median(timings), 3),
                                  p95=round(sorted(timings)[math.ceil(.95*len(timings))-1], 3),
                                  pages_per_second=round(len(timings)/sum(timings), 3))


def benchmark():
    report = dict(crops={}, pages={}, regressions=[], misses=[],
                  missing_fonts=[name for name in (*FONTS, *EXTRA, "arial", "consola") if not font_path(name).is_file()])
    # Start the full path before loading either recognition model for the isolated crops.
    pages(report)
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=4) as workers:
        for group, counts in workers.map(measure, crops()):
            report["crops"].setdefault(group, Counter()).update(counts)
    report["crop_seconds"] = round(perf_counter()-start, 3)
    report["peak_process_bytes"] = peak_bytes()
    minimum = {"original_AA99": (96, 95), "original_9999": (96, 96), "additional_AA99": (192, 190),
               "additional_9999": (192, 192), "lookalikes": (128, 120), "png": (96, 92), "pdf": (96, 92)}
    for key, counts in (report["pages"] | report["crops"]).items():
        full, exact = minimum[key]
        if counts["damaged"] or counts["skipped"] or counts["proposed"] < counts["raw"]:
            report["regressions"].append(f"Unsafe, skipped or regressed recognition on {key}")
        if counts["total"] == full and counts["proposed"] < exact:
            report["regressions"].append(f"Below {exact}/{full} on {key}")
    return report


if __name__ == "__main__":
    if args.wheel and not Path(aidocprep.__file__).is_relative_to(args.wheel.resolve()):
        sys.exit("The specified candidate wheel was not loaded")
    result = benchmark()
    print(json.dumps(result, indent=2))
    sys.exit(bool(result["regressions"]))
