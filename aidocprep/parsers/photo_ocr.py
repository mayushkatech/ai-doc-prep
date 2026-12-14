"""Local detection and recognition of text on photographed documents."""
from functools import lru_cache
from pathlib import Path
from statistics import median
from threading import Lock

from PIL import ImageFilter

from .runtime import PHOTO_KEYS, PHOTO_KEYS_SHA, PHOTO_MODEL, PHOTO_SHA, verified

from .confirm_ink import confirm_faint_letters
from .pdf_ocr import line_groups
from .photo_detail import refine_photo
from .receipt_ocr import refine_receipt
from .recognition import REVIEW_THRESHOLD

_lock = Lock()


@lru_cache(maxsize=2)
def _engine(english=False):
    from rapidocr import RapidOCR
    from rapidocr import __file__ as package_file

    models = Path(package_file).parent / "models"
    files = {"Det": "PP-OCRv6_det_small.onnx", "Cls": "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
             "Rec": "PP-OCRv6_rec_small.onnx"}
    if not all((models / name).is_file() for name in files.values()):
        return None
    params = {stage+".model_path": str(models / name) for stage,name in files.items()}
    if english:
        # RapidOCR otherwise attempts a network fallback for missing labels.
        if not verified(PHOTO_KEYS, PHOTO_KEYS_SHA) or not verified(PHOTO_MODEL, PHOTO_SHA):
            return None
        params["Rec.model_path"] = str(PHOTO_MODEL)
        params["Rec.rec_keys_path"] = str(PHOTO_KEYS)
    params.update({"Global.log_level": "error", "EngineConfig.onnxruntime.intra_op_num_threads": 2,
                   "EngineConfig.onnxruntime.inter_op_num_threads": 1})
    return RapidOCR(params=params)


def photographed(image):
    sample = image.convert("L")
    sample.thumbnail((320,320))
    histogram = sample.histogram()
    return sum(histogram[40:225]) > .35 * sample.width * sample.height


def graphic_regions(image):
    """Keep full-size graphical detections separate from unresolved lines of print."""
    try:
        with _lock:
            engine = _engine()
            if engine is None:
                return None
            detected = engine(image.convert("RGB"), use_det=True, use_cls=False, use_rec=False)
            if detected.boxes is None:
                return []
            regions = []
            for quad in detected.boxes:
                xs,ys = zip(*quad)
                box = [float(min(xs)),float(min(ys)),float(max(xs)),float(max(ys))]
                width,height = box[2]-box[0],box[3]-box[1]
                if height < .30*image.height or width > 3*height:
                    # A feature in a photograph can trigger one weak, compact
                    # detection. Keep its coordinates when a second orientation
                    # finds no print and both text readers found no transcription.
                    if not (len(detected.boxes) == 1 and detected.scores[0] < .8 and
                            width < 2.5*height and width*height < .04*image.width*image.height and
                            photographed(image)):
                        return None
                    reverse = engine(image.rotate(180).convert("RGB"), use_det=True, use_cls=False, use_rec=False)
                    if reverse.boxes is not None and len(reverse.boxes):
                        return None
                regions.append(box)
            return regions
    except (ImportError, OSError, RuntimeError, ValueError):
        return None


def photo_elements(image, *, enhance=False, line_reader=None):
    revisions = {}
    receipt_lines = None
    receipt_revisions = set()
    # The engine mutates inference options between calls. Serialize access by callers.
    try:
        with _lock:
            engine = _engine()
            if engine is None:
                return []
            output = engine(image.convert("RGB"), use_det=True, use_cls=True, use_rec=True)
            if enhance and output.txts:
                import cv2

                output = refine_photo(image, output, engine)
                revisions = confirm_faint_letters(image, output, engine)
                try:
                    receipt_lines, receipt_revisions = refine_receipt(image, output, engine, lambda: _engine(True), line_reader)
                except (OSError, RuntimeError, ValueError, cv2.error):
                    # An optional re-read can fail without discarding the primary reading.
                    pass
            if not output.txts and photographed(image):
                import cv2
                import numpy as np
                from PIL import Image
                gray = image.convert("L")
                if sum(bool(n) for n in gray.histogram()) <= 4:
                    # Low-pass filtering turns a bilevel halftone back into local intensities.
                    gray = gray.filter(ImageFilter.GaussianBlur(1.5))
                contrast = cv2.createCLAHE(clipLimit=2,tileGridSize=(8,8)).apply(np.asarray(gray))
                enhanced = Image.fromarray(contrast).convert("RGB")
                output = engine(enhanced, use_det=True, use_cls=True, use_rec=True)
                latin = sum(ch.isascii() and ch.isalpha() for s in output.txts or () for ch in s)
                letters = sum(ch.isalpha() for s in output.txts or () for ch in s)
                if letters and latin >= .9 * letters and (secondary := _engine(english=True)) is not None:
                    candidate = secondary(enhanced, use_det=True, use_cls=True, use_rec=True)
                    if candidate.txts and len(candidate.txts) >= .8*len(output.txts):
                        output = candidate
    except (ImportError, OSError, RuntimeError, ValueError):
        return []
    if not output.txts:
        return []
    elements = []
    lines = receipt_lines if receipt_lines is not None else list(zip(output.txts, output.boxes, output.scores))
    for line_index, (text, quad, confidence) in enumerate(lines):
        xs, ys = zip(*quad)
        bbox = (max(0,float(min(xs))), max(0,float(min(ys))),
                min(image.width,float(max(xs))), min(image.height,float(max(ys))))
        score = 100 * float(confidence)
        item = {"type":"paragraph", "text":text, "bbox":bbox, "ocr_confidence":score}
        if line_index in revisions:
            item.pop("ocr_confidence")
            item["ocr_review"] = [revisions[line_index]]
        if line_index in receipt_revisions:
            item.pop("ocr_confidence", None)
            item.setdefault("ocr_review", []).append({"text":text, "bbox":bbox, "reason":"revised_reading"})
        elif score < REVIEW_THRESHOLD and line_index not in revisions:
            item.setdefault("ocr_review", []).append({"text":text, "bbox":bbox, "confidence":score})
        elements.append(item)
    slopes = [(q[1][1]-q[0][1])/(q[1][0]-q[0][0]) for _,q,_ in lines
              if q[1][0]-q[0][0] > max(1,2*(q[3][1]-q[0][1]))]
    slope = median(slopes) if len(slopes)>=3 else 0
    if abs(slope)>.3:
        slope=0
    ordered = []
    for item,(_,quad,_) in zip(elements,lines):
        xs,ys = zip(*quad)
        heights = [float(y-slope*x) for x,y in quad]
        ordered.append({"bbox":(min(xs),min(heights),max(xs),max(heights)),"item":item})
    return [entry["item"] for row in line_groups(ordered) for entry in row]
