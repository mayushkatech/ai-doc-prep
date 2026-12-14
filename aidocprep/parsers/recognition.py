"""Document-scoped OCR policy, shared with attachments and embedded images."""

from collections.abc import Callable, Iterable, Iterator
from math import isfinite
from numbers import Real
from typing import TYPE_CHECKING, Literal

from .common import ParseError
from .ocr_fields import OCRField

if TYPE_CHECKING:
    from PIL.Image import Image

OCRProvider = Callable[["Image"], Iterable[dict]]
OCRMode = Literal["auto", "off"] | Callable[[], OCRProvider]
REVIEW_THRESHOLD = 60


class Recognition:
    def __init__(self, mode: OCRMode, fields: tuple[OCRField, ...] = ()) -> None:
        if mode not in ("auto", "off") and not callable(mode):
            raise ValueError("ocr must be 'auto', 'off', or a provider factory.")
        self.mode = mode
        self.fields = fields
        self._provider: OCRProvider | None = None

    @property
    def custom(self) -> bool:
        return callable(self.mode)

    def blocks(self, image: "Image") -> Iterator[dict]:
        if self._provider is None:
            if not callable(self.mode):
                raise ParseError("provider", "Custom OCR requires a provider factory.")
            provider = self.mode()
            if not callable(provider):
                raise ParseError(
                    "provider", "The OCR factory must return a callable provider."
                )
            self._provider = provider
        width, height = image.size
        for block in self._provider(image):
            if not isinstance(block, dict) or not isinstance(block.get("text"), str):
                raise ParseError(
                    "provider", "An OCR block needs text and a pixel bounding box."
                )
            box = block.get("bbox")
            if (
                not isinstance(box, (list, tuple))
                or len(box) != 4
                or not all(isinstance(v, Real) and isfinite(v) for v in box)
                or not (
                    0 <= box[0] <= box[2] <= width and 0 <= box[1] <= box[3] <= height
                )
            ):
                raise ParseError(
                    "provider", "An OCR block has an invalid pixel bounding box."
                )
            item = {
                "type": "paragraph",
                "text": block["text"],
                "bbox": tuple(map(float, box)),
                "method": "ocr",
            }
            if "confidence" in block:
                score = block["confidence"]
                if isinstance(score, bool) or not isinstance(score, Real) or not 0 <= score <= 100:
                    raise ParseError(
                        "provider", "OCR confidence must be between 0 and 100."
                    )
                item["ocr_confidence"] = float(score)
                if score < REVIEW_THRESHOLD:
                    # A provider supplies one measured block. Keep its original
                    # extent without inventing boxes or scores for each word.
                    item["ocr_review"] = [
                        {"text": item["text"], "bbox": item["bbox"], "confidence": float(score)}
                    ]
            yield item
