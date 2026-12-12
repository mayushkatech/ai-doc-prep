"""Document-scoped OCR policy, shared with attachments and embedded images."""
from math import isfinite
from numbers import Real

from .common import ParseError


class Recognition:
    def __init__(self, mode):
        if mode not in ("auto", "off") and not callable(mode):
            raise ValueError("ocr must be 'auto', 'off', or a provider factory.")
        self.mode = mode
        self._provider = None

    @property
    def custom(self):
        return callable(self.mode)

    def blocks(self, image):
        if self._provider is None:
            self._provider = self.mode()
            if not callable(self._provider):
                raise ParseError("provider", "The OCR factory must return a callable provider.")
        width, height = image.size
        for block in self._provider(image):
            if not isinstance(block, dict) or not isinstance(block.get("text"), str):
                raise ParseError("provider", "An OCR block needs text and a pixel bounding box.")
            box = block.get("bbox")
            if (not isinstance(box, (list, tuple)) or len(box) != 4
                    or not all(isinstance(v, Real) and isfinite(v) for v in box)
                    or not (0 <= box[0] <= box[2] <= width and 0 <= box[1] <= box[3] <= height)):
                raise ParseError("provider", "An OCR block has an invalid pixel bounding box.")
            item = {"type": "paragraph", "text": block["text"], "bbox": tuple(map(float, box)), "method": "ocr"}
            if "confidence" in block:
                score = block["confidence"]
                if not isinstance(score, Real) or not 0 <= score <= 100:
                    raise ParseError("provider", "OCR confidence must be between 0 and 100.")
                item["ocr_confidence"] = float(score)
            yield item
