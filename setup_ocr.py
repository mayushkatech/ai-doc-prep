"""Install AIDocPrep's pinned Tesseract language models in its local runtime."""
import hashlib
import tempfile
from pathlib import Path
from urllib.request import urlopen

from parsers.runtime import runtime_directory

DIRECTORY = runtime_directory() / "tessdata"
PHOTO_MODEL = DIRECTORY.parent / "photo-ocr" / "en_PP-OCRv5_rec_mobile.onnx"
PHOTO_SHA = "c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8"
MODELS = {
    "eng": ("fast", "87416418657359cb625c412a48b6e1d6d41c29bd", "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
    "tam": ("best", "e12c65a915945e4c28e237a9b52bc4a8f39a0cec", "4b9ce85987f629dd31eaf87443a1646452a43cdf91fcf05e017382ad595dcb9e"),
    "hin": ("best", "e12c65a915945e4c28e237a9b52bc4a8f39a0cec", "bd2e65a2184af08a167b0be2439e91fa5edbc4394399ca2f692b843ae26e78d6"),
    "ara": ("best", "e12c65a915945e4c28e237a9b52bc4a8f39a0cec", "ab9d157d8e38ca00e7e39c7d5363a5239e053f5b0dbdb3167dde9d8124335896"),
    "ind": ("best", "9ddc24e750eec0994223a9edc3fcb434a2244f3b", "1f6596041ffb4cd5094e5f98764db43cfde04edb8f02b988f90ebc1353ac73b8"),
}

if __name__ == "__main__":
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    for lang, (variant, revision, digest) in MODELS.items():
        target = DIRECTORY / (lang + ".traineddata")
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
            continue
        url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_{variant}/{revision}/{target.name}"
        with urlopen(url, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"Checksum mismatch for {target.name}")
        with tempfile.NamedTemporaryFile(dir=DIRECTORY, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(target)
    print("English, Tamil, Hindi, Arabic and Indonesian OCR models are ready.")
    if not PHOTO_MODEL.exists() or hashlib.sha256(PHOTO_MODEL.read_bytes()).hexdigest() != PHOTO_SHA:
        url = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/" + PHOTO_MODEL.name
        with urlopen(url,timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != PHOTO_SHA:
            raise SystemExit("Photographic OCR model checksum mismatch")
        PHOTO_MODEL.parent.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=PHOTO_MODEL.parent,delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(PHOTO_MODEL)
