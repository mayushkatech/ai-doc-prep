"""Generated field checks and full-page timing. Run from a checkout with the OCR dependencies."""
import io
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from aidocprep import OCRField, create_converter
from aidocprep.parsers.ocr_language import identifier_conflicts, words
from aidocprep.parsers.visual import image_reviews, ocr

SAMPLES = {
    "AA99": "OO74 IL32 IO71 QL10 OA87 BI70 FI49 DP18 XY91 OT08 GH97 OP42 NZ16 AX23 LR02 QR60",
    "9999": "1874 0198 8151 1191 8200 1011 9082 4802 2061 8308 7602 8077 9671 7419 6886 3980",
}
REFERENCES = "OO21 O100 1O1O I0I0 IO10 IOO1 A00B 0011 110 0101 ABIO 2023".split()


def samples():
    fonts = {"default": ImageFont.load_default(size=32)}
    if "WINDIR" in os.environ:
        for name in ("arial", "consola"):
            path = Path(os.environ["WINDIR"]) / "Fonts" / (name + ".ttf")
            if path.is_file():
                fonts[name] = ImageFont.truetype(str(path), 32)
    for mask, labels in SAMPLES.items():
        for name, font in fonts.items():
            for value in labels.split():
                image = Image.new("L", (round(font.getlength(value)) + 32, 64), 255)
                ImageDraw.Draw(image).text((16, 12), value, font=font, fill=0)
                yield mask, name, value, image
                yield mask, name, value, image.filter(ImageFilter.GaussianBlur(1.6))


def measure(sample):
    mask, font, expected, image = sample
    tokens = list(words(image, ocr, 7))
    readings = [t[0] for t in tokens]
    conflicts = identifier_conflicts(image, ocr, tokens)
    flagged = bool(image_reviews(tokens, conflicts, ()))
    invalid = OCRField(pattern=mask).issue(" ".join(readings)) is not None
    error = readings != [expected]
    return mask, font, Counter(total=1, exact=int(not error), missing=int(not readings),
                               split=int(len(tokens) > 1), errors=int(error),
                               baseline_missed=int(error and not flagged),
                               missed=int(error and not (flagged or invalid)),
                               false_alarms=int(not error and (flagged or invalid)))


def page_checks():
    # Place the same ambiguous reference before and after the ordinary crop budget.
    rule = OCRField(label="Reference code", allowed_values=frozenset(REFERENCES))
    converter = create_converter(ocr_fields=[rule], preview=False)
    checks = {}
    for order, labels in (("forward", REFERENCES), ("reverse", REFERENCES[::-1])):
        page = Image.new("RGB", (630, 810), "white")
        draw = ImageDraw.Draw(page)
        for n, label in enumerate(labels):
            draw.text((42, 30+n*60), "Reference code " + label, font=ImageFont.load_default(size=32), fill="black")
        png, pdf = io.BytesIO(), io.BytesIO()
        page.save(png, "PNG")
        canvas = Canvas(pdf, pagesize=(315, 405))
        canvas.drawImage(ImageReader(page), 0, 0, width=315, height=405)
        canvas.showPage()
        canvas.save()
        for ext, data in (("png", png), ("pdf", pdf)):
            start = perf_counter()
            doc = converter.convert("codes." + ext, data.getvalue())
            elapsed = perf_counter() - start
            tags = [mark for el in doc["elements"] for mark in el.get("ocr_review", ())]
            observed = [v for el in doc["elements"] for v in rule.values(el["text"])]
            unresolved = Counter(v for v in observed if rule.issue(v))
            marked = Counter(m["text"] for m in tags if m.get("field_issue"))
            checks[order + "_" + ext] = {
                "seconds": round(elapsed, 3), "status": doc["status"], "observed": len(observed),
                "exact": sum(a == b for a, b in zip(labels, observed)),
                "unflagged_invalid": sum((unresolved - marked).values()),
                "unflagged_substitution": "0021" in observed and "0021" not in marked,
            }
    return checks


def benchmark():
    results = {}
    with ThreadPoolExecutor(max_workers=4) as workers:
        for mask, font, counts in workers.map(measure, samples()):
            results.setdefault(mask, {}).setdefault(font, Counter()).update(counts)
    return {"fields": results, "pages": page_checks()}


def regressions(report):
    for mask in SAMPLES:
        fonts = report["fields"][mask]
        if "default" not in fonts or any(c["total"] != 32 or c["missing"] or c["split"] or
                                        c["errors"] != 32 - c["exact"] for c in fonts.values()):
            yield f"{mask} field coverage changed"
        combined = Counter()
        for counts in fonts.values():
            combined.update(counts)
        # Count misses instead of requiring a fixed number of OCR mistakes.
        max_errors, max_misses, max_false = (37, 1, 4) if mask == "AA99" else (1, 0, 0)
        if (combined["errors"] > max_errors or combined["missed"] > max_misses
                or combined["false_alarms"] > max_false):
            yield f"{mask} field accuracy or review coverage fell"
    for name in ("forward_png", "reverse_png", "forward_pdf", "reverse_pdf"):
        page = report["pages"][name]
        if (page["status"] != "complete" or page["observed"] != len(REFERENCES)
                or page["unflagged_invalid"] or page["unflagged_substitution"]):
            yield f"{name} failed full-page reference review"


if __name__ == "__main__":
    report = benchmark()
    report["regressions"] = list(regressions(report))
    print(json.dumps(report, indent=2))
    sys.exit(bool(report["regressions"]))
